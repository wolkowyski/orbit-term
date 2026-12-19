"""Starting the project's program and running its tests, with the output on the menu's own screen."""
import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.core import test_results
from menu.i18n import t
from menu.project import venvs
from menu.system import open_at_line
from menu.tools import live_tests
from menu.ui import style
from menu.ui.session import stop_process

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


class PtyProcess:
    """A pywinpty (ConPTY) process with the shape of subprocess.Popen. With ConPTY the program believes it is
    in a real terminal and keeps its colors and format. Only used when pywinpty is installed."""

    def __init__(self, pty):
        self._pty = pty
        self.returncode = None

    def poll(self):
        if self._pty.isalive():
            return None
        if self.returncode is None:
            code = getattr(self._pty, "exitstatus", None)
            self.returncode = code if code is not None else -1
        return self.returncode

    def wait(self, timeout=None):
        start = time.time()
        while self.poll() is None:
            if timeout is not None and time.time() - start > timeout:
                raise subprocess.TimeoutExpired(cmd="pywinpty", timeout=timeout)
            time.sleep(0.05)
        return self.returncode

    def terminate(self):
        self._pty.terminate(force=True)

    kill = terminate

    def read_chunk(self):
        try:
            return self._pty.read(4096)
        except EOFError:
            return None


def winpty_available():
    return os.name == "nt" and importlib.util.find_spec("winpty") is not None


def _environment(binding, for_tests=False):
    environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    if binding:  # which PySide to use: the project's own variable (SIMPLEWORSHIP_QT...) and a general one
        environment[C.GENERIC_QT_VARIABLE] = binding
        environment[P.current.qt_variable] = binding
    if for_tests:  # tools keep their colors even though the output goes through a pipe
        environment.update({"FORCE_COLOR": "1", "PY_COLORS": "1", "CLICOLOR_FORCE": "1", "PYTHON_COLORS": "1"})
    return environment


def run_with_button(command, binding, hidden=(), shown_as=None, header=(), close_when_done=False, tests=False):
    """Runs a program with its output on the menu's screen and the «Terminar proceso» button.
    Returns its exit code, or None if it was stopped from the menu or could not start."""
    environment = _environment(binding, tests)
    lines = [*header, style.gray("$ " + (shown_as or " ".join(command)))]
    try:
        if tests and winpty_available():
            from winpty import PtyProcess as Spawn
            columns, rows = shutil.get_terminal_size((120, 30))
            process = PtyProcess(Spawn.spawn(command, cwd=str(P.folder()), env=environment,
                                             dimensions=(rows, columns)))
        else:
            process = subprocess.Popen(command, cwd=P.folder(), env=environment, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except Exception as error:  # noqa: BLE001 - pywinpty has errors of its own
        ui.say(style.red(t("run.could_not_run", error=error)))
        return None
    try:
        closed = ui.watch_process(process, header=lines, hidden=hidden,
                                  colorize=color_test_output if tests else None, close_when_done=close_when_done)
        process.wait()
    except KeyboardInterrupt:
        stop_process(process)
        ui.say(style.yellow(t("run.interrupted")))
        return None
    if closed:
        ui.say(style.gray(t("run.stopped_from_menu")))
        return None
    return process.returncode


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
    """A program running in its own terminal, with the shape the output screen expects. Its «output» is only
    the menu's notes: reading waits until the program ends, and only then «Volver al menú» appears."""

    def __init__(self, process, notes):
        self._process = process
        self._notes = list(notes)
        self.stdout = self

    def readline(self):
        if self._notes:
            return (self._notes.pop(0) + "\n").encode("utf-8")
        self._process.wait()
        return b""

    @property
    def returncode(self):
        return self._process.returncode

    def poll(self):
        return self._process.poll()

    def wait(self, timeout=None):
        return self._process.wait(timeout)

    def terminate(self):
        self._process.terminate()

    def kill(self):
        self._process.kill()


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
        launched = open_in_separate_terminal(command, binding)
        if launched is None:
            ui.pause()
            return
        if launched is True:  # opened, but on this system there is no way to know when it ends
            ui.say(style.cyan(t("run.opening_separate", project=project.name, env=name)))
            ui.say("")
            ui.say(style.green(t("run.opened_separate")))
            ui.pause()
            return
        # Waits here until the program ends or «Terminar proceso» is pressed; only then the menu comes back
        # (otherwise it could come back while the other terminal keeps running).
        process = SeparateProcess(launched, [t("run.opened_separate_note")])
        try:
            closed = ui.watch_process(process, header=[style.cyan(t("run.opening_separate", project=project.name,
                                                                    env=name)),
                                                       style.gray("$ " + " ".join(command)), ""],
                                      close_when_done=True)
            process.wait()
        except KeyboardInterrupt:
            stop_process(process)
            ui.say(style.yellow(t("run.interrupted")))
            ui.pause()
            return
        if closed:
            ui.say(style.gray(t("run.stopped_from_menu")))
            code = None
        elif process.returncode in WINDOW_CLOSED_CODES:
            ui.say("")
            ui.say(style.gray(t("run.window_closed")))
            code = None
        else:
            code = process.returncode
    else:
        code = run_with_button(command, binding, close_when_done=True,
                               header=[style.cyan(t("run.starting", project=project.name, env=name))
                                       + style.gray(t("run.menu_stays")), ""])
    if code == 0:
        ui.say("")
        ui.say(style.gray(t("run.closed")))
    elif code is not None:
        ui.say("")
        ui.say(style.red(t("run.ended_with_error", code=code)))
    ui.pause()


def discover_arguments(base, tests):
    """unittest's arguments. With «-t .» the tests folder must be a package (have __init__.py); a plain folder
    of tests (the usual with pytest) is its own top level instead, and the project folder is still importable
    because Python adds the current folder to its path."""
    top = "." if (Path(base) / tests / "__init__.py").is_file() else tests.as_posix()
    return ["unittest", "discover", "-s", tests.as_posix(), "-t", top]


LIVE_HELPER = Path(__file__).resolve().parent / "live" / "unittest_live.py"


def run_project_tests(only=None):
    tests = P.current.tests_folder
    if not (P.folder() / tests).is_dir():
        ui.say(style.red(t("run.no_tests_folder", path=P.folder() / tests)))
        ui.pause()
        return
    environment = venvs.choose(t("main.option_tests"))
    if not environment:
        return
    name, binding, python = environment
    while True:
        start, top = discover_arguments(P.folder(), tests)[3::2]
        command = [str(python), str(LIVE_HELPER), start, top] + ([only] if only else [])
        try:
            process = subprocess.Popen(command, cwd=P.folder(), env=_environment(binding, True),
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as error:
            ui.say(style.red(t("run.could_not_run", error=error)))
            ui.pause()
            return
        title = t("live.title_project", name=P.current.name) if not only else t("live.title_one")
        try:
            (action, value), run = live_tests.watch(process, title, open_failure=_open_failure)
            process.wait()
        except KeyboardInterrupt:
            stop_process(process)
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
