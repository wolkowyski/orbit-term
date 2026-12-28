"""The bar that says which part of something long is in view, and that moves it when it is dragged. It goes over the
edge of a card: the right one or, for the bar of a text that is wider than its card, the one below."""

from orbit.ui import style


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
        return min(self.size - 1, max(1, round(self.size * self.shown / self.total)))

    def lit(self):
        """(first, last) of the places of the bar that are lit."""
        free, hidden = self.size - self._long(), self.total - self.shown
        first = self.first + round(free * min(self.start, hidden) / hidden)
        return first, first + self._long() - 1

    def grip(self, x, y):
        """Where it was taken, counted from the beginning of what is lit, or None if it was not there. Beside the lit
        part it comes to the mouse. An upright one can also be taken from the space beside it: a column is very thin."""
        along, across = (x, y) if self.lying else (y, x)
        near = across == self.at if self.lying else self.at - 1 <= across <= self.at
        if not (self.needed and near and self.first <= along < self.first + self.size):
            return None
        first, last = self.lit()
        return along - first if first <= along <= last else self._long() // 2

    def drag(self, x, y, grip):
        free, hidden = self.size - self._long(), self.total - self.shown
        along = (x if self.lying else y) - grip - self.first
        self.move(max(0, min(hidden, round(along * hidden / free))))

    def draw(self, rows):
        """Over rows that are already drawn."""
        first, last = self.lit()
        if self.lying:
            if self.at < len(rows):
                sign = style.cyan("━" * (last - first + 1))
                rows[self.at] = style.over(rows[self.at], first, sign)
            return
        for row in range(first, min(last + 1, len(rows))):
            rows[row] = style.over(rows[row], self.at, style.cyan("┃"))
