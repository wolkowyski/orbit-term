"""A list with, beside it, what the marked row is about: the history, the unsaved changes, the files of a project. Each
one is a card. In a narrow window the detail goes under the list."""

from orbit.i18n import t
from orbit.ui import buttons, cards, style
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import clip, cut, sanitize

SIDE_FROM = 92  # width from which the detail goes beside the list
LIST_ROWS = 8  # rows of the card of the list, as few as possible, when the detail goes under it


class SplitScreen(Screen):
    """The screens based on it say what to draw:

    crumbs, right     what the top line says
    list_title        the name of the card with the list
    title_of(key)     the name of the card with what the marked row is about
    head_lines(room)  more fixed lines under it
    rows(room)        [(text, key)] of the list; a row with key None is only drawn
    detail(key, room) the lines about a row (they are kept, so moving back does not read them again)
    options()         [(name of the action, text of its button)]
    act(action)       runs one; `keys` = {key press: action} are the same actions from the keyboard."""

    crumbs, right, help_bar, list_title = (), "", "", ""
    keys = {}
    caret = None  # the column of the cursor, in a screen with a box to type in its last fixed line
    list_part = 0.5  # how much of the width the list takes

    def __init__(self, selected=0):
        super().__init__()
        self.selected = selected  # position among the rows that can be chosen
        self.top = self.detail_top = 0
        self.hover = None
        self.message = ""
        self.session = None
        self._details = {}
        self._choosable = []  # keys of the rows, as they were last drawn
        self._list_edge = 0
        self._page = 10

    # --- for the screens based on it ---

    def head_lines(self, room):
        return []

    def rows(self, room):
        raise NotImplementedError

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
            self.selected, self.detail_top = position, 0

    # --- keys and mouse ---

    def on_key(self, key):
        self.message = ""
        spec = key.spec()
        steps = {"up": -1, "down": 1, "pageup": -self._page, "pagedown": self._page, "home": -(10**6), "end": 10**6}
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        if spec == "f1":
            self.session.help()
        elif spec in steps:
            self.select(self.selected + steps[spec])
        elif spec in ("shift+up", "shift+down"):
            self.detail_top += -3 if spec == "shift+up" else 3
        elif spec in self.keys or spec.lower() in self.keys:
            self.act(self.keys.get(spec, self.keys.get(spec.lower())))
        elif (number := buttons.pressed(key, self.options())) is not None:
            self.act(self.options()[number][0])
        elif spec == "esc":
            self.finish(None)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            if self._list_edge and mouse.x > self._list_edge:
                self.detail_top -= 3 * mouse.wheel
            else:
                self.select(self.selected - mouse.wheel)
            return
        self.hover = hit(frame.zones, line, mouse.x)
        if mouse.kind != "press" or self.hover is None:
            return
        kind, value = self.hover
        if kind == "row":
            self.select(value)
            if mouse.double:
                self.act(self.keys.get("enter"))
        else:
            self.act(value)

    # --- drawing ---

    def render(self, columns, rows):
        usable = max(24, columns - 1)
        left = 1 if usable > 40 else 0
        wide = usable - 2 * left
        beside = wide >= SIDE_FROM
        room = int(wide * self.list_part) if beside else wide
        header = [style.head(*self.crumbs, right=self.right).line(wide), *([""] if rows > 24 else [])]
        header += self.head_lines(wide)
        body = self.rows(room - cards.EDGES - 1)
        self._choosable = [key for _, key in body if key is not None]
        self.selected = max(0, min(self.selected, len(self._choosable) - 1))
        footer, zones = self._footer(wide)
        height = max(5, rows - len(header) - len(footer))
        under = 0 if beside else max(0, min(height - LIST_ROWS, height // 2))
        under = under if under > 3 else 0
        listed = self._list(body, height - under, room, zones, len(header))
        self._page = max(1, height - under - 3)
        if beside:
            detail = self._detail_card(wide - room - cards.GAP, height)
            self._list_edge = left + room
            lines = [*header, *cards.beside((listed, room), (detail, wide - room - cards.GAP))]
        else:
            self._list_edge = 0
            lines = [*header, *listed, *(self._detail_card(wide, under) if under else [])]
        zones = {
            key: (row + len(lines) if key[0] == "button" else row, a + left, b + left)
            for key, (row, a, b) in zones.items()
        }
        cursor = (len(header) - 1, left + self.caret) if self.caret is not None else None
        return Frame([" " * left + line for line in lines + footer], zones, cursor=cursor)

    def _list(self, body, height, room, zones, first):
        """The part of the list in view, always with the marked row in it."""
        inner = height - 2
        places = [i for i, (_, key) in enumerate(body) if key is not None]
        marked = places[self.selected] if places else 0
        self.top = max(0, min(max(marked - inner + 1, min(self.top, marked)), len(body) - inner))
        position = {place: n for n, place in enumerate(places)}
        bar = cards.thumb(len(body), inner, self.top)
        lines = [cards.top(room, self.list_title, active=True)]
        for i in range(self.top, self.top + inner):
            text, key = body[i] if i < len(body) else ("", None)
            text = " " + clip(sanitize(text), room - cards.EDGES - 1)
            if key is not None:
                zones[("row", position[i])] = (first + len(lines), 0, room)
            draw = cards.marked if key is not None and i == marked else cards.inside
            on_bar = bar is not None and bar[0] <= i - self.top <= bar[1]
            lines.append(draw(text, room, True, False, on_bar))
        return [*lines, cards.bottom(room, active=True)]

    def _detail_card(self, columns, height):
        key, room = self.current(), columns - cards.EDGES
        if key is None:
            return cards.card([], columns, height=height)
        if (key, room) not in self._details:
            self._details[key, room] = [sanitize(line) for line in self.detail(key, room)]
        lines, inner = self._details[key, room], height - 2
        self.detail_top = max(0, min(self.detail_top, len(lines) - inner))
        shown = lines[self.detail_top : self.detail_top + inner]
        shown += [""] * (inner - len(shown))
        bar = cards.thumb(len(lines), inner, self.detail_top)
        out = [cards.top(columns, self.title_of(key))]
        for row, line in enumerate(shown):
            on_bar = bar is not None and bar[0] <= row <= bar[1]
            out.append(cards.inside(cut(line, room), columns, thumb=on_bar))
        left = len(lines) - self.detail_top - inner
        return [*out, cards.bottom(columns, style.gray(t("menu.more_below", n=left)) if left > 0 else "")]

    def _footer(self, wide):
        """(lines, zones of its buttons, counted from the first of its lines)."""
        options, zones = self.options(), {}
        lines = [cut(self.message, wide)] if self.message or not options else []
        if options:
            names = [name for _, name in options]
            lit = next((i for i, (action, _) in enumerate(options) if self.hover == ("button", action)), -1)
            boxes, places = buttons.draw(buttons.numbered(names), lit, wide)
            for (action, _), (row, start, end) in zip(options, places, strict=True):
                zones[("button", action)] = (len(lines) + row, start, end)
            lines += boxes
        return [*lines, *style.key_rows(self.help_bar, wide)], zones


def paint_diff(line):
    """A line of a diff in its color, without the codes of Git."""
    if line.startswith(("+++", "---", "diff ", "index ", "new file", "deleted file", "similarity", "rename ")):
        return style.gray(line)
    if line.startswith("@@"):
        return style.cyan(line)
    if line.startswith("+"):
        return style.green(line)
    return style.red(line) if line.startswith("-") else line
