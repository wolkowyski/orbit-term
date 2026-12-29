"""Linux and macOS terminals: raw keys and the mouse with the standard xterm escape codes."""

import codecs
import os
import re
import select
import shutil
import signal
import sys

from orbit.term.answers import QUESTIONS, Answers
from orbit.term.base import X11_SHAPES, Terminal, TerminalUnavailable
from orbit.term.events import Key, Mouse, Paste, Resize
from orbit.ui import signs

# alternate screen, mouse buttons + drag + every movement, SGR coordinates, when the window is left for another one,
# bracketed paste, hidden cursor
ENTER = "\033[?1049h\033[?1000h\033[?1002h\033[?1003h\033[?1006h\033[?1004h\033[?2004h\033[?25l"
LEAVE = "\033[?2004l\033[?1004l\033[?1006l\033[?1003l\033[?1002l\033[?1000l\033[0m\033[?25h\033[?1049l"
# The places of the mouse in pixels. Only for kitty, that then also says when the mouse leaves the window.
PIXELS, NO_PIXELS = "\033[?1016h", "\033[?1016l"
LEFT = 256  # the bit that says so
SILENT = ("linux", "dumb", "cons25")  # terminals that would write the questions about their colors on the screen
ESCAPE_WAIT = 0.05  # how long to wait to tell the Esc key from the start of an escape code

_CSI = re.compile(r"\033\[([0-9;<?]*)([ -/]*)([@-~])")
_MOUSE = re.compile(r"\033\[<(\d+);(-?\d+);(-?\d+)([Mm])")  # the pixels at the left of the first letter are under 0
_SS3 = re.compile(r"\033O([A-Z])")
_TILDE = {
    "1": "home",
    "7": "home",
    "4": "end",
    "8": "end",
    "2": "insert",
    "3": "delete",
    "5": "pageup",
    "6": "pagedown",
    "15": "f5",
    "17": "f6",
    "18": "f7",
    "19": "f8",
    "20": "f9",
    "21": "f10",
    "23": "f11",
    "24": "f12",
}
_LETTERS = {
    "A": "up",
    "B": "down",
    "C": "right",
    "D": "left",
    "H": "home",
    "F": "end",
    "P": "f1",
    "Q": "f2",
    "R": "f3",
    "S": "f4",
}
PASTE_START, PASTE_END = "\033[200~", "\033[201~"


def _modifiers(number):
    bits = max(0, number - 1)
    return {"shift": bool(bits & 1), "alt": bool(bits & 2), "ctrl": bool(bits & 4)}


