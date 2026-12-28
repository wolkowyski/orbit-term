"""The base of every full screen and the single loop that runs them.

A screen never touches the terminal: it returns its lines in `render` and receives keys and mouse events
already translated. The loop draws, scrolls with the wheel and tells the screen which line is under the
mouse, the same way for every screen. What the mouse does the same in all of them is in pointer.py."""

import time

from orbit.term.events import Colors, Key, Mouse, Paste, Resize
from orbit.ui import style
from orbit.ui.marquee import Marquee, fit
from orbit.ui.pointer import Pointer
from orbit.ui.viewport import Viewport


class Frame:
    """What a screen draws. zones = {key: (line, first column, column after the last)} of what can be
    clicked; `cursor` = (line, column) of the visible cursor or None; `focus` = line to keep in view with the
    keyboard; `header`/`footer` = lines that never scroll; `stick_to_end` keeps the last line in view.
    `decorate` = function (line number, text) -> text, called only for the lines in view: what is costly or changes
    all the time (cutting, a selection, a sliding text) goes there, so a text of any length is as fast.
    cuts: {what: place} of the texts that do not fit, like the zones.  edge: the column of the edge of the card, where
    the bar goes if there are more lines than rows.  bars: the ones of the lists that scroll by themselves.  off: the
    zones that do nothing now.  reading: (first, last) line of a text that can be selected with the mouse."""

    def __init__(
        self,
        lines,
        zones=None,
        cursor=None,
        focus=None,
        header=0,
        footer=0,
        stick_to_end=False,
        decorate=None,
        cuts=None,
        edge=None,
        bars=(),
        off=(),
        reading=None,
    ):
        self.lines, self.zones, self.cursor, self.focus = lines, zones or {}, cursor, focus
        self.header, self.footer, self.stick_to_end, self.decorate = header, footer, stick_to_end, decorate
        self.cuts, self.edge, self.bars = cuts or {}, edge, list(bars)
        self.off, self.reading = off, reading
        self.way, self.way_line = [], None

    def with_way(self, head, line, left, columns):
        """Says where the names at the top are, so each one can be clicked."""
        self.way_line = line
        self.way = [(names, left + start, left + end) for names, start, end in head.places(columns)]
        return self

    def zone_at(self, line, column):
        return hit(self.zones, line, column)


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
    None: F1 is one more key.
    links: the addresses that it shows can be opened.  anywhere: a click on any place does the same.  waiting: it is
    there until something ends."""

    marquee_delay = 0.0
    keys_help = ""
    links, anywhere, waiting = True, False, False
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

    def leave(self):
        """Closes the screen as if one had gone back, because another place was chosen at the top."""
        self.finish()

    def fitted(self, key, text, columns, shown=None):
        """(`text` in its columns, whether it was cut). If it was, it slides while the mouse is on it: the screen says
        where it is in the `cuts` of its frame."""
        return fit(text, columns, self.marquee.step_for(key), shown)

    def head(self):
        """The top line of a menu (style.Head): what makes it a place that one can go back to."""

    def cut_at(self, frame, line, column):
        """What is there that does not fit, to make it slide."""
        return hit(frame.cuts, line, column)

    def whole_link(self, address, line):
        """The whole address of a link that is written in more than one row."""
        return address

    def render(self, columns, rows):
        raise NotImplementedError

    def on_key(self, key):
        if key.is_ctrl("c"):
            raise KeyboardInterrupt

    def on_mouse(self, mouse, line, frame):
        pass

    def on_tilt(self, step):
        """The wheel went sideways: 1 to the right, -1 to the left."""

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
    screen.clock = clock
    shown = _Shown(screen, terminal, painter)
    painter.invalidate()
    if slide:
        _slide_in(screen, terminal, painter, shown.viewport, slide)
    while not screen.done:
        frame = shown.draw()
        now = clock()
        changed, wake = screen.tick(now)
        wake = min((at for at in (wake, painter.parks_at) if at is not None), default=None)
        # Keys and clicks are attended also while the screen keeps changing (a program that never stops writing).
        event = terminal.read(0 if changed else None if wake is None else max(0.0, wake - now))
        if event is not None:
            shown.attend(event, frame)
    return screen.result


class _Shown:
    """A screen while it is the one that is seen."""

    def __init__(self, screen, terminal, painter):
        self.screen, self.terminal, self.painter = screen, terminal, painter
        self.viewport = Viewport()
        self.pointer = Pointer(screen, self.viewport)
        self.pressed = False
        # What the mouse was on, if it may be on another thing now: the screen is new, or it scrolled.
        self.under = None

    def draw(self):
        columns, rows = self.terminal.size()
        painter, viewport = self.painter, self.viewport
        frame, visible, offset = _look(self.screen, viewport, columns, rows)
        if self.under is not SAME and _point(self.screen, frame, viewport, painter.pointer, self.under):
            frame, visible, offset = _look(self.screen, viewport, columns, rows)
        self.under = SAME
        self.pointer.draw(frame, visible, painter.pointer)
        # The cursor will be seen where one types, so it waits in the box to search, if there is one.
        rest = frame.zones.get("input", (None,))[:2]
        cursor, rest = (_in_the_window(frame, offset, rows, place) for place in (frame.cursor, rest))
        painter.paint(visible, cursor, rest=rest)
        if painter.pointer is not None:
            self.terminal.point(self.pointer.shape(frame, *painter.pointer))
        return frame

    def attend(self, event, frame):
        if isinstance(event, Key):
            self._key(event)
        elif isinstance(event, Paste):
            self.screen.on_paste(event.text)
        elif isinstance(event, Resize):
            self.painter.invalidate()
        elif isinstance(event, Colors):
            style.learn(*event)
            self.painter.invalidate()
        elif isinstance(event, Mouse):
            self._mouse(event, frame)

    def _key(self, key):
        screen = self.screen
        if key.name != "esc":  # going back with Esc, the mouse is still what is being used
            self.painter.pointer = None
        self.viewport.follow = True
        if key.name == "f1" and screen.session is not None and screen.keys_help is not None:
            screen.session.help(screen.keys_help)
        else:
            screen.on_key(key)

    def _mouse(self, mouse, frame):
        viewport = self.viewport
        self.painter.pointer = mouse.x, mouse.y
        if mouse.kind == "tilt":
            self.screen.on_tilt(-mouse.wheel)
            return
        if self.pointer.takes(mouse, frame):
            return
        if mouse.kind == "wheel":
            self.under = SAME if self.pressed else hit(frame.zones, viewport.line_at(mouse.y), mouse.x)
            viewport.wheel(mouse.wheel)
        else:
            self.pressed = mouse.kind in ("press", "drag")
            if not viewport.stick_to_end:
                viewport.follow = False  # with the mouse the view does not move by itself
        self.screen.on_mouse(mouse, viewport.line_at(mouse.y), frame)


def _look(screen, viewport, columns, rows):
    """(what the screen draws, the rows of it that are in view, how far it is scrolled)."""
    frame = screen.render(columns, rows)
    viewport.header, viewport.footer = frame.header, frame.footer
    viewport.stick_to_end = frame.stick_to_end
    visible, offset = viewport.visible(frame.lines, rows, frame.focus)
    if frame.decorate:
        visible = [frame.decorate(viewport.line_at(row), text) for row, text in enumerate(visible)]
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
    screen.marquee.point(screen.cut_at(frame, line, x), screen.now())
    screen.on_mouse(Mouse(x, y, "move"), line, frame)
    return True


def _slide_in(screen, terminal, painter, viewport, direction):
    columns, rows = terminal.size()
    frame, visible, _ = _look(screen, viewport, columns, rows)
    if _point(screen, frame, viewport, painter.pointer):
        _, visible, _ = _look(screen, viewport, columns, rows)
    for step in SLIDE_STEPS:
        painter.paint(visible, None, shift=step * direction)
        time.sleep(SLIDE_FRAME)
    painter.invalidate()


def _in_the_window(frame, offset, rows, place):
    """The row of the window and the column of a (line, column) of the frame, or None."""
    if not place or place[0] is None:
        return None
    line, column = place
    total = len(frame.lines)
    if total <= rows:
        return place
    capacity = max(1, rows - frame.header - frame.footer)
    if line < frame.header:
        return place
    if line >= total - frame.footer:
        return frame.header + capacity + line - (total - frame.footer), column
    row = line - offset
    return (row, column) if frame.header <= row < frame.header + capacity else None
