"""Running things of the project: its program, its tests and any other task, with the output on Orbit's screen."""

import os
import re
import shutil
import time
from pathlib import Path

from orbit import constants as C
from orbit import stacks, ui
from orbit.core import project as P
from orbit.core import python, test_results
from orbit.i18n import t
from orbit.project import launch_screen, live_tests, running, venvs
from orbit.project.live_run import LiveRun
from orbit.stacks import START, TEST
from orbit.system import edit, instead_of, open_page
from orbit.ui import programs, style
from orbit.ui.dialogs import Button

UNITTEST_HELPER = Path(__file__).resolve().parent / "unittest_live.py"
PYTEST_PLUGIN = Path(__file__).resolve().parent / "pytest_live"


# --------------------------------------------------------------------------- which task


def all_tasks(found=None):
    """The commands the user added to the project, and the ones that Orbit found in its files."""
    own = [task._replace(source=t("commands.yours")) for task in stacks.own_tasks(P.current.data)]
    return own + (stacks.look(P.folder()).tasks if found is None else found)


def start_task(found=None):
    return _chosen("start", START, found)


def tests_task(found=None):
    return _chosen("tests_command", TEST, found)


def _chosen(setting, kind, found):
    return stacks.chosen(P.current.data, setting, kind, stacks.look(P.folder()).tasks if found is None else found)


def shown(task):
    return stacks.written(task) if task else ""


def beside(task, with_folder=True):
    """What is said beside the option that runs a task: its command, or that its program is not in the computer."""
    program = stacks.missing(task, P.current.data) if task else ""
    if program:
        return style.red(t("commands.not_installed", program=program))
    return shown(task if with_folder or not task else task._replace(folder=""))


# --------------------------------------------------------------------------- how it runs


def environment_for(python_environment=None, tests=False):
    """The environment variables of a task. The virtual environment of the project goes first in the PATH, so
    «python», «pytest» or «ruff» are its own."""
    variables = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    if python_environment:
        folder = venvs.folder_of(python_environment)
        variables["VIRTUAL_ENV"] = str(folder)
        variables["PATH"] = os.pathsep.join([str(venvs.programs_of(folder)), variables.get("PATH", "")])
        if python_environment["binding"]:  # which PySide to use: the project's own variable and a general one
            variables[C.GENERIC_QT_VARIABLE] = python_environment["binding"]
            variables[P.current.qt_variable] = python_environment["binding"]
    node = P.folder() / "node_modules" / ".bin"
    if node.is_dir():
        variables["PATH"] = os.pathsep.join([str(node), variables.get("PATH", "")])
    if tests:  # tools keep their colors even though the output goes through a pipe
        variables.update({"FORCE_COLOR": "1", "CLICOLOR_FORCE": "1"})
    return variables


def resolve(command, folder, variables):
    """The command ready to start, or None if its program is not installed. Windows does not look for «npm.cmd» when
    asked for «npm», nor for a script of the folder, so the program is found here."""
    program, *arguments = command
    if program.startswith(("./", ".\\")):
        found = str(folder / program[2:])
        return [found, *arguments] if Path(found).is_file() else None
    path = variables.get("PATH")
    if program == "python":
        start = python.of_the_computer(path)
        return [*start, *arguments] if start else None
    found = shutil.which(program, path=path)
    return [found, *arguments] if found else None


def prepare(task, tests=False):
    """(command, folder, environment) to run a task, or None if it cannot run (and it says why)."""
    folder = P.folder() / task.folder
    if not folder.is_dir():
        ui.say(style.red(t("main.folder_gone", path=folder)))
        return None
    found = venvs.for_task(task)
    if found is venvs.CANCELLED:
        return None
    variables = environment_for(found, tests)
    if isinstance(task.command, str):
        return task.command, folder, variables
    if task.source == "Web":  # a page needs no Python in the computer: Orbit's own serves it, in a free port
        port = _free_port()
        return [*python.own(), *(port if part == "8000" else part for part in task.command[1:])], folder, variables
    command = resolve(task.command, folder, variables)
    if command is None:
        ui.say(style.red(t("run.not_installed", program=task.command[0])))
        ui.say(style.gray(t("run.not_installed_hint")))
        return None
    return command, folder, variables


