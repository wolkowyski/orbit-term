"""The bar that says which part of something long is in view, and that moves it when it is dragged. It goes over the
edge of a card: the right one or, for the bar of a text that is wider than its card, the one below. The edge goes soft
where the bar runs, so the lit part is seen also in a card whose frame is lit."""

from orbit.ui import style

SLOW = 0.18  # seconds in a place of the bar from which moving to the next one is taking care of where it stops
THUMB, WIDE = "┃", "█"  # thicker with the mouse on it
LYING, TALL = "━", "▄"


class Bar:
    """at: the column where it is or, `lying`, the row.  first, size: the rows (or columns) that it goes along.
    total, shown, start: how much there is, how much is in view and from where.  move: function (new start)."""

    def __init__(self, at, first, size, total, shown, start, move, lying=False):
        self.at, self.first, self.size, self.lying = at, first, size, lying
        self.total, self.shown, self.start, self.move = total, shown, start, move

    @property
    def needed(self):
        return self.total > self.shown > 0 and self.size > 1

    def _long(self):
        """As long as the part in view. A bit shorter if with that each line has its own place in the bar."""
        long = min(self.size - 1, max(1, round(self.size * self.shown / self.total)))
        return max(-(-long // 2), min(long, self.size - (self.total - self.shown)))

    def lit(self):
        """(first, last) of the places of the bar that are lit."""
        free, hidden = self.size - self._long(), self.total - self.shown
        first = self.first + round(free * min(self.start, hidden) / hidden)
        return first, first + self._long() - 1

    def grip(self, x, y):
        """Where it was taken, counted from the beginning of what is lit, or None if it was not there. Beside the lit
        part it comes to the mouse."""
        along, across = (x, y) if self.lying else (y, x)
        if not (self.needed and across == self.at and self.first <= along < self.first + self.size):
            return None
        first, last = self.lit()
        return along - first if first <= along <= last else self._long() // 2

    def drag(self, x, y, grip):
        free, hidden = self.size - self._long(), self.total - self.shown
        along = (x if self.lying else y) - grip - self.first
        self.move(max(0, min(hidden, round(along * hidden / free))))

    def nudge(self, step):
        """One line (or column) more, or less."""
        self.move(max(0, min(self.total - self.shown, self.start + step)))

    def draw(self, rows, held=False):
        """Over rows that are already drawn. held: it is being used, or the mouse is on it."""
        first, last = self.lit()
        paint, thumb = (style.cyan, WIDE) if held else (style.bar, THUMB)
        if self.lying:
            if self.at < len(rows):
                before, after = first - self.first, self.first + self.size - 1 - last
                lit = paint((TALL if held else LYING) * (last - first + 1))
                sign = style.soft_edge("─" * before) + lit + style.soft_edge("─" * after)
                rows[self.at] = style.over(rows[self.at], self.first, sign)
            return
        for row in range(self.first, min(self.first + self.size, len(rows))):
            rows[row] = style.over(rows[row], self.at, paint(thumb) if first <= row <= last else style.soft_edge("│"))


class Grip:
    """The bar that is being dragged. A place of the bar is worth many lines when there are many: going to the next one
    fast moves all of them, and with care, only one. So the bar can stop at every line, as the wheel does.

    Past an end of the bar nothing moves, and coming back it goes on from that end."""

    def __init__(self, number, bar, x, y, now):
        self.number, self.lying, self.grip = number, bar.lying, bar.grip(x, y)
        self.last, self.since = self._along(bar, x, y), now
        first, last = bar.lit()
        if not first <= self.last <= last:
            bar.drag(x, y, self.grip)

    @staticmethod
    def _along(bar, x, y):
        """The place of the bar that is beside the mouse, also when it is past one of its ends."""
        return max(bar.first, min(bar.first + bar.size - 1, x if bar.lying else y))

    def drag(self, bar, x, y, now):
        along = self._along(bar, x, y)
        step, waited = along - self.last, now - self.since
        if not step:
            return
        if self.grip is None:
            self.grip = self.last - bar.lit()[0]
        self.last, self.since = along, now
        if along in (bar.first, bar.first + bar.size - 1):
            bar.move(0 if along == bar.first else bar.total - bar.shown)
            first, last = bar.lit()
            self.grip = max(0, min(last - first, self.grip))
        elif abs(step) > 1 or waited < SLOW:
            bar.drag(*((along, bar.at) if bar.lying else (bar.at, along)), self.grip)
        else:
            bar.nudge(step)
            self.grip = None  # the lit part stays behind the mouse, and goes on from there
