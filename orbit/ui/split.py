"""A list with, beside it, what the marked row is about: the history, the unsaved changes, the files of a project. Each
one is a card, with a bar when there is more than what is in view. In a narrow window the detail goes under the
list."""

from orbit.i18n import t
from orbit.ui import buttons, cards, style
from orbit.ui.screen import Frame, Screen
from orbit.ui.scrollbar import Bar
from orbit.ui.text import cut, sanitize, width, window

SIDE_FROM = 92  # width from which the detail goes beside the list
BACK = "back"
LIST_ROWS = 8  # rows of the card of the list, as few as possible, when the detail goes under it
SIDE_STEP = 8  # columns that the detail moves with each key


class SplitScreen(Screen):
    """The screens based on it say what to draw:

    crumbs, right     what the top line says
    list_title        the name of the card with the list
    title_of(key)     the name of the card with what the marked row is about
    head_lines(room)  more fixed lines under it
    under(wide)       (rows, zones, cursor) of what goes over the buttons, like a box to search
    rows()            [(text, key)] of the list; a row with key None is only drawn
    detail(key, room) the lines about a row (they are kept, so moving back does not read them again)
    options()         [(name of the action, text of its button)], besides the one to go back
    act(action)       runs one; `keys` = {key press: action} are the same actions from the keyboard."""

    crumbs, right, list_title = (), "", ""
    keys = {}
    list_part = 0.5  # how much of the width the list takes

    def __init__(self, selected=0):
        super().__init__()
        self.selected = selected  # position among the rows that can be chosen
        self.top = 0
        self.detail_top = self.detail_left = 0
        self.hover = None
        self.message = ""
        self._details = {}
        self._choosable = []  # keys of the rows, as they were last drawn
        self._places, self._list_size = [], (0, 0)  # the rows that can be chosen; how many there are and are in view
        self._detail_from = True, 0  # (it is beside the list and not under it, its first column or row)
        self._page = 10

    # --- for the screens based on it ---

    def head_lines(self, room):
        return []

    def under(self, wide):
        return [], {}, None

    def rows(self):
        raise NotImplementedError

    def short(self, key, room):
        """What is seen of a row that does not fit, until the mouse is on it. None: its beginning."""

    def detail(self, key, room):
        return []

    def title_of(self, key):
        return ""

    def options(self):
        return []

    def act(self, action):
        self.finish((action, self.current()))

    # --- what is marked ---

    def current(self):
        return self._choosable[self.selected] if self.selected < len(self._choosable) else None

    def select(self, position):
        position = max(0, min(len(self._choosable) - 1, position))
        if position != self.selected:
            self.selected, self.detail_top, self.detail_left = position, 0, 0

    # --- keys and mouse ---

    def on_key(self, key):
        self.message = ""
        spec = key.spec()
        steps = {"up": -1, "down": 1, "pageup": -self._page, "pagedown": self._page, "home": -(10**6), "end": 10**6}
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        if spec in steps:
            self.select(self.selected + steps[spec])
        elif spec in ("shift+up", "shift+down"):
            self.detail_top += -3 if spec == "shift+up" else 3
        elif spec in ("shift+left", "shift+right"):
            self.detail_left += SIDE_STEP if spec == "shift+right" else -SIDE_STEP
        elif spec in self.keys or spec.lower() in self.keys:
            self.act(self.keys.get(spec, self.keys.get(spec.lower())))
        elif spec == "esc":
            self.finish(None)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            if self._over_the_detail(mouse):
                self.detail_top -= 3 * mouse.wheel
            else:
                before = self.top
                self.scroll_to(self.top - mouse.wheel)
                if self.top == before:  # everything is in view, or it is at one end
                    self.select(self.selected - mouse.wheel)
            return
        zone = frame.zone_at(line, mouse.x)
        self.hover = zone if isinstance(zone, tuple) else None
        if mouse.kind != "press" or self.hover is None:
            return
        kind, value = self.hover
        if value == BACK:
            self.finish(None)
        elif kind == "row":
            self.select(value)
            if mouse.double:
                self.act(self.keys.get("enter"))
        else:
            self.act(value)

    def _over_the_detail(self, mouse):
        beside, first = self._detail_from
        return mouse.x >= first if beside else mouse.y >= first

    def scroll_to(self, top):
        """Moves the list. The mark stays in it: what goes out of view leaves it to the closest row."""
        total, shown = self._list_size
        self.top = max(0, min(top, total - shown))
        in_view = [n for n, place in enumerate(self._places) if self.top <= place < self.top + shown]
        if in_view:
            self.select(max(in_view[0], min(in_view[-1], self.selected)))

    def scroll_detail_to(self, top):
        self.detail_top = top

    def slide_detail_to(self, left):
        self.detail_left = left

    # --- drawing ---

    def render(self, columns, rows):
        usable = max(24, columns - 1)
        left = 1 if usable > 40 else 0
        wide = usable - 2 * left
        beside = wide >= SIDE_FROM
        room = int(wide * self.list_part) if beside else wide
        head = style.head(*self.crumbs, right=self.right)
        head.way = self.session.way_of(head) if self.session else head.crumbs
        header = [head.line(wide), *([""] if rows > 24 else [])]
        header += self.head_lines(wide)
        body = self.rows()
        self._choosable = [key for _, key in body if key is not None]
        self.selected = max(0, min(self.selected, len(self._choosable) - 1))
        footer, zones, cursor = self._footer(wide, airy=rows > 24)
        height = max(5, rows - len(header) - len(footer))
        under = 0 if beside else max(0, min(height - LIST_ROWS, height // 2))
        under = under if under > 3 else 0
        zones = {key: (row + len(header) + height, a, b) for key, (row, a, b) in zones.items()}
        cuts, bars = {}, []
        lines = self._list(body, height - under, room, len(header), (zones, cuts, bars))
        self._page = max(1, height - under - 3)
        if beside:
            corner, size = (len(header), room + cards.GAP), wide - room - cards.GAP
            lines = cards.beside((lines, room), (self._detail_card(size, height, corner, bars), size))
        elif under:
            corner = len(header) + height - under, 0
            lines += self._detail_card(wide, under, corner, bars)
        self._detail_from = beside, left + room + cards.GAP if beside else len(header) + height - under
        for bar in bars:
            if bar.lying:
                bar.first += left
            else:
                bar.at += left
        return Frame(
            [" " * left + line for line in [*header, *lines, *footer]],
            {key: (row, a + left, b + left) for key, (row, a, b) in zones.items()},
            cursor=(cursor[0] + len(header) + height, cursor[1] + left) if cursor else None,
            cuts={key: (row, a + left, b + left) for key, (row, a, b) in cuts.items()},
            bars=bars,
        ).with_way(head, 0, left, wide)

    def _list(self, body, height, room, first, found):
        """The part of the list in view, always with the marked row in it. What it has goes to `found`: (zones, cuts,
        bars)."""
        zones, cuts, bars = found
        inner = height - 2
        places = [i for i, (_, key) in enumerate(body) if key is not None]
        marked = places[self.selected] if places else 0
        self.top = max(0, min(max(marked - inner + 1, min(self.top, marked)), len(body) - inner))
        self._places, self._list_size = places, (len(body), inner)
        position = {place: n for n, place in enumerate(places)}
        bars.append(Bar(room - 1, first + 1, inner, len(body), inner, self.top, self.scroll_to))
        lines = [cards.top(room, self.list_title, active=True)]
        for i in range(self.top, self.top + inner):
            text, key = body[i] if i < len(body) else ("", None)
            text, space = sanitize(text), room - cards.EDGES - 1
            short = self.short(key, space) if key is not None and width(text) > space else None
            text, was_cut = self.fitted(("row", key), text, space, short)
            if key is not None:
                zones["row", position[i]] = (first + len(lines), 0, room)
                if was_cut:
                    cuts["row", key] = zones["row", position[i]]
            draw = cards.marked if key is not None and i == marked else cards.inside
            lines.append(draw(" " + text, room, True))
        return [*lines, cards.bottom(room, active=True)]

    def _detail_card(self, columns, height, corner, bars):
        key, room = self.current(), columns - cards.EDGES
        if key is None:
            return cards.card([], columns, height=height)
        if (key, room) not in self._details:
            lines = [sanitize(line) for line in self.detail(key, room)]
            self._details[key, room] = lines, max(map(width, lines), default=0)
        (lines, longest), inner = self._details[key, room], height - 2
        self.detail_top = max(0, min(self.detail_top, len(lines) - inner))
        self.detail_left = max(0, min(self.detail_left, longest - room))
        shown = lines[self.detail_top : self.detail_top + inner]
        if self.detail_left:
            shown = [window(line, self.detail_left, room + 1) for line in shown]
        row, column = corner
        bars.append(
            Bar(column + columns - 1, row + 1, inner, len(lines), inner, self.detail_top, self.scroll_detail_to)
        )
        bars.append(
            Bar(
                row + height - 1,
                column + 2,
                room,
                longest,
                room,
                self.detail_left,
                self.slide_detail_to,
                lying=True,
            )
        )
        return cards.card([cut(line, room) for line in shown], columns, self.title_of(key), height=height)

    def _footer(self, wide, airy):
        """(lines, zones, cursor), counted from the first of its lines: what the screen has to say, its buttons and
        its box to search."""
        options = [*self.options(), (BACK, t("common.back"))]
        names = [name for _, name in options]
        lit = next((i for i, (action, _) in enumerate(options) if self.hover == ("button", action)), -1)
        under, under_zones, cursor = self.under(wide)
        if under:  # the help is in the edge of its box
            (boxes, places), zones = buttons.draw(names, lit, wide), {}
        else:
            boxes, places, zones = buttons.footer(names, lit, wide)
        zones |= {("button", action): place for (action, _), place in zip(options, places, strict=True)}
        said = [cut(self.message, wide)] if self.message or airy else []
        first = len(said) + len(boxes) + (airy and bool(under))
        zones = {key: (len(said) + row, start, end) for key, (row, start, end) in zones.items()}
        zones |= {key: (first + row, start, end) for key, (row, start, end) in under_zones.items()}
        lines = [*said, *boxes, *[""] * (first - len(said) - len(boxes)), *under]
        return lines, zones, (first + cursor[0], cursor[1]) if cursor else None


def paint_diff(line):
    """A line of a diff in its color, without the codes of Git."""
    if line.startswith(("+++", "---", "diff ", "index ", "new file", "deleted file", "similarity", "rename ")):
        return style.gray(line)
    if line.startswith("@@"):
        return style.cyan(line)
    if line.startswith("+"):
        return style.green(line)
    return style.red(line) if line.startswith("-") else line
