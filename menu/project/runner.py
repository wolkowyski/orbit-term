"""Starting the project's program and running its tests, with the output on the menu's own screen."""
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.core import test_results
from menu.i18n import t
from menu.project import venvs
from menu.system import open_at_line
from menu.tools import live_tests
from menu.ui import programs, style

# Qt warning printed when tests run without a screen (offscreen platform): it is not an error.
QT_OFFSCREEN_WARNINGS = ("This plugin does not support propagateSizeHints()", "This plugin does not support raise()")
_RESULT_COLORS = {".": style.green, "F": style.red, "E": style.red, "s": style.yellow, "x": style.yellow,
                  "u": style.yellow}
WINDOW_CLOSED_CODES = (0xC000013A, -1073741510)  # Ctrl+C or closing the window with the X (Windows)


def color_test_output(text):
    """Paints unittest's output: green dots; red F and E; yellow s and x; OK green; FAILED and errors red."""
    if not text:
        return text
    if re.fullmatch(r"[.FEsxu]+", text):
        return "".join(_RESULT_COLORS[c](c) for c in text)
    if text.startswith("OK"):
        return style.green(text)
    if text.startswith(("FAILED", "FAIL:", "ERROR:")):
        return style.red(text)
    return text


def _environment(binding, for_tests=False):
    environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    if binding:  # which PySide to use: the project's own variable (SIMPLEWORSHIP_QT...) and a general one
        environment[C.GENERIC_QT_VARIABLE] = binding
        environment[P.current.qt_variable] = binding
    if for_tests:  # tools keep their colors even though the output goes through a pipe
        environment.update({"FORCE_COLOR": "1", "PY_COLORS": "1", "CLICOLOR_FORCE": "1", "PYTHON_COLORS": "1"})
    return environment


def run_with_button(command, binding, header=()):
    """Runs a program with its output on the menu's screen and the «Terminar proceso» button.
    Returns its exit code, or None if it was stopped from the menu or could not start."""
    try:
        process = programs.start(command, P.folder(), _environment(binding))
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
        return None
    if _watch(process, [*header, style.gray("$ " + " ".join(command))]):
        return None
    return process.returncode


def _watch(process, header):
    """Shows a program until it ends. True if it was stopped from the menu."""
    try:
        stopped = ui.watch_process(process, header=header, close_when_done=True)
        process.wait()
    except KeyboardInterrupt:
        programs.stop(process)
        ui.say(style.yellow(t("run.interrupted")))
        return True
    if stopped:
        ui.say(style.gray(t("run.stopped_from_menu")))
    return stopped


def open_in_separate_terminal(command, binding):
    """Opens the program in a terminal of its own (for programs used inside a terminal, which do not look
    right on the menu's screen). Returns the process (on Windows, so it can be followed), True if it opened but
    cannot be followed (other systems), or None if it could not open."""
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    variables = {}
    if binding:
        variables = {C.GENERIC_QT_VARIABLE: binding, P.current.qt_variable: binding}
        environment.update(variables)
    folder = P.folder()
    try:
        if os.name == "nt":
            return subprocess.Popen(command, cwd=folder, env=environment,
                                    creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10))
        line = ("cd " + shlex.quote(str(folder)) + " && "
                + "".join(f"{k}={shlex.quote(v)} " for k, v in variables.items())
                + " ".join(shlex.quote(str(c)) for c in command))
        if sys.platform == "darwin":
            script = line.replace("\\", "\\\\").replace('"', '\\"') + "; exit"
            subprocess.Popen(["osascript", "-e", f'tell application "Terminal" to do script "{script}"',
                              "-e", 'tell application "Terminal" to activate'])
            return True
        for terminal in (["x-terminal-emulator", "-e"], ["gnome-terminal", "--"], ["konsole", "-e"],
                         ["xfce4-terminal", "-x"], ["xterm", "-e"]):
            if shutil.which(terminal[0]):
                subprocess.Popen([*terminal, "sh", "-c", line], env=environment)
                return True
        ui.say(style.red(t("run.no_terminal")))
        return None
    except OSError as error:
        ui.say(style.red(t("run.terminal_failed", error=error)))
        return None


class SeparateProcess:
    """A program running in its own terminal, with the shape the output screen expects. Its «output» is only one
    note of the menu: reading waits until the program ends, and only then «Volver al menú» appears."""

    def __init__(self, process, note):
        self._process, self._note = process, (note + "\n").encode("utf-8")
        self.stdout = self

    def __getattr__(self, name):
        return getattr(self._process, name)

    def read1(self, _size):
        note, self._note = self._note, b""
        if not note:
            self._process.wait()
        return note


