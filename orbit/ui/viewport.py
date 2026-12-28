"""Which part of a screen taller than the window is visible, and what is under the mouse."""

WHEEL_LINES = 1  # lines moved by each step of the mouse wheel


class Viewport:
    """Shows a window over the lines of a screen. `header` lines stay at the top and `footer` lines at the
    bottom; the lines between them scroll. With the keyboard the view follows the focused line; the wheel
    moves it and stops following until the next key. `stick_to_end` keeps the end in view (live output)."""

    def __init__(self, header=0, footer=0, stick_to_end=False):
        self.header, self.footer = header, footer
        self.offset = 0
        self.follow = True
        self.stick_to_end = stick_to_end
        self._layout = None  # (total lines, rows, capacity, largest offset) of the last frame

    def _parts(self, lines):
        header = lines[: self.header]
        footer = lines[len(lines) - self.footer :] if self.footer else []
        body = lines[self.header : len(lines) - self.footer] if self.footer else lines[self.header :]
        return header, body, footer

    def visible(self, lines, rows, focus_row=None):
        """The lines that fit in `rows`. Returns (visible lines, offset of the first body line shown)."""
        rows = max(1, rows)
        header, body, footer = self._parts(lines)
        capacity = max(1, rows - len(header) - len(footer))
        largest = max(0, len(body) - capacity)
        if len(lines) <= rows:
            self.offset = 0
        elif self.follow and focus_row is not None:
            self.offset = focus_row - len(header) - capacity // 2
        elif self.follow and self.stick_to_end:
            self.offset = largest
        self.offset = max(0, min(self.offset, largest))
        self._layout = (len(lines), rows, capacity, largest, len(header))
        if len(lines) <= rows:
            return list(lines), 0
        return (header + body[self.offset : self.offset + capacity] + footer)[:rows], self.offset

    def body(self):
        """(rows for the lines that scroll, how many of these lines are out of view)."""
        return self._layout[2:4] if self._layout else (0, 0)

    def go_to(self, offset):
        """Shows the lines from `offset` on, and stops following. At the end, a view that sticks to it does again."""
        largest = self.body()[1]
        self.offset = max(0, min(largest, offset))
        self.follow = self.stick_to_end and self.offset >= largest

    def wheel(self, direction):
        """One step of the wheel (1 up, -1 down). The offset never goes past the ends."""
        self.go_to(self.offset - WHEEL_LINES * direction)

    def line_at(self, row):
        """The index (in the full list of lines) of what is drawn at window row `row`, or None."""
        if self._layout is None:
            return None
        total, rows, capacity, _, header = self._layout
        if row < 0:
            return None
        if total <= rows:
            return row if row < total else None
        if row < header:
            return row
        if row < header + capacity:
            return header + self.offset + row - header
        footer_row = row - header - capacity
        return total - self.footer + footer_row if footer_row < self.footer else None
