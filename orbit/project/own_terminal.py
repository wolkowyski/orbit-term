"""A terminal of its own for a program of the project. What the program writes is read there, and the terminal stays
open when the program ends: one that fails at once would take its reason away with it."""

import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from orbit.core import project as P
from orbit.i18n import t
from orbit.system import start_quietly
from orbit.ui import programs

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


class Launched:
    """A program in a terminal of its own. It is not Orbit's any more: how it goes is known by what its terminal writes
    in a small file."""

    def __init__(self, shown, command, folder, variables):
        self.folder = Path(tempfile.mkdtemp(prefix="orbit-"))
        self.process = None  # the one of the window, only on Windows
        self.started, self.seconds = time.monotonic(), None  # how long it took, once it ends
        if os.name == "nt":
            self.process = subprocess.Popen(
                _for_windows(shown, command, self.folder / "end"),
                cwd=folder,
                env=variables,
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
        elif not open_terminal(folder, _script(shown, command, variables, self.folder), variables):
            self.forget()
            raise OSError(t("run.no_terminal"))

    def state(self):
        """«running», «well», «badly» (how it ended) or «closed», if its terminal was closed before the end."""
        found = self._read("end")
        if not found and self.process is not None and self.process.poll() is not None:
            found = self._read("end") or "closed"
        if found and self.seconds is None:
            self.seconds = time.monotonic() - self.started
        return found or "running"

    def elapsed(self):
        return time.monotonic() - self.started if self.seconds is None else self.seconds

    def stop(self):
        """On Windows its window is closed. On the other systems it gets what Ctrl+C sends, and what it said stays."""
        if self.process is not None:
            programs.stop(self.process)
            return
        try:
            os.killpg(os.getpgid(int(self._read("shell"))), signal.SIGINT)
        except (OSError, ValueError):
            pass  # it has just ended, or it has not started yet

    def _read(self, name):
        try:
            return (self.folder / name).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return ""

    def forget(self):
        """Nobody looks at how it goes any more. If it is still open its terminal finds no file to write in."""
        shutil.rmtree(self.folder, ignore_errors=True)


def _script(shown, command, variables, notes):
    """What the new terminal runs, for sh, whatever the shell of the user is. notes: the folder where it says how it
    goes."""
    written = command if isinstance(command, str) else shlex.join(command)
    # The new terminal may not get Orbit's variables (the virtual environment, for example): they go written.
    changed = {name: value for name, value in variables.items() if os.environ.get(name) != value}
    end = shlex.quote(str(notes / "end"))
    return "\n".join(
        [
            f'say() {{ echo "$1" 2>/dev/null > {end}; }}',
            f"echo $$ 2>/dev/null > {shlex.quote(str(notes / 'shell'))}",
            "trap 'say closed; exit' HUP TERM",
            *(f"export {name}={shlex.quote(value)}" for name, value in changed.items()),
            f"printf '\\033]0;%s\\007%s\\n\\n' {shlex.quote(P.current.name)} {shlex.quote('$ ' + shown)}",
            "trap : INT",  # Ctrl+C is for the program: this waits to be read
            f"if sh -c {shlex.quote(written)}; then say well; said={shlex.quote(t('run.ended'))}",
            f"else say badly; said={shlex.quote(t('run.ended_badly'))}; fi",
            "printf '\\n%s ' \"$said\"",
            "read -r _",
        ]
    )


def _for_windows(shown, command, end):
    """The same for cmd. end: the file where it says how it ended."""

    def plain(text):
        return "".join(f"^{c}" if c in "&|<>^()%" else c for c in text)

    if not isinstance(command, str):
        command = " ".join(f'"{part}"' if FOR_CMD & set(part) else subprocess.list2cmdline([part]) for part in command)
    title = "".join(c for c in P.current.name if c not in '&|<>^%"')
    well, badly = (
        f'(echo {how}> "{end}") 2>nul& echo.& echo {plain(t(f"run.{said}"))}& pause >nul'
        for how, said in (("well", "ended"), ("badly", "ended_badly"))
    )
    first = f"title {title}& echo ^> {plain(shown)}& echo."
    return f'cmd /d /s /c "{first}& ({command}) && ({well}) || ({badly})"'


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
