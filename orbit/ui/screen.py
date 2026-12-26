"""The base of every full screen and the single loop that runs them.

A screen never touches the terminal: it returns its lines in `render` and receives keys and mouse events
already translated. The loop draws, scrolls with the wheel and tells the screen which line is under the
mouse, the same way for every screen."""

import time

from orbit.term.events import Colors, Key, Mouse, Paste, Resize
from orbit.ui import style
from orbit.ui.marquee import Marquee
from orbit.ui.text import cut, pad, width
from orbit.ui.viewport import Viewport


class Frame:
    """What a screen draws. zones = {key: (line, first column, column after the last)} of what can be
    clicked; `cursor` = (line, column) of the visible cursor or None; `focus` = line to keep in view with the
    keyboard; `header`/`footer` = lines that never scroll; `stick_to_end` keeps the last line in view.
    `decorate` = function (line number, text) -> text, called only for the lines in view: what is costly or changes
    all the time (cutting, a selection, a sliding text) goes there, so a text of any length is as fast."""

    def __init__(
        self, lines, zones=None, cursor=None, focus=None, header=0, footer=0, stick_to_end=False, decorate=None
    ):
        self.lines, self.zones, self.cursor, self.focus = lines, zones or {}, cursor, focus
        self.header, self.footer, self.stick_to_end, self.decorate = header, footer, stick_to_end, decorate
        self.more = None  # (line, column where it ends) to say how much is out of sight, when something is


def hit(zones, line, column):
    """The key of the zone at (line, column), or None."""
    if line is None:
        return None
    return next((key for key, (row, start, end) in zones.items() if row == line and start <= column < end), None)


def closest(places, here, name):
    """The key of the place that is next to `here` going «up», «down», «left» or «right», or None. places: {key: (line,
    first column, column after the last)}. Up and down stay in the column if there is something in it."""
    row, start, end = here
    step = 1 if name in ("down", "right") else -1
    if name in ("up", "down"):
        ahead = {key: place for key, place in places.items() if (place[0] - row) * step > 0}
        ahead = {key: place for key, place in ahead.items() if place[1] < end and start < place[2]} or ahead
        return min(ahead, key=lambda key: (abs(ahead[key][0] - row), abs(ahead[key][1] - start)), default=None)
    ahead = {key: place for key, place in places.items() if (place[1] - start) * step > 0}
    return min(ahead, key=lambda key: (abs(ahead[key][1] - start), abs(ahead[key][0] - row)), default=None)


class Screen:
    """keys_help: «[Enter] open  [Esc] back», the keys of this screen, that F1 shows before the ones of all of them.
    None: F1 is one more key."""

    marquee_delay = 0.0
    keys_help = ""
    session = None

    def __init__(self):
        self.done = False
        self.result = None
        self.marquee = Marquee(self.marquee_delay)
        self.clock = time.monotonic

    def now(self):
        return self.clock()

    def finish(self, value=None):
        self.done, self.result = True, value

    def render(self, columns, rows):
        raise NotImplementedError

    def on_key(self, key):
        if key.is_ctrl("c"):
            raise KeyboardInterrupt

    def on_mouse(self, mouse, line, frame):
        pass

    def on_paste(self, text):
        pass

    def tick(self, now):
        """For screens with animation. Returns (redraw now, when to look again or None)."""
        return self.marquee.tick(now)


SAME = object()  # the mouse is on what it was
SLIDE_STEPS = (8, 5, 3, 1)  # columns away from its place in each frame of the sliding transition
SLIDE_FRAME = 0.022  # seconds per frame: the whole slide takes less than a tenth of a second


