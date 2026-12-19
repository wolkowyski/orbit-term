"""Draws full screens without flicker and without ever letting a row wrap."""
from menu.ui.text import clip, RESET

HIDE_CURSOR, SHOW_CURSOR = "\033[?25l", "\033[?25h"


class Painter:
    """Writes each frame in one go. Every row is placed at its own position and cut to the window width
    (minus one free column), so a long or wide row can never push the others down. A frame equal to the last
    one is not written again (moving the mouse over something that does not change draws nothing)."""

    def __init__(self, terminal):
        self.terminal = terminal
        self.last = None

    def invalidate(self):
        self.last = None

    def paint(self, rows, cursor=None):
        """`cursor` = (row, column) where to leave the visible cursor, or None to keep it hidden."""
        columns, height = self.terminal.size()
        usable = max(1, columns - 1)
        out = [HIDE_CURSOR]
        for index in range(height):
            row = rows[index] if index < len(rows) else ""
            out.append(f"\033[{index + 1};1H{clip(row.rstrip(' '), usable)}{RESET}\033[K")
        if cursor is not None and 0 <= cursor[0] < height:
            out.append(f"\033[{cursor[0] + 1};{min(cursor[1], usable) + 1}H{SHOW_CURSOR}")
        frame = "".join(out)
        if frame != self.last:
            self.terminal.write(frame)
            self.terminal.flush()
            self.last = frame
