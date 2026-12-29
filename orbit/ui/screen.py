"""The base of every full screen and the single loop that runs them.

A screen never touches the terminal: it returns its lines in `render` and receives keys and mouse events
already translated. The loop draws, scrolls with the wheel and tells the screen which line is under the
mouse, the same way for every screen. What the mouse does the same in all of them is in pointer.py."""

import time

from orbit.term.events import Colors, Key, Mouse, Paste, Resize
from orbit.ui import style
from orbit.ui.marquee import Marquee, fit
from orbit.ui.pointer import Pointer
from orbit.ui.render import KEYS, MOUSE, TYPING
from orbit.ui.viewport import Viewport

MOVES = ("up", "down", "left", "right", "tab", "home", "end", "pageup", "pagedown")


class Frame:
    """What a screen draws. zones = {key: (line, first column, column after the last)} of what can be
    clicked; `cursor` = (line, column) of the visible cursor or None; `focus` = line to keep in view with the
    keyboard; `header`/`footer` = lines that never scroll; `stick_to_end` keeps the last line in view.
    `decorate` = function (line number, text) -> text, called only for the lines in view: what is costly or changes
    all the time (cutting, a selection, a sliding text) goes there, so a text of any length is as fast.
    cuts: {what: place} of the texts that do not fit, like the zones.  edge: the column where the bar goes if there are
    more lines than rows: the edge of the card, or the last one of the window.  bars: the ones of the lists that scroll
    by themselves.  off: the zones that do nothing now, and why the pointer says so.  still: the ones that are already
    chosen, like the tab in view, that do nothing either.  reading: (first line, last line, first column, column after
    the last) of a text that can be selected with the mouse."""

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
        still=(),
        reading=None,
    ):
        self.lines, self.zones, self.cursor, self.focus = lines, zones or {}, cursor, focus
        self.header, self.footer, self.stick_to_end, self.decorate = header, footer, stick_to_end, decorate
        self.cuts, self.edge, self.bars = cuts or {}, edge, list(bars)
        self.off, self.still, self.reading = off, still, reading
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
    there until something ends.
    mouse_mode: False while one moves with the keyboard, and then what is marked is what the arrows chose. The loop says
    it, for every screen: with the mouse, only what is under it is marked."""

    marquee_delay = 0.0
    keys_help = ""
    links, anywhere, waiting = True, False, False
    session = None
    mouse_mode = True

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

    def signature(self):
        """What makes a screen the same one when it is shown again, to know if one goes deeper or back. None: it only
        comes over the one there is, and has no place of its own."""
        return type(self).__name__

    # --- what the loop asks about the keyboard ---

    def moves(self, key):
        """Whether a key goes from one thing that can be chosen to another."""
        return False

    def wakes(self, key):
        """Whether nothing is marked yet, so a key that would move or choose only shows where one is."""
        return False

    def lets_go(self):
        """Whether Esc first stops moving with the keyboard, before going back."""
        return False

    def typing(self):
        """Whether what is typed goes to a box."""
        return False

    # --- drawing ---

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

    def on_tilt(self, step, mouse):
        """The wheel went sideways: 1 to the right, -1 to the left."""

    def on_paste(self, text):
        pass

    def pull(self, x, y):
        """1 or -1 if the text that is being selected goes on over (or under) what is in view, there where the mouse
        is."""
        return 0

    def tick(self, now):
        """For screens with animation. Returns (redraw now, when to look again or None)."""
        return self.marquee.tick(now)


SLIDE_STEPS = (8, 5, 3, 1)  # columns away from its place in each frame of the sliding transition
SLIDE_FRAME = 0.022  # seconds per frame: the whole slide takes less than a tenth of a second
PULL = 0.05  # seconds from one line to the next, when a selection goes out of what is in view
NOWHERE = object()  # what the mouse is on, before looking


def run(screen, terminal, painter, clock=time.monotonic, slide=0):
    """Shows `screen` until it finishes and returns its result. `slide`: 1 makes the screen come in from the
    right (going deeper), -1 from the left (going back), 0 just appears."""
    screen.clock = clock
    shown = _Shown(screen, terminal, painter)
    shown.enter(slide)
    while not screen.done:
        if painter.is_over is not None and painter.is_over():
            raise KeyboardInterrupt
        frame = shown.draw()
        now = clock()
        changed, wake = screen.tick(now)
        wakes = wake, painter.parks_at, shown.wake(now), painter.dock and painter.dock.wake(now)
        wakes = *wakes, now + 1 if painter.is_over is not None else None
        wake = min((at for at in wakes if at is not None), default=None)
        # Keys and clicks are attended also while the screen keeps changing (a program that never stops writing).
        event = painter.next_event(0 if changed else None if wake is None else max(0.0, wake - now))
        if event is not None:
            shown.attend(event, frame)
            if painter.shown is not screen and not screen.done:  # there was another one over it
                shown.enter(-1 if painter.slid else 0)
                if screen.session is not None:
                    screen.session.back_to(screen)
    painter.slid = bool(slide)
    return screen.result


class _Shown:
    """A screen while it is the one that is seen."""

    def __init__(self, screen, terminal, painter):
        self.screen, self.terminal, self.painter = screen, terminal, painter
        self.viewport = Viewport()
        self.pointer = Pointer(screen, self.viewport)
        self.pressed = False
        self.under = NOWHERE  # what the screen knows that the mouse is on
        self.pulls_at = None

    def enter(self, slide):
        """The first drawing, already with what is under the mouse. What is pressed meanwhile does not wait for the end
        of the slide: going fast through several screens would show one after the other when one has already stopped."""
        self.painter.shown = self.screen
        self.painter.invalidate()
        self.under, self.pressed = NOWHERE, False
        if not slide or self.painter.is_something_waiting():
            return
        _, visible, _ = self._laid_out()
        for step in SLIDE_STEPS:
            self.painter.paint(visible, None, shift=step * slide)
            if self.painter.is_something_waiting(SLIDE_FRAME):
                break
        self.painter.invalidate()

    def _place(self):
        """Where the mouse is, if it is what is being used."""
        return self.painter.pointer if self.painter.hand == MOUSE else None

    def _laid_out(self):
        """The screen with what is under the mouse now: it may be another thing without the mouse having moved, because
        the screen is new, or something scrolled or was typed."""
        painter, screen, viewport = self.painter, self.screen, self.viewport
        columns, rows = self.terminal.size()
        screen.mouse_mode = painter.hand != KEYS
        frame, visible, offset = _look(screen, viewport, columns, rows)
        place, dock = self._place(), painter.dock
        if dock is not None and dock.covers(place):
            place = None  # there is something over the screen there
            if self.under is not NOWHERE:
                self._tell(frame, None)
                self.under = NOWHERE
                frame, visible, offset = _look(screen, viewport, columns, rows)
        if place is not None and self._zone(frame, place) != self.under:
            self._tell(frame, place)
            frame, visible, offset = _look(screen, viewport, columns, rows)
        self.pointer.draw(frame, visible, place, columns)
        shape = self.pointer.shape(frame, *place) if place else "default"
        if dock is not None:
            dock.look(screen.now())
            if screen.keys_help is not None:  # not over what is seen when Orbit opens
                dock.draw(visible, columns, rows)
            shape = dock.shape() if self._place() and dock.covers(self._place()) else shape
        self.terminal.point(shape)
        return frame, visible, offset

    def _zone(self, frame, place):
        return hit(frame.zones, self.viewport.line_at(place[1]), place[0])

    def _tell(self, frame, place):
        """Says to the screen what is under the mouse, as if it had moved. place: None if it is on nothing."""
        x, y = place or (-1, -1)
        line = self.viewport.line_at(y)
        self.under = hit(frame.zones, line, x)
        if place is not None:
            self.viewport.follow = False
        self.screen.marquee.point(self.screen.cut_at(frame, line, x), self.screen.now())
        self.screen.on_mouse(Mouse(x, y, "drag" if self.pressed else "move"), line, frame)

    def draw(self):
        rows = self.terminal.size()[1]
        frame, visible, offset = self._laid_out()
        # The cursor will be seen where one types, so it waits in the box to search, if there is one.
        rest = frame.zones.get("input", (None,))[:2]
        cursor, rest = (_in_the_window(frame, offset, rows, place) for place in (frame.cursor, rest))
        self.painter.paint(visible, cursor, rest=rest)
        return frame

    def wake(self, now):
        """When to go on scrolling, while something is selected past the edge of what is in view."""
        pointer = self.painter.pointer
        pulling = self.pressed and pointer is not None and self.screen.pull(*pointer)
        self.pulls_at = (self.pulls_at or now + PULL) if pulling else None
        if pulling and now >= self.pulls_at:
            self.pulls_at = now + PULL
            self.painter.inbox.append(Mouse(*pointer, "wheel", wheel=self.screen.pull(*pointer)))
        return self.pulls_at

    def attend(self, event, frame):
        if isinstance(event, Key):
            self._key(event, frame)
        elif isinstance(event, Paste):
            self.screen.on_paste(event.text)
            if self.screen.typing():
                self._take(TYPING, frame)
        elif isinstance(event, Resize):
            self.painter.invalidate()
        elif isinstance(event, Colors):
            style.learn(*event)
            self.painter.invalidate()
        elif isinstance(event, Mouse):
            self._mouse(event, frame)

    def _key(self, key, frame):
        screen = self.screen
        if self.painter.dock is not None and self.painter.dock.key(key):
            return
        self.viewport.follow = True
        if key.name == "f1" and screen.session is not None and screen.keys_help is not None:
            screen.session.help(screen.keys_help)
        elif not self._only_marks(key, frame):
            if screen.moves(key):
                self._take(KEYS, frame)
            screen.on_key(key)
            if (key.is_char() or key.name in ("backspace", "delete")) and screen.typing():
                self._take(TYPING, frame)

    def _only_marks(self, key, frame):
        """The first key that moves only shows where one is, and Esc first goes back to the mouse."""
        if self.painter.hand == KEYS:
            if key.name != "esc" or not self.screen.lets_go():
                return False
            self.painter.hand, self.under = MOUSE, NOWHERE
            return True
        if not self.screen.wakes(key):
            return False
        self._take(KEYS, frame)
        return True

    def _take(self, hand, frame):
        """The keyboard is what is used now, so nothing is under the mouse until it moves again."""
        if self.painter.hand == MOUSE and self.painter.pointer is not None:
            self._tell(frame, None)
            self.viewport.follow = True
        self.painter.hand = hand

    def _mouse(self, mouse, frame):
        painter, viewport = self.painter, self.viewport
        if mouse.kind == "leave":
            painter.pointer = None
            if painter.dock is not None:
                painter.dock.takes(mouse)
            self._tell(frame, None)
            return
        if mouse.kind == "move" and painter.hand != MOUSE and painter.pointer == (mouse.x, mouse.y):
            return  # some consoles say it again when what is under it changes
        painter.pointer, painter.hand = (mouse.x, mouse.y), MOUSE
        self.screen.mouse_mode = True
        if painter.dock is not None and not self.pressed and painter.dock.takes(mouse):
            return
        if mouse.kind == "tilt":
            self.screen.on_tilt(-mouse.wheel, mouse)
        elif self.pointer.takes(mouse, frame):
            self.under = self._zone(frame, painter.pointer)
            return
        elif mouse.kind == "wheel":
            viewport.wheel(mouse.wheel)
            self.screen.on_mouse(mouse, viewport.line_at(mouse.y), frame)
        else:
            self.pressed = mouse.kind in ("press", "drag")
            if not viewport.stick_to_end:
                viewport.follow = False  # with the mouse the view does not move by itself
            self.under = self._zone(frame, painter.pointer)
            self.screen.on_mouse(mouse, viewport.line_at(mouse.y), frame)
            return
        if self.pressed:
            self.under = NOWHERE  # what is being selected goes on up to what is under the mouse now


def _look(screen, viewport, columns, rows):
    """(what the screen draws, the rows of it that are in view, how far it is scrolled)."""
    frame = screen.render(columns, rows)
    viewport.header, viewport.footer = frame.header, frame.footer
    viewport.stick_to_end = frame.stick_to_end
    visible, offset = viewport.visible(frame.lines, rows, frame.focus)
    if frame.decorate:
        visible = [frame.decorate(viewport.line_at(row), text) for row, text in enumerate(visible)]
    return frame, visible, offset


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