def start_program():
    project = P.current
    environment = venvs.choose(t("main.option_start"))
    if not environment:
        return
    name, binding, python = environment
    if not (P.folder() / "main.py").is_file():
        ui.say(style.red(t("run.no_main")))
        ui.pause()
        return
    command = [str(python), "main.py"]
    if project.separate_terminal:
        code = _run_in_its_own_terminal(command, binding, name)
    else:
        code = run_with_button(command, binding, header=[
            style.cyan(t("run.starting", project=project.name, env=name)) + style.gray(t("run.menu_stays")), ""])
    if code == 0:
        ui.say("")
        ui.say(style.gray(t("run.closed")))
    elif code is not None:
        ui.say("")
        ui.say(style.red(t("run.ended_with_error", code=code)))
    ui.pause()


def _run_in_its_own_terminal(command, binding, name):
    """The program's exit code, or None if there is nothing to say about how it ended."""
    opening = style.cyan(t("run.opening_separate", project=P.current.name, env=name))
    launched = open_in_separate_terminal(command, binding)
    if launched is None:
        return None
    if launched is True:  # opened, but on this system there is no way to know when it ends
        ui.say(opening)
        ui.say("")
        ui.say(style.green(t("run.opened_separate")))
        return None
    # Waits here until the program ends or «Terminar proceso» is pressed; only then the menu comes back
    # (otherwise it could come back while the other terminal keeps running).
    process = SeparateProcess(launched, t("run.opened_separate_note"))
    if _watch(process, [opening, style.gray("$ " + " ".join(command)), ""]):
        return None
    if process.returncode in WINDOW_CLOSED_CODES:
        ui.say("")
        ui.say(style.gray(t("run.window_closed")))
        return None
    return process.returncode


def discover_arguments(base, tests):
    """Where unittest starts to look and its top level. With «-t .» the tests folder must be a package (have __init__.py); a plain folder
    of tests (the usual with pytest) is its own top level instead, and the project folder is still importable
    because Python adds the current folder to its path."""
    top = "." if (Path(base) / tests / "__init__.py").is_file() else tests.as_posix()
    return tests.as_posix(), top


LIVE_HELPER = Path(__file__).resolve().parent / "live" / "unittest_live.py"


def run_project_tests():
    tests = P.current.tests_folder
    if not (P.folder() / tests).is_dir():
        ui.say(style.red(t("run.no_tests_folder", path=P.folder() / tests)))
        ui.pause()
        return
    environment = venvs.choose(t("main.option_tests"))
    if not environment:
        return
    name, binding, python = environment
    only = None    # the id of one test, to run it alone
    while True:
        command = [str(python), str(LIVE_HELPER), *discover_arguments(P.folder(), tests)] + ([only] if only else [])
        try:
            process = programs.start(command, P.folder(), _environment(binding, True))
        except OSError as error:
            ui.say(style.red(t("run.could_not_run", error=error)))
            ui.pause()
            return
        title = t("live.title_project", name=P.current.name) if not only else t("live.title_one")
        try:
            (action, value), run = live_tests.watch(process, title, open_failure=_open_failure)
            process.wait()
        except KeyboardInterrupt:
            programs.stop(process)
            ui.say(style.yellow(t("run.interrupted")))
            ui.pause()
            return
        if action == "back" and value:
            ui.say(style.gray(t("run.stopped_from_menu")))
            ui.pause()
            return
        code = process.returncode
        if code is not None and code != 5 and not only:
            test_results.remember(P.current.folder_text, code == 0)
        if action == "rerun":
            only = value
            continue
        if action == "details":
            ui.clear()
            ui.view([color_test_output(line) for line in run.output
                     if not any(warning in line for warning in QT_OFFSCREEN_WARNINGS)],
                    header=[style.title(title), style.gray(t("run.running_tests", env=name)), ""])
        elif code == 5:
            ui.say(style.yellow(t("run.no_tests_found")))
            ui.pause()
        return


def _open_failure(failure):
    """Opens the file of a failing test in the project's editor, at its line when the editor can."""
    try:
        open_at_line(P.folder() / failure["file"], failure.get("line"), P.current.editor)
    except OSError as error:
        return t("live.open_failed", error=error)
    return t("live.opened", file=failure["file"])
