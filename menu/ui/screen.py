"""The base of every full screen and the single loop that runs them.

A screen never touches the terminal: it returns its lines in `render` and receives keys and mouse events
already translated. The loop draws, scrolls with the wheel and tells the screen which line is under the
mouse, the same way for every screen."""
import time
from dataclasses import dataclass, field

from menu.term.events import Key, Mouse, Paste, Resize
from menu.ui.marquee import Marquee
from menu.ui.viewport import Viewport


@dataclass
class Frame:
    """What a screen draws. zones = {key: (line, first column, column after the last)} of what can be
    clicked; `cursor` = (line, column) of the visible cursor or None; `focus` = line to keep in view with the
    keyboard; `header`/`footer` = lines that never scroll; `stick_to_end` keeps the last line in view."""
    lines: list
    zones: dict = field(default_factory=dict)
    cursor: tuple = None
    focus: int = None
    header: int = 0
    footer: int = 0
    stick_to_end: bool = False


def hit(zones, line, column):
    """The key of the zone at (line, column), or None."""
    if line is None:
        return None
    return next((key for key, (row, start, end) in zones.items() if row == line and start <= column < end), None)


class Screen:
    marquee_delay = 0.0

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


def run(screen, terminal, painter, clock=time.monotonic):
    """Shows `screen` until it finishes and returns its result."""
    viewport = Viewport()
    screen.clock = clock
    painter.invalidate()
    while not screen.done:
        columns, rows = terminal.size()
        frame = screen.render(columns, rows)
        viewport.header, viewport.footer = frame.header, frame.footer
        viewport.stick_to_end = frame.stick_to_end
        visible, offset = viewport.visible(frame.lines, rows, frame.focus)
        painter.paint(visible, _window_cursor(frame, viewport, offset, rows))
        now = clock()
        changed, wake = screen.tick(now)
        if changed:
            continue
        event = terminal.read(None if wake is None else max(0.0, wake - now))
        if event is None:
            continue
        if isinstance(event, Key):
            viewport.follow = True
            screen.on_key(event)
        elif isinstance(event, Paste):
            screen.on_paste(event.text)
        elif isinstance(event, Resize):
            painter.invalidate()
        elif isinstance(event, Mouse):
            if event.kind == "wheel":
                viewport.wheel(event.wheel)
            elif not viewport.stick_to_end:
                viewport.follow = False  # with the mouse the view does not move by itself
            screen.on_mouse(event, viewport.line_at(event.y), frame)
    return screen.result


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
