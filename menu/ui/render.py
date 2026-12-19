"""Draws full screens without flicker and without ever letting a row wrap."""
import re

from menu.ui import style
from menu.ui.text import clip, window, RESET

HIDE_CURSOR, SHOW_CURSOR = "\033[?25l", "\033[?25h"
_RESETS = re.compile(r"\033\[0*m")


def on_base(row, base):
    """A row painted over the theme's background: it starts with it and goes back to it after every color."""
    return base + _RESETS.sub(lambda m: m.group(0) + base, row) if base else row


class Painter:
    """Writes each frame in one go. Every row is placed at its own position and cut to the window width
    (minus one free column), so a long or wide row can never push the others down. A frame equal to the last
    one is not written again (moving the mouse over something that does not change draws nothing)."""

    def __init__(self, terminal):
        self.terminal = terminal
        self.last = None

    def invalidate(self):
        self.last = None

    def paint(self, rows, cursor=None, shift=0):
        """`cursor` = (row, column) where to leave the visible cursor, or None to keep it hidden. `shift` moves
        everything that many columns to the right (or to the left, if negative), for the sliding transition."""
        columns, height = self.terminal.size()
        usable = max(1, columns - 1)
        base = style.base()
        out = [HIDE_CURSOR]
        for index in range(height):
            row = rows[index] if index < len(rows) else ""
            if shift > 0:
                row = " " * shift + row
            elif shift < 0:
                row = window(row, -shift, usable)
            row = on_base(f"{clip(row.rstrip(' '), usable)}{RESET}", base)
            out.append(f"\033[{index + 1};1H{row}\033[K")
        if cursor is not None and 0 <= cursor[0] < height:
            out.append(f"\033[{cursor[0] + 1};{min(cursor[1], usable) + 1}H{SHOW_CURSOR}")
        frame = "".join(out)
        if frame != self.last:
            self.terminal.write(frame)
            self.terminal.flush()
            self.last = frame
