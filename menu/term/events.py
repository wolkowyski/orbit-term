"""What the terminal sends: keys, mouse, pastes and size changes, the same on every system."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Key:
    """A key press. `name` is "char" for a printable character (in `char`) or the key's name: enter, esc, tab,
    backspace, delete, insert, up, down, left, right, home, end, pageup, pagedown, f1... A Ctrl + letter
    combination arrives as the letter with ctrl=True (Ctrl+C is Key("c", ctrl=True))."""
    name: str
    char: str = ""
    ctrl: bool = False
    shift: bool = False
    alt: bool = False

    def is_char(self):
        return self.name == "char" and bool(self.char)

    def is_ctrl(self, letter):
        return self.ctrl and self.name == letter


@dataclass(frozen=True)
class Mouse:
    """A mouse event in window coordinates (column x, row y, both from 0).

    kind: "press" (left button goes down), "release", "drag" (moves with the button down), "move" or "wheel".
    `double`: the press is the second one of a double click (when the system says so).
    `wheel`: 1 up, -1 down."""
    x: int
    y: int
    kind: str
    double: bool = False
    wheel: int = 0

    @property
    def pressed(self):
        return self.kind in ("press", "drag")


@dataclass(frozen=True)
class Paste:
    text: str


@dataclass(frozen=True)
class Resize:
    pass


def key_spec(key):
    """A short name for a key, used for shortcuts: "ctrl+k", "f1", "?", "enter"..."""
    if key.name == "char":
        return key.char
    return ("ctrl+" if key.ctrl else "") + ("shift+" if key.shift and key.name != "char" else "") + key.name
