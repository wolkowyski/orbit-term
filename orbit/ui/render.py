"""Draws full screens without flicker and without ever letting a row wrap."""

import re

from orbit.ui import style
from orbit.ui.text import RESET, clip, sanitize, window

HIDE_CURSOR, SHOW_CURSOR = "\033[?25l", "\033[?25h"
_RESETS = re.compile(r"\033\[0*m")


def on_base(row, base):
    """A row painted over the theme's background: it starts with it and goes back to it after every color."""
    return base + _RESETS.sub(lambda m: m.group(0) + base, row) if base else row


class Painter:
    """Writes each frame in one go, and of each frame only the rows that changed. Every row is placed at its own
    position, cut to the window width (minus one free column) and cleaned of any code that is not a color, so
    whatever a file, a commit or a program says it can never move the cursor or push the other rows."""

    def __init__(self, terminal):
        self.terminal = terminal
        self.last = None  # (window size, rows, cursor) of the last frame
        self.pointer = None  # (column, row) of the mouse, or None if the last thing used was the keyboard

    def invalidate(self):
        self.last = None

    def paint(self, rows, cursor=None, shift=0):
        """`cursor` = (row, column) where to leave the visible cursor, or None to keep it hidden. `shift` moves
        everything that many columns to the right (or to the left, if negative), for the sliding transition."""
        columns, height = self.terminal.size()
        usable = max(1, columns - 1)
        base, signs = style.base(), self.terminal.signs
        same_window = self.last is not None and self.last[0] == (columns, height)
        before = self.last[1] if same_window else [None] * height
        drawn, out = [], []
        for index in range(height):
            row = sanitize(rows[index]) if index < len(rows) else ""
            if shift > 0:
                row = " " * shift + row
            elif shift < 0:
                row = window(row, -shift, usable)
            row = row.translate(signs) if signs else row
            row = on_base(f"{clip(row.rstrip(' '), usable)}{RESET}", base)
            drawn.append(row)
            if row != before[index]:
                out.append(f"\033[{index + 1};1H{row}\033[K")
        if not out and same_window and cursor == self.last[2]:
            return
        if cursor is not None and 0 <= cursor[0] < height:
            out.append(f"\033[{cursor[0] + 1};{min(cursor[1], usable) + 1}H{SHOW_CURSOR}")
        self.terminal.write(HIDE_CURSOR + "".join(out))
        self.terminal.flush()
        self.last = (columns, height), drawn, cursor
