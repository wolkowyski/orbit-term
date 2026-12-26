"""A terminal of its own for a program of the project. What the program writes is read there, and the terminal stays
open when the program ends: one that fails at once would take its reason away with it."""

import os
import shlex
import shutil
import subprocess
import sys

from orbit import ui
from orbit.core import project as P
from orbit.i18n import t
from orbit.system import start_quietly
from orbit.ui import style

WINDOW_CLOSED_CODES = (0xC000013A, -1073741510)  # Ctrl+C or closing the window with the X (Windows)
FOR_CMD = frozenset(" \t&|<>^()%!,;=")  # what makes cmd need quotes around an argument
# What each terminal of Linux wants before the command that it has to run.
TERMINALS = {
    "xdg-terminal-exec": [],
    "x-terminal-emulator": ["-e"],
    "ptyxis": ["--"],
    "gnome-terminal": ["--"],
    "kgx": ["--"],
    "konsole": ["-e"],
    "xfce4-terminal": ["-x"],
    "mate-terminal": ["-x"],
    "qterminal": ["-e"],
    "terminator": ["-x"],
    "ghostty": ["-e"],
    "kitty": [],
    "alacritty": ["-e"],
    "wezterm": ["start", "--"],
    "foot": [],
    "xterm": ["-e"],
}
# The variable that says that Orbit is being used inside one of them.
INSIDE = {
    "KITTY_WINDOW_ID": "kitty",
    "ALACRITTY_WINDOW_ID": "alacritty",
    "KONSOLE_VERSION": "konsole",
    "GHOSTTY_RESOURCES_DIR": "ghostty",
    "WEZTERM_PANE": "wezterm",
    "PTYXIS_VERSION": "ptyxis",
    "GNOME_TERMINAL_SCREEN": "gnome-terminal",
    "TERMINATOR_UUID": "terminator",
    "XTERM_VERSION": "xterm",
}


def run(shown, command, folder, variables, watch):
    """Runs a command in a terminal of its own. `shown`: how it is written. `watch`: waits for a process with Orbit's
    screen. Returns its exit code, or None if it cannot be known."""
    try:
        if os.name == "nt":
            process = subprocess.Popen(
                _for_windows(shown, command),
                cwd=folder,
                env=variables,
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            code = watch(SeparateProcess(process, t("run.opened_separate")))
            if code in WINDOW_CLOSED_CODES:
                ui.say(style.gray(t("run.window_closed")))
            return code
        if open_terminal(folder, _script(shown, command, variables), variables):
            ui.current().tell(t("run.opened_separate"))
        else:
            ui.say(style.red(t("run.no_terminal")))
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
    return None


def _script(shown, command, variables):
    """What the new terminal runs, for sh, whatever the shell of the user is."""
    written = command if isinstance(command, str) else shlex.join(command)
    # The new terminal may not get Orbit's variables (the virtual environment, for example): they go written.
    changed = {name: value for name, value in variables.items() if os.environ.get(name) != value}
    return "\n".join(
        [
            *(f"export {name}={shlex.quote(value)}" for name, value in changed.items()),
            f"printf '\\033]0;%s\\007%s\\n\\n' {shlex.quote(P.current.name)} {shlex.quote('$ ' + shown)}",
            "trap : INT",  # Ctrl+C is for the program: this waits to be read
            f"if sh -c {shlex.quote(written)}; then said={shlex.quote(t('run.ended'))}",
            f"else said={shlex.quote(t('run.ended_badly'))}; fi",
            "printf '\\n%s ' \"$said\"",
            "read -r _",
        ]
    )


def _for_windows(shown, command):
    """The same for cmd. Its exit code says if the program failed."""

    def plain(text):
        return "".join(f"^{c}" if c in "&|<>^()%" else c for c in text)

    if not isinstance(command, str):
        command = " ".join(f'"{part}"' if FOR_CMD & set(part) else subprocess.list2cmdline([part]) for part in command)
    title = "".join(c for c in P.current.name if c not in '&|<>^%"')
    well, badly = (f"echo.& echo {plain(t(f'run.{how}'))}& pause >nul" for how in ("ended", "ended_badly"))
    first = f"title {title}& echo ^> {plain(shown)}& echo."
    return f'cmd /d /s /c "{first}& ({command}) && ({well}) || ({badly}& exit 1)"'


def open_terminal(folder, script=None, variables=None):
    """Opens a terminal of the system in a folder, running a script of sh if there is one. False if there is none."""
    if os.name == "nt":
        if windows_terminal := shutil.which("wt"):
            subprocess.Popen([windows_terminal, "-d", str(folder)])
        else:
            shell = os.environ.get("COMSPEC", "cmd.exe")
            subprocess.Popen(shell, cwd=folder, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return True
    there = f"cd {shlex.quote(str(folder))} && "
    line = there + (script or f"exec {shlex.quote(os.environ.get('SHELL') or 'sh')}")
    if sys.platform == "darwin":
        if script:  # it is typed in the shell of the user: all in one command, or the program would read the rest
            line = f"{there}exec sh -c {shlex.quote(script)}"
        said = line.replace("\\", "\\\\").replace('"', '\\"')
        start_quietly(
            [
                "osascript",
                "-e",
                f'tell application "Terminal" to do script "{said}"',
                "-e",
                'tell application "Terminal" to activate',
            ]
        )
        return True
    terminal = of_the_system()
    if terminal is None:
        return False
    # Terminals write about themselves (their fonts, their session): never on Orbit's screen.
    start_quietly([*terminal, "sh", "-c", line], folder, variables)
    return True


def of_the_system():
    """The beginning of the command that opens a terminal: the one of TERMINAL, the one Orbit is in, or any there is."""
    wanted = os.environ.get("TERMINAL", "")
    inside = [name for variable, name in INSIDE.items() if os.environ.get(variable)]
    for name in (wanted, *inside, *TERMINALS):
        if name and (found := shutil.which(name)):
            return [found, *TERMINALS.get(os.path.basename(name), ["-e"])]
    return None


class SeparateProcess:
    """A program running in its own window, with the shape the output screen expects. Its «output» is one note of
    Orbit: reading waits until the program ends."""

    def __init__(self, process, note):
        self._process, self._note = process, (note + "\n").encode("utf-8")
        self.stdout = self

    def __getattr__(self, name):
        return getattr(self._process, name)

    def close(self):
        pass

    def read1(self, _size):
        note, self._note = self._note, b""
        if not note:
            self._process.wait()
        return note
