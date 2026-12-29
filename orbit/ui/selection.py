"""Selecting text with the mouse: click, drag and double click. Shared by text boxes and by the output view."""

import time

from orbit.ui import clip, style
from orbit.ui.text import columns_to_index, highlight_range, strip_ansi, width, word_at

DOUBLE_CLICK_SECONDS = 0.4  # two clicks on the same spot within this time are a double click


class ClickTracker:
    """Tells a double click apart from two separate clicks. Some terminals mark the double click themselves;
    the others only send two presses, so both cases end up here."""

    def __init__(self):
        self._last = None  # (time, place) of the last click

    def press(self, place, double=False, now=None):
        """Returns True if this press completes a double click."""
        now = time.monotonic() if now is None else now
        last = self._last
        if double or (last and now - last[0] < DOUBLE_CLICK_SECONDS and last[1] == place):
            self._last = None
            return True
        self._last = (now, place)
        return False


class TextSelection:
    """A selection over rows of text (the output view): from `anchor` to `cursor`, each one (row, column), in
    reading order like any text selection. Columns are screen columns."""

    def __init__(self):
        self.anchor = self.cursor = None
        self.dragging = False
        self.clicks = ClickTracker()

    def clear(self):
        self.anchor = self.cursor = None
        self.dragging = False

    def active(self):
        return self.anchor is not None and self.anchor != self.cursor

    def press(self, position, rows, double=False, now=None):
        """A click on `position` (row, column). A double click selects the word there."""
        if self.clicks.press(position, double, now):
            plain = strip_ansi(rows[position[0]])
            index = columns_to_index(plain, position[1])
            if index < len(plain):
                start, end = word_at(plain, index)
                self.anchor = (position[0], width(plain[:start]))
                self.cursor = (position[0], width(plain[:end]))
            self.dragging = False
            return
        self.anchor = self.cursor = position
        self.dragging = True

    def drag(self, position):
        if self.dragging:
            self.cursor = position

    def release(self):
        if self.dragging:
            self.dragging = False
            if self.anchor == self.cursor:
                self.clear()

    def select_all(self, rows):
        if rows:
            self.anchor, self.cursor = (0, 0), (len(rows) - 1, width(rows[-1]))
            self.dragging = False

    def range_in_row(self, row, row_width):
        """(start, end) columns of `row` inside the selection, or None."""
        if not self.active():
            return None
        (r0, c0), (r1, c1) = sorted((self.anchor, self.cursor))
        if not r0 <= row <= r1:
            return None
        start = c0 if row == r0 else 0
        end = min(c1 if row == r1 else row_width, row_width)
        return (start, end) if end > start else None

    def text(self, rows, continuations):
        """The selected text, without colors. `continuations[i]` is True when row i continues the line of the
        row before (a long line split by the window), so it is copied without a line break."""
        if not self.active():
            return ""
        (r0, _), (r1, _) = sorted((self.anchor, self.cursor))
        lines = []
        for index in range(r0, min(r1, len(rows) - 1) + 1):
            plain = strip_ansi(rows[index])
            span = self.range_in_row(index, width(plain))
            piece = ""
            if span:
                start, end = columns_to_index(plain, span[0]), columns_to_index(plain, span[1])
                piece = plain[start:end]
            if lines and continuations[index]:
                lines[-1] += piece
            else:
                lines.append(piece)
        return "\n".join(line.rstrip() for line in lines)


class Area(TextSelection):
    """A text in a part of the screen, that may be longer and wider than its place, and what is selected of it.

    lines: all of it.  place: (first row, last row, first column, column after the last) of what is in view.  top, left:
    the first line and the first column in view."""

    def __init__(self):
        super().__init__()
        self.lines, self.place, self.top, self.left = [], None, 0, 0
        self.out = 0  # rows of the screen over the window, if it does not fit in it

    def show(self, lines, place, top=0, left=0):
        """What is drawn now. Another text has nothing selected."""
        if lines is not self.lines and lines != self.lines:
            self.clear()
        self.lines, self.place, self.top, self.left = lines, place, top, left

    def _at(self, x, y):
        """(line, column) of the text that is there, or the closest one."""
        first, _, start, _ = self.place
        return max(0, min(len(self.lines) - 1, self.top + y - first)), max(0, self.left + x - start)

    def takes(self, mouse, row):
        """True if a mouse event was to select something of here. row: the one of the screen where the mouse is."""
        if self.dragging:
            if mouse.kind == "drag":
                self.drag(self._at(mouse.x, mouse.y + self.out))
                return True
            self.release()
        if mouse.kind != "press":
            return False
        if row is None or self.place is None or not self.lines:
            self.clear()
            return False
        first, last, start, end = self.place
        if not (first <= row <= last and start <= mouse.x < end):
            self.clear()
            return False
        self.out = row - mouse.y
        self.press(self._at(mouse.x, row), self.lines, mouse.double)
        return True

    def pull(self, y):
        """1 or -1 if the mouse is over or under it while something is being selected."""
        if not self.dragging or self.place is None:
            return 0
        return 1 if y + self.out < self.place[0] else -1 if y + self.out > self.place[1] else 0

    def painted(self, number, line):
        """A line with what is selected of it."""
        span = self.range_in_row(number, width(line))
        return highlight_range(line, *span, style.SELECTION if style.enabled() else style.INVERSE) if span else line

    def copy(self):
        """Copies it and returns what to say."""
        return clip.copy(self.text(self.lines, [False] * len(self.lines)))