def run_task(task):
    """Runs a task with its output on screen. Returns its exit code, or None if it was stopped or could not run."""
    apart = P.current.separate_terminal and task.kind == START
    if apart and not _is_wanted_twice():
        return None
    ready = prepare(task)
    if ready is None:
        return None
    command, folder, variables = ready
    if task.source == "Web":
        _open_page(command)
    if apart:
        launch_screen.run(shown(task), command, folder, variables)
        return None
    try:
        process = programs.start(command, folder, variables)
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
        return None
    return _watch(process, task)


def _is_wanted_twice():
    """Whether to start it, if it is already running: one may only have forgotten it."""
    there = running.of(P.current.folder_text) if ui.current().full_screen else []
    if not there:
        return True
    said = [t("run.already", name=P.current.name, time=running.clock(there[-1].seconds()))]
    buttons = [Button(t("run.see_it"), "see"), Button(t("run.another_one"), "again"), Button(t("common.back"), "no")]
    key, _ = ui.dialog(t("main.option_start"), said, buttons, esc="no")
    if key == "see":
        launch_screen.look(there[-1])
    return key == "again"


def _free_port():
    import socket

    with socket.create_server(("127.0.0.1", 0)) as probe:
        return str(probe.getsockname()[1])


def _open_page(command):
    """The browser on the small server of a page without anything to start it."""
    import threading

    port = command[command.index("http.server") + 1]
    address = f"http://127.0.0.1:{port}/"
    threading.Thread(target=_open_when_it_answers, args=(int(port), address), daemon=True).start()
    ui.say(style.cyan(address))


def _open_when_it_answers(port, address):
    """On macOS the server can take seconds to be ready: it asks the network for the name of the computer first."""
    import socket

    limit = time.monotonic() + 60
    while time.monotonic() < limit:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        except OSError:
            time.sleep(0.1)
        else:
            open_page(address)
            return


def _watch(process, task):
    try:
        stopped = ui.watch_process(process, header=[style.gray("$ " + shown(task)), ""])
        process.wait()
    except KeyboardInterrupt:
        programs.stop(process)
        stopped = True
    if stopped:
        ui.say(style.gray(t("run.stopped_from_menu")))
        ui.current().transcript.mark_seen()
        return None
    return process.returncode


def start_program():
    task = start_task()
    if task is None:
        ui.say(style.yellow(t("run.nothing_to_start")))
        ui.say(style.gray(t("run.nothing_to_start_hint")))
    elif (program := stacks.missing(task, P.current.data)) and isinstance(task.command, str):
        _start_another(program)
    else:
        run_task(task)


def _start_another(program):
    """The command that was written to start the project is not one: going back to what Orbit finds, or another one."""
    from orbit.project.settings_menu import edit_one

    found = next((task for task in stacks.look(P.folder()).tasks if task.kind == START), None)
    buttons = [Button(t("run.use_found", command=shown(found)), "found")] if found else []
    buttons += [Button(t("run.choose_another"), "another"), Button(t("common.back"), "no")]
    said = [t("run.not_there", program=program), (t("run.not_there_hint"), "hint")]
    key, _ = ui.dialog(t("main.option_start"), said, buttons, esc="no")
    if key == "found":
        P.current.set("start", "")
        run_task(found)
    elif key == "another":
        edit_one("start")


# --------------------------------------------------------------------------- tests