def run(screen, terminal, painter, clock=time.monotonic, slide=0):
    """Shows `screen` until it finishes and returns its result. `slide`: 1 makes the screen come in from the
    right (going deeper), -1 from the left (going back), 0 just appears."""
    viewport = Viewport()
    screen.clock = clock
    painter.invalidate()
    if slide:
        _slide_in(screen, terminal, painter, viewport, slide)
    pressed = False
    under = None  # what the mouse was on, if it may be on another thing now: the screen is new, or it scrolled
    while not screen.done:
        columns, rows = terminal.size()
        frame, visible, offset = _look(screen, viewport, columns, rows)
        if under is not SAME and _point(screen, frame, viewport, painter.pointer, under):
            frame, visible, offset = _look(screen, viewport, columns, rows)
        under = SAME
        painter.paint(visible, _window_cursor(frame, viewport, offset, rows))
        now = clock()
        changed, wake = screen.tick(now)
        # Keys and clicks are attended also while the screen keeps changing (a program that never stops writing).
        event = terminal.read(0 if changed else None if wake is None else max(0.0, wake - now))
        if event is None:
            continue
        if isinstance(event, Key):
            if event.name != "esc":  # going back with Esc, the mouse is still what is being used
                painter.pointer = None
            viewport.follow = True
            if event.name == "f1" and screen.session is not None and screen.keys_help is not None:
                screen.session.help(screen.keys_help)
            else:
                screen.on_key(event)
        elif isinstance(event, Paste):
            screen.on_paste(event.text)
        elif isinstance(event, Resize):
            painter.invalidate()
        elif isinstance(event, Colors):
            style.learn(*event)
            painter.invalidate()
        elif isinstance(event, Mouse):
            painter.pointer = event.x, event.y
            if event.kind == "wheel":
                under = SAME if pressed else hit(frame.zones, viewport.line_at(event.y), event.x)
                viewport.wheel(event.wheel)
            else:
                pressed = event.kind in ("press", "drag")
                if not viewport.stick_to_end:
                    viewport.follow = False  # with the mouse the view does not move by itself
            screen.on_mouse(event, viewport.line_at(event.y), frame)
    return screen.result


def _look(screen, viewport, columns, rows):
    """(what the screen draws, the rows of it that are in view, how far it is scrolled)."""
    frame = screen.render(columns, rows)
    viewport.header, viewport.footer = frame.header, frame.footer
    viewport.stick_to_end = frame.stick_to_end
    visible, offset = viewport.visible(frame.lines, rows, frame.focus)
    if frame.decorate:
        visible = [frame.decorate(viewport.line_at(row), text) for row, text in enumerate(visible)]
    _say_what_is_out(frame, viewport, visible, rows)
    return frame, visible, offset


def _point(screen, frame, viewport, pointer, before=None):
    """Tells the screen what is under the mouse without waiting for it to move, if it is not what was there `before`.
    False if there was nothing to tell."""
    if pointer is None:
        return False
    x, y = pointer
    line = viewport.line_at(y)
    if hit(frame.zones, line, x) == before:
        return False
    viewport.follow = False
    screen.on_mouse(Mouse(x, y, "move"), line, frame)
    return True


def _say_what_is_out(frame, viewport, visible, rows):
    """«▲ 3  ▼ 12» at the end of a row of the footer, when there are lines above or below the ones in view."""
    if frame.more is None or len(frame.lines) <= rows:
        return
    line, end = frame.more
    above, below = viewport.out_of_sight()
    text = "  ".join(f"{sign} {n}" for sign, n in (("▲", above), ("▼", below)) if n)
    row = line - len(frame.lines) + rows
    if text and 0 <= row < len(visible):
        visible[row] = pad(cut(visible[row], end - width(text) - 2), end - width(text)) + style.cyan(text)


def _slide_in(screen, terminal, painter, viewport, direction):
    columns, rows = terminal.size()
    frame, visible, _ = _look(screen, viewport, columns, rows)
    if _point(screen, frame, viewport, painter.pointer):
        _, visible, _ = _look(screen, viewport, columns, rows)
    for step in SLIDE_STEPS:
        painter.paint(visible, None, shift=step * direction)
        time.sleep(SLIDE_FRAME)
    painter.invalidate()


def _window_cursor(frame, viewport, offset, rows):
    if frame.cursor is None:
        return None
    line, column = frame.cursor
    total = len(frame.lines)
    if total <= rows:
        return frame.cursor
    capacity = max(1, rows - frame.header - frame.footer)
    if line < frame.header:
        return frame.cursor
    if line >= total - frame.footer:
        return frame.header + capacity + line - (total - frame.footer), column
    row = line - offset
    return (row, column) if frame.header <= row < frame.header + capacity else None
