"""The Windows console (conhost and Windows Terminal), read directly with the console API."""

import os
import sys
import time

from orbit.term.answers import QUESTIONS, Answers
from orbit.term.base import Terminal, TerminalUnavailable
from orbit.term.events import Colors, Key, Mouse, Resize
from orbit.ui import signs

KEY_EVENT, MOUSE_EVENT, WINDOW_BUFFER_SIZE_EVENT = 0x0001, 0x0002, 0x0004
# Window events + mouse + extended flags (this turns Quick Edit off, otherwise the mouse never arrives). Ctrl+C
# is not processed by the console: it arrives as a key and the menu decides what it does.
INPUT_MODE = 0x0008 | 0x0010 | 0x0080
OUTPUT_MODE = 0x0001 | 0x0004  # processed output + escape codes (colors, cursor moves)
MOUSE_MOVED, DOUBLE_CLICK, MOUSE_WHEELED, MOUSE_HWHEELED = 0x0001, 0x0002, 0x0004, 0x0008
LEFT_BUTTON = 0x0001
CTRL_STATE, SHIFT_STATE, ALT_STATE = 0x000C, 0x0010, 0x0003

# The console does not say when the mouse leaves its window. If the pointer is farther than this from where it was the
# last time that the console said something, it is over another thing.
LOOK, FAR = 0.25, 48  # seconds between two looks, and pixels
ALT_KEY = 0x12
VIRTUAL_KEYS = {
    0x08: "backspace",
    0x09: "tab",
    0x0D: "enter",
    0x1B: "esc",
    0x21: "pageup",
    0x22: "pagedown",
    0x23: "end",
    0x24: "home",
    0x25: "left",
    0x26: "up",
    0x27: "right",
    0x28: "down",
    0x2D: "insert",
    0x2E: "delete",
    **{0x70 + i: f"f{i + 1}" for i in range(12)},
}


def enable_colors():
    """For plain text: makes the console understand color codes. False if it cannot (an old console)."""
    try:
        console = WindowsConsole()
    except (TerminalUnavailable, OSError):
        return False
    return console._set_output(console._saved_output.value | OUTPUT_MODE)


def translate_key(virtual_key, char, state):
    """A key press of the console as a Key (None for keys that mean nothing alone, like Shift)."""
    ctrl, shift = bool(state & CTRL_STATE), bool(state & SHIFT_STATE)
    alt = bool(state & ALT_STATE)
    if virtual_key in VIRTUAL_KEYS:
        return Key(VIRTUAL_KEYS[virtual_key], ctrl=ctrl, shift=shift, alt=alt)
    if char and char != "\x00":
        if char < " ":  # Ctrl + letter arrives as a control character (Ctrl+C is "\x03")
            return Key(chr(ord(char) + 96), ctrl=True, shift=shift)
        if char == "\x7f":
            return Key("backspace", ctrl=ctrl)
        return Key("char", char)  # AltGr combinations also come with Ctrl and Alt: they are characters
    if ctrl and 0x41 <= virtual_key <= 0x5A:  # some keyboards send Ctrl+V without a character
        return Key(chr(virtual_key).lower(), ctrl=True, shift=shift)
    return None


class KeyTranslator:
    """Turns the console's key records into Key events. Two characters do not arrive as one simple key press: an
    emoji comes in two halves, and what is typed (or pasted) with Alt + numbers comes when Alt is released. What the
    terminal answers about its colors comes letter by letter, with an Esc that no key gives."""

    def __init__(self):
        self.half = ""
        self.answers, self.answer = Answers(), ""

    def _part_of_an_answer(self, down, char):
        """Joins the letters of an answer. Returns its colors with the last one."""
        self.answer += char.strip("\x00") if down else ""
        taken, colors = self.answers.read(self.answer)
        if taken != 0 and self.answer not in ("\x1b", "\x1b["):
            self.answer = ""
        return colors

    def translate(self, down, virtual_key, char, state):
        if virtual_key in VIRTUAL_KEYS:
            self.answer = ""  # a key of the person: no answer has one
        elif self.answer or (down and char == "\x1b"):
            return self._part_of_an_answer(down, char)
        if not down and not (virtual_key == ALT_KEY and char not in ("", "\x00")):
            return None
        if "\ud800" <= char <= "\udbff":
            self.half = char
            return None
        if "\udc00" <= char <= "\udfff":
            pair, self.half = self.half + char, ""
            return Key("char", pair.encode("utf-16", "surrogatepass").decode("utf-16")) if len(pair) == 2 else None
        return translate_key(virtual_key, char, state if down else 0)


def colors_of_table(table, attributes):
    """The colors of the classic console: its table of 16 (0x00BBGGRR, with red and blue in the other order than the
    rest of the terminals) and which ones it uses for the letters and the background."""
    written = [f"#{color & 0xFF:02X}{color >> 8 & 0xFF:02X}{color >> 16 & 0xFF:02X}" for color in table]
    palette = {n: written[(n & 8) | (n & 1) << 2 | (n & 2) | (n & 4) >> 2] for n in range(16)}
    return Colors(written[attributes & 15], written[attributes >> 4 & 15], palette)


