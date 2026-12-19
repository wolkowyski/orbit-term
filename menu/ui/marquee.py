"""The text that does not fit and slides while the mouse rests on it. One clock for every screen."""
from menu.ui.text import slide_offset, window, cut, width

STEP_SECONDS = 0.15   # how often a sliding text moves one column
PAUSE_STEPS = 6       # steps it waits at the end (6 x 150 ms, almost one second)


class Marquee:
    """Keeps the step of the sliding text. `target` is whatever the mouse points at (any hashable value). After
    `delay` seconds over the same target the text starts to move, one column every STEP_SECONDS. Pointing at
    something else starts again from the beginning."""

    def __init__(self, delay=0.0):
        self.delay = delay
        self.target = None
        self.step = None
        self._since = 0.0
        self._next = 0.0

    def point(self, target, now):
        if target != self.target:
            self.target, self.step, self._since = target, None, now
            if self.delay <= 0 and target is not None:
                self.step, self._next = 0, now + STEP_SECONDS

    def stop(self):
        self.target, self.step = None, None

    def tick(self, now):
        """Moves the text if it is time. Returns (changed, when to look again or None)."""
        if self.target is None:
            return False, None
        if self.step is None:
            start = self._since + self.delay
            if now < start:
                return False, start
            self.step, self._next = 0, now + STEP_SECONDS
            return True, self._next
        if now >= self._next:
            self.step += 1
            self._next = now + STEP_SECONDS
            return True, self._next
        return False, self._next

    def step_for(self, target):
        return self.step if target is not None and target == self.target else None


def fit(text, columns, step=None, shown=None):
    """`text` in `columns` columns: cut with dots, or sliding (when `step` is not None) to show all of it.
    `shown` is what to show when it is not sliding (for example, a shortened label). Returns (text, was cut)."""
    is_cut = width(text) > columns or (shown is not None and shown != text)
    if not is_cut:
        return text, False
    if step is not None:
        return window(text, slide_offset(step, max(0, width(text) - columns), PAUSE_STEPS), columns), True
    return cut(text if shown is None else shown, columns), True