class InputParser:
    """Turns what the terminal sends into events. Keeps an unfinished escape code until the rest arrives."""

    def __init__(self, erase="\x7f"):
        self.buffer = ""
        self.erase = erase  # what the Backspace key sends; the other of the two signs is Ctrl+Backspace
        self.answers = Answers()
        self.cell = None  # (width, height) of a letter, if the places come in pixels
        self.at = None  # the last place of the mouse: moving inside of a letter says nothing new

    def feed(self, text):
        self.buffer += text
        events = []
        while self.buffer:
            event, used = self._next(self.buffer)
            if used == 0:
                break  # an unfinished code: wait for more
            self.buffer = self.buffer[used:]
            if event is not None:
                events.append(event)
        return events

    def flush(self):
        """Called when nothing more arrived: a lone ESC was the Esc key."""
        events = []
        if self.buffer.startswith("\033]"):
            return events  # half an answer about its colors: the rest is on its way
        if self.buffer.startswith("\033"):
            events.append(Key("esc"))
            self.buffer = self.buffer[1:]
            events += self.feed("")
        return events

    def _next(self, data):
        char = data[0]
        if char != "\033":
            return self._plain(char), 1
        if data.startswith(PASTE_START):
            end = data.find(PASTE_END)
            if end < 0:
                return None, 0
            return Paste(data[len(PASTE_START) : end]), end + len(PASTE_END)
        if len(data) == 1:
            return None, 0
        taken, colors = self.answers.read(data)
        if taken is not None:
            return colors, taken
        if data[1] == "[":
            if match := _MOUSE.match(data):
                return self._mouse(*map(int, match.groups()[:3]), match.group(4)), match.end()
            match = _CSI.match(data)
            if not match:
                return (None, 0) if len(data) < 32 else (None, 1)
            return self._csi(match.group(1), match.group(3)), match.end()
        if data[1] == "O":
            if len(data) < 3:
                return None, 0
            match = _SS3.match(data)
            if match and match.group(1) in _LETTERS:
                return Key(_LETTERS[match.group(1)]), 3
            return None, 3
        if data[1] == "\033":
            return Key("esc"), 1
        inner = self._plain(data[1])
        if isinstance(inner, Key) and inner.name == "char":
            return Key("char", inner.char, alt=True), 2
        return inner._replace(alt=True) if isinstance(inner, Key) else inner, 2

    def _plain(self, char):
        if char in ("\r", "\n"):
            return Key("enter")
        if char == "\t":
            return Key("tab")
        if char in ("\x7f", "\x08"):
            return Key("backspace", ctrl=char != self.erase)
        if char < " ":
            return Key(chr(ord(char) + 96), ctrl=True)
        return Key("char", char)

    @staticmethod
    def _csi(params, final):
        numbers = params.split(";") if params else []
        mods = _modifiers(int(numbers[1])) if len(numbers) > 1 and numbers[1].isdigit() else {}
        if final == "~":
            name = _TILDE.get(numbers[0] if numbers else "")
            return Key(name, **mods) if name else None
        if final == "O":  # another window is being used now
            return Mouse(-1, -1, "leave")
        if final == "Z":
            return Key("tab", shift=True)
        if final in _LETTERS:
            return Key(_LETTERS[final], **mods)
        return None

    def _mouse(self, button, x, y, final):
        if button & LEFT:
            self.at = None
            return Mouse(-1, -1, "leave")
        if self.cell:
            x, y = (int(max(0, place) // size) for place, size in zip((x, y), self.cell, strict=True))
        else:
            x, y = x - 1, y - 1
        if button & 64:  # 64 and 65 are the wheel; 66 and 67, the same one pushed to a side
            sideways = button & 2 or button & 4  # 4: with Shift
            return Mouse(x, y, "tilt" if sideways else "wheel", wheel=-1 if button & 1 else 1)
        which, before = button & 3, self.at
        self.at = x, y
        if final == "m":
            return Mouse(x, y, "release") if which == 0 else None
        if button & 32:
            if before == self.at and self.cell:
                return None
            return Mouse(x, y, "drag" if which == 0 else "move")
        return Mouse(x, y, "press") if which == 0 else None


class PosixTerminal(Terminal):
    def __init__(self, input_fd=None, output=None):
        super().__init__()
        try:
            import termios
        except ImportError as error:
            raise TerminalUnavailable(str(error)) from None
        self._termios = termios
        self.fd = sys.stdin.fileno() if input_fd is None else input_fd
        self.output = output or sys.stdout
        try:
            self._saved = termios.tcgetattr(self.fd)
        except termios.error as error:
            raise TerminalUnavailable(str(error)) from None
        if os.environ.get("TERM") == "linux":
            self.signs = signs.table(corners=False)
        self.draws_shapes = os.environ.get("TERM") not in SILENT
        self.in_pixels = bool(os.environ.get("KITTY_WINDOW_ID")) and os.environ.get("TERM") == "xterm-kitty"
        self.dressed = "", ""
        if os.environ.get("XTERM_VERSION"):
            self.shape_names = X11_SHAPES
        erase = self._saved[6][termios.VERASE]
        self.parser = InputParser("\x08" if erase == b"\x08" else "\x7f")
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.pending = []
        self._resized = False
        self._old_handler = None
        self._wake_read, self._wake_write = os.pipe()  # the resize signal writes here, to end the wait at once
        os.set_blocking(self._wake_write, False)

    def start(self):
        termios = self._termios
        attributes = termios.tcgetattr(self.fd)
        attributes[0] &= ~(
            termios.IXON
            | termios.ICRNL
            | termios.INLCR
            | termios.IGNCR
            | termios.BRKINT
            | termios.INPCK
            | termios.ISTRIP
        )
        attributes[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
        attributes[6][termios.VMIN], attributes[6][termios.VTIME] = 1, 0
        termios.tcsetattr(self.fd, termios.TCSAFLUSH, attributes)
        if hasattr(signal, "SIGWINCH"):
            self._old_handler = signal.signal(signal.SIGWINCH, self._on_resize)
        self.write(ENTER)
        if os.environ.get("TERM") not in SILENT:
            self.write(QUESTIONS)
        if self.in_pixels and self._measure():
            self.write(PIXELS)
        self.flush()
        self.started = True

    def stop(self):
        self.point("")
        self.dress("", "")
        if self.in_pixels:
            self.write(NO_PIXELS)
        self.write(LEAVE)
        self.flush()
        self._termios.tcsetattr(self.fd, self._termios.TCSAFLUSH, self._saved)
        if hasattr(signal, "SIGWINCH") and self._old_handler is not None:
            signal.signal(signal.SIGWINCH, self._old_handler)
        self.started = False

    def _measure(self):
        """Learns the size of a letter, that changes with the one of its font. False if the terminal does not say it."""
        import fcntl
        import struct

        try:
            said = fcntl.ioctl(self.output.fileno(), self._termios.TIOCGWINSZ, bytes(8))
        except (OSError, ValueError, AttributeError):
            return False
        rows, columns, wide, tall = struct.unpack("HHHH", said)
        if not all((rows, columns, wide, tall)):
            return False
        self.parser.cell = wide / columns, tall / rows
        return True

    def dress(self, back, cursor):
        if (back, cursor) == self.dressed or not self.draws_shapes:
            return
        self.dressed = back, cursor
        for color, change, usual in ((back, 11, 111), (cursor, 12, 112)):
            self.write(f"\033]{change};{color}\033\\" if color else f"\033]{usual}\033\\")

    def _on_resize(self, *_):
        self._resized = True
        try:
            os.write(self._wake_write, b"r")
        except BlockingIOError:
            pass  # there is already one waiting to be read

    def size(self):
        try:
            size = os.get_terminal_size(self.output.fileno())
        except (OSError, ValueError, AttributeError):
            size = os.terminal_size((0, 0))
        # A terminal without a window, like the one of a container or a serial port, can say 0 columns.
        return tuple(size) if all(size) else tuple(shutil.get_terminal_size((80, 24)))

    def write(self, data):
        self.output.write(data)

    def flush(self):
        self.output.flush()

    def _wait(self, timeout):
        """True if a key (or anything else from the terminal) arrives within `timeout`. Python goes on waiting
        after a signal, so a resize also has to arrive through something `select` looks at."""
        ready, _, _ = select.select([self.fd, self._wake_read], [], [], timeout)
        if self._wake_read in ready:
            os.read(self._wake_read, 64)
        return self.fd in ready

    def read(self, timeout=None):
        while True:
            if self._resized:
                self._resized = False
                if self.parser.cell:
                    self._measure()
                return Resize()
            if self.pending:
                return self.pending.pop(0)
            if not self._wait(timeout):
                if self._resized:
                    continue
                if self.parser.buffer:
                    self.pending += self.parser.flush()
                    continue
                return None
            data = os.read(self.fd, 4096)
            if not data:
                raise EOFError
            self.pending += self.parser.feed(self.decoder.decode(data))
            if not self.pending and self.parser.buffer.startswith("\033") and not self._wait(ESCAPE_WAIT):
                self.pending += self.parser.flush()
            if not self.pending and timeout is not None:
                return None