def wheel_direction(buttons):
    high = (buttons >> 16) & 0xFFFF
    delta = high - 0x10000 if high >= 0x8000 else high  # the wheel amount is a signed number
    return (delta > 0) - (delta < 0)  # each event is one step, whatever its size


class MouseTranslator:
    """Turns the console's mouse records into press / drag / release / move / wheel events. The console only
    says which buttons are down, so the translator remembers whether the left one was down before."""

    def __init__(self):
        self.down = False

    def translate(self, x, y, buttons, flags, state=0):
        left = bool(buttons & LEFT_BUTTON)
        if flags & (MOUSE_WHEELED | MOUSE_HWHEELED):
            direction = wheel_direction(buttons)
            if flags & MOUSE_HWHEELED:
                direction = -direction  # to the right is positive here, and up in the usual one
            kind = "tilt" if flags & MOUSE_HWHEELED or state & SHIFT_STATE else "wheel"
            return Mouse(x, y, kind, wheel=direction) if direction else None
        was_down, self.down = self.down, left
        if flags & DOUBLE_CLICK:
            return Mouse(x, y, "press", double=True) if left else None
        if flags & MOUSE_MOVED:
            if left:
                return Mouse(x, y, "drag" if was_down else "press")
            return Mouse(x, y, "release" if was_down else "move")
        if left and not was_down:
            return Mouse(x, y, "press")
        if not left and was_down:
            return Mouse(x, y, "release")
        return None


