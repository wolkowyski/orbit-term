"""What the mouse does the same in every screen, so none of them has to know about it: it moves the bars, goes back to
any of the places named at the top, opens the links, asks for the help, and makes a text that does not fit slide."""

import re

from orbit.ui import style
from orbit.ui.scrollbar import Bar, Grip
from orbit.ui.text import columns_to_index, strip_ansi, underline_range, width

LINK = re.compile(r"https?://[^\s<>«»\"'`│┃…]+[^\s<>«»\"'`│┃….,;:!?)\]}]")
HELP = "@help"  # the zone of «F1 help»
WRITTEN = ("input", "field", "edit")  # the zones where one types
WAITED = 0.5  # seconds from which waiting is said by the pointer too: before that it would only blink


def link_in(text, column):
    """(address, its first column, the one after the last) of the link that is under a column of a row, or None."""
    plain = strip_ansi(text)
    at = columns_to_index(plain, column)
    for found in LINK.finditer(plain):
        if found.start() <= at < found.end():
            start = width(plain[: found.start()])
            return found.group(), start, start + width(found.group())
    return None


def inside(area, line, column):
    """Whether a place is in an area: (first line, last line, first column, column after the last), or None."""
    return bool(area) and line is not None and area[0] <= line <= area[1] and area[2] <= column < area[3]


class Pointer:
    """One for each time a screen is shown."""

    def __init__(self, screen, viewport):
        self.screen, self.viewport = screen, viewport
        self.bars, self.held = [], None  # held: the Grip of the bar that is being dragged
        self.over = None  # («link», «way» or «help», what it is) under the mouse
        self.rows = []  # what is on the screen, to know what is written under the mouse
        self.pressed = None
        self.since = None  # when the screen was seen for the first time

    # --- what goes over what the screen draws ---

    def draw(self, frame, rows, place, columns):
        """place: (column, row) of the mouse, or None.  columns: the ones of the window."""
        self.since = self.screen.now() if self.since is None else self.since
        self.bars = [bar for bar in self._bars(frame, len(rows), columns) if bar.needed]
        on = self._bar_at(*place) if place else None
        for number, bar in enumerate(self.bars):
            bar.draw(rows, held=number == (self.held.number if self.held else on))
        self.rows = rows
        if place is None or self.held:
            self.over = None
            return
        x, y = place
        self.over, lit = self._what_is_at(frame, x, y)
        if lit and style.enabled():
            rows[y] = underline_range(rows[y], *lit, keep=style.SELECTION)

    def shape(self, frame, x, y):
        """The one that the pointer has there, as the pages of the web call them."""
        line = self.viewport.line_at(y)
        zone = frame.zone_at(line, x)
        if self.held:
            return "ew-resize" if self.held.lying else "ns-resize"
        if self._bar_at(x, y) is not None:
            return "pointer"
        if zone in WRITTEN:
            return "text"
        if zone in frame.off:
            return "not-allowed"
        if self.over or (zone is not None and zone not in frame.still) or self.screen.anywhere:
            return "pointer"
        if zone is None and inside(frame.reading, line, x):
            return "text"
        waited = self.screen.waiting and self.screen.now() - self.since > WAITED
        return "progress" if waited else "default"

    def _bar_at(self, x, y):
        """The number of the bar that would be taken there, or None."""
        return next((n for n, bar in enumerate(self.bars) if bar.grip(x, y) is not None), None)

    def _bars(self, frame, height, columns):
        """The ones of the lists of the screen or, if it is longer than the window, the one of the screen itself and the
        lying ones, that are always in view."""
        view = self.viewport
        if len(frame.lines) <= height:
            return frame.bars
        size, hidden = view.body()
        edge = max(0, columns - 2) if frame.edge is None else frame.edge
        lying = [bar for bar in frame.bars if bar.lying]
        return [*lying, Bar(edge, view.header, size, size + hidden, size, view.offset, view.go_to)]

    def _what_is_at(self, frame, x, y):
        """(what is there, the columns to underline)."""
        line = self.viewport.line_at(y)
        for names, start, end in frame.way if line is not None and line == frame.way_line else ():
            if start <= x < end:
                return ("way", names), (start, end)
        if frame.zone_at(line, x) == HELP:
            return ("help", None), frame.zones[HELP][1:]
        if (
            self.screen.links
            and frame.zone_at(line, x) is None
            and y < len(self.rows)
            and (link := link_in(self.rows[y], x))
        ):
            address = self.screen.whole_link(link[0], line)
            return ("link", address), link[1:]
        return None, None

    # --- what it does ---

    def takes(self, mouse, frame):
        """True if the event was for something of here, and the screen does not have to know about it."""
        if self.held:
            if mouse.kind in ("drag", "press") and self.held.number < len(self.bars):
                self.held.drag(self.bars[self.held.number], mouse.x, mouse.y, self.screen.now())
            else:
                self.held = None
            return True
        line = self.viewport.line_at(mouse.y)
        self.over, _ = self._what_is_at(frame, mouse.x, mouse.y)  # a click can come without a move before it
        if mouse.kind == "press":
            self.pressed = self.over, mouse.x, mouse.y
            number = self._bar_at(mouse.x, mouse.y)
            if number is not None:
                self.held = Grip(number, self.bars[number], mouse.x, mouse.y, self.screen.now())
                self.screen.marquee.stop()
                return True
            if self.over and self.over[0] == "help":
                self.screen.session.help(self.screen.keys_help)
                return True
        if mouse.kind == "wheel":
            self.screen.marquee.stop()
        elif mouse.kind != "drag":
            self.screen.marquee.point(self.screen.cut_at(frame, line, mouse.x), self.screen.now())
        what, value = self.over or (None, None)
        if what == "way" and mouse.kind == "press":
            self.screen.session.go_to(value)
            self.screen.leave()
        elif what == "link" and mouse.kind == "release" and self.pressed == (self.over, mouse.x, mouse.y):
            self.screen.on_mouse(mouse, line, frame)  # it may have started to select the text
            self.screen.session.open_link(value)
        else:
            return False
        return True
