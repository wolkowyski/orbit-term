"""The Windows console (conhost and Windows Terminal), read directly with the console API."""

import os
import sys
import time

from orbit.term.base import Terminal, TerminalUnavailable
from orbit.term.events import Key, Mouse, Resize

KEY_EVENT, MOUSE_EVENT, WINDOW_BUFFER_SIZE_EVENT = 0x0001, 0x0002, 0x0004
# Window events + mouse + extended flags (this turns Quick Edit off, otherwise the mouse never arrives). Ctrl+C
# is not processed by the console: it arrives as a key and the menu decides what it does.
INPUT_MODE = 0x0008 | 0x0010 | 0x0080
OUTPUT_MODE = 0x0001 | 0x0004  # processed output + escape codes (colors, cursor moves)
MOUSE_MOVED, DOUBLE_CLICK, MOUSE_WHEELED, MOUSE_HWHEELED = 0x0001, 0x0002, 0x0004, 0x0008
LEFT_BUTTON = 0x0001
CTRL_STATE, SHIFT_STATE, ALT_STATE = 0x000C, 0x0010, 0x0003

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
    emoji comes in two halves, and what is typed (or pasted) with Alt + numbers comes when Alt is released."""

    def __init__(self):
        self.half = ""

    def translate(self, down, virtual_key, char, state):
        if not down and not (virtual_key == ALT_KEY and char not in ("", "\x00")):
            return None
        if "\ud800" <= char <= "\udbff":
            self.half = char
            return None
        if "\udc00" <= char <= "\udfff":
            pair, self.half = self.half + char, ""
            return Key("char", pair.encode("utf-16", "surrogatepass").decode("utf-16")) if len(pair) == 2 else None
        return translate_key(virtual_key, char, state if down else 0)


def wheel_direction(buttons):
    high = (buttons >> 16) & 0xFFFF
    delta = high - 0x10000 if high >= 0x8000 else high  # the wheel amount is a signed number
    return (delta > 0) - (delta < 0)  # each event is one step, whatever its size


class MouseTranslator:
    """Turns the console's mouse records into press / drag / release / move / wheel events. The console only
    says which buttons are down, so the translator remembers whether the left one was down before."""

    def __init__(self):
        self.down = False

    def translate(self, x, y, buttons, flags):
        left = bool(buttons & LEFT_BUTTON)
        if flags & MOUSE_HWHEELED:
            return None
        if flags & MOUSE_WHEELED:
            direction = wheel_direction(buttons)
            return Mouse(x, y, "wheel", wheel=direction) if direction else None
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
    def __init__(self):
        super().__init__()
        if os.name != "nt":
            raise TerminalUnavailable("not Windows")
        import ctypes

        self._ctypes = ctypes
        self._k32 = ctypes.WinDLL("kernel32")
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

    def _define_types(self):
        ctypes = self._ctypes

        class Coord(ctypes.Structure):
            _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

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

        self._InputRecord, self._ScreenInfo = InputRecord, ScreenInfo
        k32 = self._k32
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
        self.write("\033[?1049h\033[?25l")
        self.flush()
        self._k32.FlushConsoleInputBuffer(self.input)
        self.mouse = MouseTranslator()
        self.started = True

    def stop(self):
        self.write("\033[0m\033[?25h\033[?1049l")
        self.flush()
        self._k32.SetConsoleMode(self.input, self._saved_input.value)
        self._set_output(self._saved_output.value)
        self.started = False

    # --- drawing ---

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

    def read(self, timeout=None):
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            remaining = 0xFFFFFFFF if deadline is None else max(0, int((deadline - time.monotonic()) * 1000))
            if self._k32.WaitForSingleObject(self.input, remaining) != 0:
                return None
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
            left, top, _, _ = self._window()  # the console gives buffer positions; the menu wants window ones
            return self.mouse.translate(
                mouse.dwMousePosition.X - left, mouse.dwMousePosition.Y - top, mouse.dwButtonState, mouse.dwEventFlags
            )
        if record.EventType == WINDOW_BUFFER_SIZE_EVENT:
            return Resize()
        return None
