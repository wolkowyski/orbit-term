"""Draws full screens without flicker and without ever letting a row wrap."""

import re
import time

from orbit.ui import style
from orbit.ui.text import RESET, clip, sanitize, window

HIDE_CURSOR, SHOW_CURSOR = "\033[?25l", "\033[?25h"
# What is between them is seen at once: no terminal shows the cursor on its way from one row to the next.
TOGETHER, DONE = "\033[?2026h", "\033[?2026l"
PARK = 0.6  # seconds
_RESETS = re.compile(r"\033\[0*m")


def on_base(row, base):
    """A row painted over the theme's background: it starts with it and goes back to it after every color."""
    return base + _RESETS.sub(lambda m: m.group(0) + base, row) if base else row


class Painter:
    """Writes each frame in one go, and of each frame only the rows that changed. Every row is placed at its own
    position, cut to the window width (minus one free column) and cleaned of any code that is not a color, so
    whatever a file, a commit or a program says it can never move the cursor or push the other rows.

    Some terminals draw the cursor of the text flying from where it was to where it is, also if it was hidden there. So
    it never stays where the last row was written: hidden, it waits in the place where it will be seen next. It goes
    there a moment after it is hidden, when its trail has faded."""

    def __init__(self, terminal, clock=time.monotonic):
        self.terminal, self.clock = terminal, clock
        self.last = None  # (window size, rows, cursor) of the last frame
        self.place, self.hidden_at = (0, 0), -PARK  # where the cursor is, and since when nobody sees it
        self.parks_at = None  # when to paint again only for that
        self.pointer = None  # (column, row) of the mouse, or None if the last thing used was the keyboard

    def invalidate(self):
        self.last = None

    def _place(self, cursor, rest):
        """Where the cursor goes with this frame."""
        self.parks_at = None
        if cursor is not None:
            self.hidden_at = None
            return cursor
        self.hidden_at = self.clock() if self.hidden_at is None else self.hidden_at
        if rest is None or rest == self.place:
            return self.place
        if self.clock() < self.hidden_at + PARK:
            self.parks_at = self.hidden_at + PARK
            return self.place
        return rest

    def paint(self, rows, cursor=None, shift=0, rest=None):
        """`cursor` = (row, column) where to leave the visible cursor, or None to keep it hidden; `rest` = where it
        will be seen the next time. `shift` moves everything that many columns to the right (or to the left, if
        negative), for the sliding transition."""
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
        cursor = (cursor[0], min(cursor[1], usable)) if cursor is not None and 0 <= cursor[0] < height else None
        place = self._place(cursor, rest)
        if not out and same_window and cursor == self.last[2] and place == self.place:
            return
        self.place = place
        out.append(f"\033[{min(place[0], height - 1) + 1};{place[1] + 1}H{SHOW_CURSOR if cursor else ''}")
        self.terminal.write(TOGETHER + HIDE_CURSOR + "".join(out) + DONE)
        self.terminal.flush()
        self.last = (columns, height), drawn, cursor
