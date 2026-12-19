"""Selecting text with the mouse: click, drag and double click. Shared by text boxes and by the output view."""
import time

from menu.ui.text import strip_ansi, word_at, columns_to_index, width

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

    def reset(self):
        self._last = None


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
