"""What the terminal sends: keys, mouse, pastes and size changes, the same on every system."""

from collections import namedtuple


class Key(namedtuple("Key", "name char ctrl shift alt", defaults=("", False, False, False))):
    """A key press. `name` is "char" for a printable character (in `char`) or the key's name: enter, esc, tab,
    backspace, delete, insert, up, down, left, right, home, end, pageup, pagedown, f1... A Ctrl + letter
    combination arrives as the letter with ctrl=True (Ctrl+C is Key("c", ctrl=True))."""

    __slots__ = ()

    def is_char(self):
        return self.name == "char" and bool(self.char)

    def is_ctrl(self, letter):
        return self.ctrl and self.name == letter

    def spec(self):
        """A short name for the key, used for shortcuts: "ctrl+k", "f1", "?", "shift+tab"..."""
        if self.name == "char":
            return self.char
        return ("ctrl+" if self.ctrl else "") + ("shift+" if self.shift else "") + self.name


class Mouse(namedtuple("Mouse", "x y kind double wheel", defaults=(False, 0))):
    """A mouse event in window coordinates (column x, row y, both from 0).

    kind: "press" (left button goes down), "release", "drag" (moves with the button down), "move", "wheel", "tilt"
    (the wheel that goes sideways, or the usual one with Shift) or "leave" (it is not over the window any more).
    `double`: the press is the second one of a double click (when the system says so).
    `wheel`: 1 up or to the left, -1 down or to the right."""

    __slots__ = ()


Paste = namedtuple("Paste", "text")
Resize = namedtuple("Resize", "")
# The real colors of the terminal, as «#RRGGBB»: its letters, its background and {number: color} of its own 16.
Colors = namedtuple("Colors", "letters back palette")