class WindowsConsole(Terminal):
    draws_shapes = True

    def __init__(self):
        super().__init__()
        if os.name != "nt":
            raise TerminalUnavailable("not Windows")
        import ctypes

        self._ctypes = ctypes
        self._k32, self._user32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
        self._define_types()
        self.input = self._k32.GetStdHandle(0xFFFFFFF6)  # STD_INPUT_HANDLE (-10)
        self.output = self._k32.GetStdHandle(0xFFFFFFF5)  # STD_OUTPUT_HANDLE (-11)
        self._saved_input, self._saved_output = ctypes.c_ulong(), ctypes.c_ulong()
        if not (
            self.input
            and self._k32.GetConsoleMode(self.input, ctypes.byref(self._saved_input))
            and self._k32.GetConsoleMode(self.output, ctypes.byref(self._saved_output))
        ):
            raise TerminalUnavailable("this is not a console (Git Bash, a pipe...)")
        if not self._set_output(self._saved_output.value | OUTPUT_MODE):
            raise TerminalUnavailable("this console does not understand escape codes (the old, legacy one)")
        self._set_output(self._saved_output.value)
        self.mouse, self.keys = MouseTranslator(), KeyTranslator()
        self.seen_at = None  # where the pointer was on the desktop with the last thing said of the mouse
        self.signs = self._signs_it_lacks()

    def _signs_it_lacks(self):
        """The classic console draws with one font, that is seldom one with every sign. The other terminals look for
        what is missing in more fonts, and say here that their letters have no width."""
        font = self._FontInfo(cbSize=self._ctypes.sizeof(self._FontInfo))
        if (
            not self._k32.GetCurrentConsoleFontEx(self.output, False, self._ctypes.byref(font))
            or font.dwFontSize.X == 0
        ):
            return None
        return None if font.FaceName.startswith("Cascadia") else signs.table(corners=font.FaceName == "Consolas")

    def _define_types(self):
        ctypes = self._ctypes

        class Coord(ctypes.Structure):
            _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

        class Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class KeyRecord(ctypes.Structure):
            _fields_ = [
                ("bKeyDown", ctypes.c_int),
                ("wRepeatCount", ctypes.c_ushort),
                ("wVirtualKeyCode", ctypes.c_ushort),
                ("wVirtualScanCode", ctypes.c_ushort),
                ("uChar", ctypes.c_wchar),
                ("dwControlKeyState", ctypes.c_ulong),
            ]

        class MouseRecord(ctypes.Structure):
            _fields_ = [
                ("dwMousePosition", Coord),
                ("dwButtonState", ctypes.c_ulong),
                ("dwControlKeyState", ctypes.c_ulong),
                ("dwEventFlags", ctypes.c_ulong),
            ]

        class EventUnion(ctypes.Union):
            _fields_ = [("Key", KeyRecord), ("Mouse", MouseRecord)]

        class InputRecord(ctypes.Structure):
            _fields_ = [("EventType", ctypes.c_ushort), ("Event", EventUnion)]

        class ScreenInfo(ctypes.Structure):
            _fields_ = [
                ("dwSize", Coord),
                ("dwCursorPosition", Coord),
                ("wAttributes", ctypes.c_ushort),
                ("srWindow", ctypes.c_short * 4),
                ("dwMaximumWindowSize", Coord),
            ]

        class FullInfo(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_ulong),
                ("dwSize", Coord),
                ("dwCursorPosition", Coord),
                ("wAttributes", ctypes.c_ushort),
                ("srWindow", ctypes.c_short * 4),
                ("dwMaximumWindowSize", Coord),
                ("wPopupAttributes", ctypes.c_ushort),
                ("bFullscreenSupported", ctypes.c_int),
                ("ColorTable", ctypes.c_uint32 * 16),
            ]

        class FontInfo(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_ulong),
                ("nFont", ctypes.c_ulong),
                ("dwFontSize", Coord),
                ("FontFamily", ctypes.c_uint),
                ("FontWeight", ctypes.c_uint),
                ("FaceName", ctypes.c_wchar * 32),
            ]

        self._InputRecord, self._ScreenInfo, self._FullInfo = InputRecord, ScreenInfo, FullInfo
        self._FontInfo, self._Point = FontInfo, Point
        k32 = self._k32
        k32.GetCurrentConsoleFontEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(FontInfo)]
        k32.GetConsoleScreenBufferInfoEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(FullInfo)]
        k32.GetStdHandle.argtypes, k32.GetStdHandle.restype = [ctypes.c_ulong], ctypes.c_void_p
        k32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        k32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        k32.FlushConsoleInputBuffer.argtypes = [ctypes.c_void_p]
        k32.ReadConsoleInputW.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(InputRecord),
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
        ]
        k32.GetConsoleScreenBufferInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(ScreenInfo)]
        k32.WaitForSingleObject.argtypes, k32.WaitForSingleObject.restype = (
            [ctypes.c_void_p, ctypes.c_ulong],
            ctypes.c_ulong,
        )

    # --- start and stop ---

    def _set_output(self, mode):
        return bool(self._k32.SetConsoleMode(self.output, mode))

    def start(self):
        self._k32.SetConsoleMode(self.input, INPUT_MODE)
        self._set_output(self._saved_output.value | OUTPUT_MODE)
        self._k32.FlushConsoleInputBuffer(self.input)
        self.write("\033[?1049h\033[?25l" + QUESTIONS)
        self.flush()
        self.mouse = MouseTranslator()
        self.started = True

    def stop(self):
        self.point("")
        self.write("\033[0m\033[?25h\033[?1049l")
        self.flush()
        self._k32.SetConsoleMode(self.input, self._saved_input.value)
        self._set_output(self._saved_output.value)
        self.started = False

    # --- drawing ---

    def colors(self):
        """The ones of the classic console. Windows Terminal always says the usual ones here, and the real ones when it
        answers."""
        info = self._FullInfo(cbSize=self._ctypes.sizeof(self._FullInfo))
        if not self._k32.GetConsoleScreenBufferInfoEx(self.output, self._ctypes.byref(info)):
            return None
        return colors_of_table(list(info.ColorTable), info.wAttributes)

    def _window(self):
        info = self._ScreenInfo()
        if not self._k32.GetConsoleScreenBufferInfo(self.output, self._ctypes.byref(info)):
            raise OSError("the console could not be read")
        return info.srWindow

    def size(self):
        left, top, right, bottom = self._window()
        return right - left + 1, bottom - top + 1

    def write(self, data):
        sys.stdout.write(data)

    def flush(self):
        sys.stdout.flush()

    # --- reading ---

    def _pointer(self):
        """Where the pointer is on the desktop, or None if it is not known (from another computer, for example)."""
        place = self._Point()
        return (place.x, place.y) if self._user32.GetCursorPos(self._ctypes.byref(place)) else None

    def _is_far(self):
        now = self._pointer()
        return now is not None and max(abs(a - b) for a, b in zip(now, self.seen_at, strict=True)) > FAR

    def read(self, timeout=None):
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            left = None if deadline is None else max(0.0, deadline - time.monotonic())
            waits = min(LOOK, LOOK if left is None else left) if self.seen_at else left
            milliseconds = 0xFFFFFFFF if waits is None else int(waits * 1000)
            if self._k32.WaitForSingleObject(self.input, milliseconds) != 0:
                if self.seen_at and not self.mouse.down and self._is_far():
                    self.seen_at = None
                    return Mouse(-1, -1, "leave")
                if waits == left:
                    return None
                continue
            record, count = self._InputRecord(), self._ctypes.c_ulong()
            if not self._k32.ReadConsoleInputW(self.input, self._ctypes.byref(record), 1, self._ctypes.byref(count)):
                raise OSError("the console could not be read")
            event = self._translate(record)
            if event is not None:
                return event
            if deadline is not None and time.monotonic() >= deadline:
                return None

    def _translate(self, record):
        if record.EventType == KEY_EVENT:
            key = record.Event.Key
            return self.keys.translate(key.bKeyDown, key.wVirtualKeyCode, key.uChar, key.dwControlKeyState)
        if record.EventType == MOUSE_EVENT:
            mouse = record.Event.Mouse
            self.seen_at = self._pointer()
            left, top, _, _ = self._window()  # the console gives buffer positions; the menu wants window ones
            return self.mouse.translate(
                mouse.dwMousePosition.X - left,
                mouse.dwMousePosition.Y - top,
                mouse.dwButtonState,
                mouse.dwEventFlags,
                mouse.dwControlKeyState,
            )
        if record.EventType == WINDOW_BUFFER_SIZE_EVENT:
            return Resize()
        return None
