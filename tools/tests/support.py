"""Shared pieces for the tests: a fake terminal with a small screen emulator, scripted keys and clicks, a fake
clipboard and temporary Git repositories. Nothing here touches the real terminal, files or repositories."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Everything the tests write goes to a temporary home: Git settings, Orbit's data...
_TEMP_HOME = Path(tempfile.mkdtemp(prefix="orbit tests "))
os.environ["HOME"] = str(_TEMP_HOME)
os.environ["USERPROFILE"] = str(_TEMP_HOME)
os.environ["APPDATA"] = str(_TEMP_HOME / "AppData")
os.environ["XDG_CONFIG_HOME"] = str(_TEMP_HOME / ".config")
os.environ["ORBIT_MENU_CONFIG"] = str(_TEMP_HOME / "data" / "proyectos.json")
os.environ["GIT_CONFIG_GLOBAL"] = str(_TEMP_HOME / "gitconfig")
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
for name in ("LANG", "PLAIN", "MENU_CONFIG", "NO_SPLASH", "NO_TRANSITIONS", "SPLASH", "PANEL"):
    os.environ.pop("PYKITO_" + name, None)
os.environ["ORBIT_NO_SPLASH"] = "1"
os.environ["ORBIT_NO_TRANSITIONS"] = "1"
os.environ.pop("ORBIT_LANG", None)
(_TEMP_HOME / "gitconfig").write_text("[user]\n\tname = Orbit Test\n\temail = test@example.com\n"
                                      "[init]\n\tdefaultBranch = main\n", encoding="utf-8")

from menu.term.base import Terminal  # noqa: E402
from menu.term.events import Key, Mouse, Paste, Resize  # noqa: E402
from menu.ui import clip, style  # noqa: E402
from menu.ui.session import Session  # noqa: E402
from menu.ui.text import char_width  # noqa: E402

GIT = shutil.which("git")
Session.patience = 60   # the scripts of the tests are for the screens that follow, not for «Conectando...»


WAIT = object()  # a step that is not ready yet: the screen keeps running (for programs that take a moment)


class ScriptExhausted(Exception):
    """The screen asked for more events than the test gave: something did not finish as expected."""


class ScreenEmulator:
    """Enough of a terminal to see what the menu draws: cursor moves, line and screen clears, colors (ignored),
    automatic line wrap and scrolling when writing past the bottom."""

    _CSI = re.compile(r"\033\[([0-9;?]*)([A-Za-z])")

    def __init__(self, columns, rows):
        self.columns, self.rows = columns, rows
        self.grid = [[" "] * columns for _ in range(rows)]
        self.row = self.col = 0
        self.cursor_visible = True
        self.alternate = False
        self.scrolled = 0  # how many times the screen scrolled because something was written past the bottom

    def _newline(self):
        if self.row == self.rows - 1:
            self.grid.pop(0)
            self.grid.append([" "] * self.columns)
            self.scrolled += 1
        else:
            self.row += 1

    def _put(self, char):
        w = max(1, char_width(char))
        if self.col + w > self.columns:
            self.col = 0
            self._newline()
        self.grid[self.row][self.col] = char
        if w == 2 and self.col + 1 < self.columns:
            self.grid[self.row][self.col + 1] = ""
        self.col += w

    def feed(self, data):
        i = 0
        while i < len(data):
            char = data[i]
            if char == "\033":
                match = self._CSI.match(data, i)
                if match:
                    self._csi(match.group(1), match.group(2))
                    i = match.end()
                    continue
                i += 2
                continue
            if char == "\r":
                self.col = 0
            elif char == "\n":
                self._newline()
            elif char >= " ":
                self._put(char)
            i += 1

    def _csi(self, params, final):
        if params.startswith("?"):
            if params == "?25" and final in "lh":
                self.cursor_visible = final == "h"
            elif params == "?1049" and final in "lh":
                self.alternate = final == "h"
                self.grid = [[" "] * self.columns for _ in range(self.rows)]
            return
        numbers = [int(p) if p else 0 for p in params.split(";")] if params else []
        if final == "H":
            row = (numbers[0] if numbers else 1) or 1
            col = (numbers[1] if len(numbers) > 1 else 1) or 1
            self.row, self.col = min(row, self.rows) - 1, min(col, self.columns) - 1
        elif final == "K":
            for c in range(self.col, self.columns):
                self.grid[self.row][c] = " "
        elif final == "J":
            for c in range(self.col, self.columns):
                self.grid[self.row][c] = " "
            for r in range(self.row + 1, self.rows):
                self.grid[r] = [" "] * self.columns

    def lines(self):
        return ["".join(row).rstrip() for row in self.grid]

    def text(self):
        return "\n".join(self.lines())

    def find(self, needle):
        """(column, row) where `needle` starts on screen, or None."""
        for row, line in enumerate(self.lines()):
            col = line.find(needle)
            if col >= 0:
                return col, row
        return None


class FakeTerminal(Terminal):
    """A terminal for tests: events come from a script and the output goes to a ScreenEmulator.

    Each script item is an event, a list of events, or a function that receives the terminal and returns
    events (so a test can click on a text after seeing where it was drawn)."""

    def __init__(self, script=(), columns=80, rows=24):
        super().__init__()
        self.script = list(script)
        self.columns, self.rows = columns, rows
        self.screen = ScreenEmulator(columns, rows)
        self.pending = []
        self.log = []          # starts and stops, to check that the terminal is left as it was
        self.frames = 0

    def start(self):
        self.started = True
        self.log.append("start")

    def stop(self):
        self.started = False
        self.log.append("stop")

    def size(self):
        return self.columns, self.rows

    def resize(self, columns, rows):
        self.columns, self.rows = columns, rows
        self.screen = ScreenEmulator(columns, rows)

    def write(self, data):
        self.frames += 1
        self.screen.feed(data)

    def read(self, timeout=None):
        if timeout == 0:
            return None  # the screen changed and only asks if something is waiting: the script goes on after drawing
        while not self.pending:
            if not self.script:
                raise ScriptExhausted("no more scripted events; screen was:\n" + self.screen.text())
            item = self.script.pop(0)
            if callable(item):
                item = item(self)
            if item is None:
                continue
            if item is WAIT:
                time.sleep(0.02)
                return None  # like a real terminal with no event yet: the screen gets a chance to update
            self.pending.extend(item if isinstance(item, (list, tuple)) else [item])
        return self.pending.pop(0)


class FakeClipboard:
    def __init__(self, content=""):
        self.content = content

    def copy(self, text):
        if not text:
            return "empty"
        self.content = text
        return "copied"

    def paste(self):
        from menu.ui.text import clean_paste
        return clean_paste(self.content)


# --- script helpers ---------------------------------------------------------

def key(name, **mods):
    return Key(name, **mods)


def char(c):
    return Key("char", c)


def ctrl(letter):
    return Key(letter, ctrl=True)


def text(s):
    return [Key("char", c) for c in s]


def enter():
    return Key("enter")


def esc():
    return Key("esc")


def move(x, y):
    return Mouse(x, y, "move")


def press(x, y, double=False):
    return Mouse(x, y, "press", double=double)


def release(x, y):
    return Mouse(x, y, "release")


def click(x, y):
    return [press(x, y), release(x, y)]


def wheel(direction, x=0, y=0):
    return Mouse(x, y, "wheel", wheel=direction)


def paste(s):
    return Paste(s)


def resize():
    return Resize()


def on_text(needle, action="click", offset=0):
    """A lazy step: finds `needle` on the screen drawn so far and clicks (or moves, or presses) on it."""
    def step(terminal):
        place = terminal.screen.find(needle)
        if place is None:
            raise AssertionError(f"«{needle}» is not on screen:\n{terminal.screen.text()}")
        x, y = place[0] + offset, place[1]
        return {"click": click(x, y), "move": [move(x, y)], "press": [press(x, y)]}[action]
    return step


def wait_for(needle, seconds=60):
    """A lazy step that waits (letting the screen update) until `needle` is on screen, then sends nothing."""
    limit = [None]

    def step(terminal):
        if terminal.screen.find(needle) is not None:
            return []
        limit[0] = limit[0] or time.monotonic() + seconds
        if time.monotonic() > limit[0]:
            raise AssertionError(f"«{needle}» is not on screen:\n{terminal.screen.text()}")
        terminal.script.insert(0, step)
        return WAIT
    return step


def assert_on_screen(needle):
    """A lazy step that only checks the screen (and sends nothing)."""
    def step(terminal):
        if terminal.screen.find(needle) is None:
            raise AssertionError(f"«{needle}» is not on screen:\n{terminal.screen.text()}")
        return []
    return step


class UITestCase(unittest.TestCase):
    """Gives each test a session over a fake terminal and a fake clipboard."""
    columns, rows = 80, 24

    def setUp(self):
        style.set_enabled(True)
        self.clipboard = FakeClipboard()
        self._old_clipboard = clip.backend
        clip.backend = self.clipboard

    def tearDown(self):
        clip.backend = self._old_clipboard

    def session(self, *script, columns=None, rows=None):
        self.terminal = FakeTerminal(script, columns or self.columns, rows or self.rows)
        self.ui = Session(self.terminal)
        return self.ui

    def install(self, *script, **size):
        """Like session(), and also makes it the session that the menu code uses."""
        from menu import ui
        session = self.session(*script, **size)
        self._previous_ui = ui.current()
        ui.use(session)
        self.addCleanup(ui.use, self._previous_ui)
        return session


class TempRepo:
    """A temporary folder (with a space in its name, like «Mis Proyectos») that can become a Git repository.
    It is deleted at the end."""

    def __init__(self, init=True, commits=()):
        self.path = Path(tempfile.mkdtemp(prefix="repo con espacio "))
        if init:
            self.git("init", "-q", "-b", "main")
        for name, content, message in commits:
            self.commit(name, content, message)

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.path, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if result.returncode != 0:
            raise RuntimeError(result.stderr)
        return result.stdout.strip()

    def write(self, name, content):
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def commit(self, name, content, message):
        self.write(name, content)
        self.git("add", "--", name)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)