def _live_command(task, only=None):
    """The task written so that its results can be read while it runs, or one test of it (or several, for unittest)."""
    if task.live == "unittest":
        where = P.current.tests or task.command[-1]
        top = "." if (P.folder() / where / "__init__.py").is_file() else where
        names = only if isinstance(only, list) else [only] if only else []
        return task._replace(command=["python", str(UNITTEST_HELPER), where, top, *names])
    if task.live == "pytest":
        return task._replace(command=[*task.command, "-p", "orbit_live", *([only] if only else [])])
    if task.live in ("vitest", "jest"):
        command = [*task.command, *(["--"] if task.command[0] == "npm" else [])]
        command.append("--verbose" if task.live == "jest" else "--reporter=verbose")
        if only:
            file, _, name = only.partition("::")
            command += [*([file] if "." in file else []), "-t", re.escape(name.split(" > ")[-1])]
        return task._replace(command=command)
    if task.live == "cargo":  # by itself it stops at the first file with a failure
        return task._replace(
            command=["cargo", "test", only, "--", "--exact"] if only else [*task.command, "--no-fail-fast"]
        )
    if task.live == "go" and only:
        package, _, name = only.rpartition(".")
        return task._replace(command=["go", "test", "-json", "-run", f"^{re.escape(name)}$", package])
    return task


def run_tests(only=None):
    """The project's tests: seen live when Orbit can read their results, as plain output otherwise. `only`: the names
    of some of them."""
    task = tests_task()
    if task is None:
        ui.say(style.yellow(t("run.no_tests")))
        ui.say(style.gray(t("run.no_tests_hint")))
        return
    if not task.live:
        code = run_task(task)
        if code is not None:
            test_results.remember(P.current.folder_text, code == 0)
        return
    while True:
        again, only = _run_live(task, only)
        if not again:
            return


def _run_live(task, only):
    """Runs the tests once. Returns (True, test) if the user asked to run them again."""
    ready = prepare(_live_command(task, only), tests=True)
    if ready is None:
        return False, None
    command, folder, variables = ready
    if task.live == "pytest":
        variables["PYTHONPATH"] = os.pathsep.join(filter(None, [str(PYTEST_PLUGIN), variables.get("PYTHONPATH")]))
    try:
        process = programs.start(command, folder, variables)
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
        return False, None
    title = shown(task) if not only else ", ".join(only) if isinstance(only, list) else t("live.single")
    try:
        (action, value), run = live_tests.watch(
            process,
            title,
            LiveRun(task.live, _go_module(folder)),
            lambda failure: _open_failure(folder, failure),
            lambda run: ui.view([color_test_output(line) for line in run.output]),
        )
        process.wait()
    except KeyboardInterrupt:
        programs.stop(process)
        return False, None
    if action == "stopped":
        ui.say(style.gray(t("run.stopped_from_menu")))
        return False, None
    failures = [failure["id"] for failure in run.failures]
    if not only and run.total():
        test_results.remember(P.current.folder_text, process.returncode == 0, failures=failures)
    elif only:
        test_results.remember_repeated(P.current.folder_text, only if isinstance(only, list) else [only], failures)
    return action == "again", value


def _go_module(folder):
    try:
        found = re.search(r"^module (\S+)", (folder / "go.mod").read_text(encoding="utf-8"), re.M)
    except OSError:
        return ""
    return found.group(1) if found else ""


def color_test_output(text):
    """Paints the lines that say how it went, whatever tool wrote them."""
    if "\033" in text:
        return text
    if re.match(r"\s*(OK\b|ok\b|PASS\b|✓|✔|test result: ok)", text):
        return style.green(text)
    if re.match(r"\s*(FAIL|ERROR|E   |not ok\b|✗|✘|×|error(\[|:)|--- FAIL|thread .* panicked)", text):
        return style.red(text)
    return text


def _open_failure(folder, failure):
    """Opens the file of a failing test in the project's editor, at its line when the editor can."""
    editor = P.current.editor
    try:
        edit(folder / failure["file"], failure["line"], editor, folder)
    except OSError as error:
        return t("live.open_failed", error=error)
    if other := instead_of(editor):
        return t("open.instead", editor=editor, name=failure["file"], other=other)
    return t("live.opened", file=failure["file"])
