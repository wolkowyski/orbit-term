"""A list with, beside it, what the marked row is about: the history, the unsaved changes, the files of a project. Each
one is a card, with a bar when there is more than what is in view. In a narrow window the detail goes under the
list. What the detail says can be selected with the mouse and copied."""

from orbit.i18n import t
from orbit.ui import buttons, cards, clip, style
from orbit.ui.pointer import inside
from orbit.ui.screen import Frame, Screen
from orbit.ui.scrollbar import Bar
from orbit.ui.selection import TextSelection
from orbit.ui.text import cut, highlight_range, sanitize, width, window

SIDE_FROM = 92  # width from which the detail goes beside the list
BACK = "back"
LIST_ROWS = 8  # rows of the card of the list, as few as possible, when the detail goes under it
SIDE_STEP = 8  # columns that the detail moves with each key
TILT_STEP = 4  # and with each step of the wheel to a side


class SplitScreen(Screen):
    """The screens based on it say what to draw:

    crumbs, right     what the top line says
    list_title        the name of the card with the list
    title_of(key)     the name of the card with what the marked row is about
    head_lines(room)  more fixed lines under it
    under(wide)       (rows, zones, cursor) of what goes over the buttons, like a box to search
    rows()            [(text, key)] of the list; a row with key None is only drawn
    detail(key, room) the lines about a row (they are kept, so moving back does not read them again)
    empty(room, tall) what is seen in the list when it has no rows
    options()         [(name of the action, text of its button)], besides the one to go back
    act(action)       runs one; `keys` = {key press: action} are the same actions from the keyboard."""

    crumbs, right, list_title = (), "", ""
    keys = {}
    list_part = 0.5  # how much of the width the list takes

    def __init__(self, selected=0):
        super().__init__()
        self.selected = selected  # position among the rows that can be chosen
        self.top, self.follow = 0, True  # the first row in view, and whether the view goes after the marked one
        self.list_left = self.detail_top = self.detail_left = 0
        self.selection, self._detail_at = TextSelection(), None  # of the detail, and where its text is
        self.hover = None
        self.message = ""
        self._details, self._detail_shown = {}, []  # the ones already read, and the lines of the one in view
        self._choosable = []  # keys of the rows, as they were last drawn
        self._list_size = 0, 0  # how many rows there are, and how many are in view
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

    def empty(self, room, tall):
        return []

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
            self.selected = position
            self._from_the_beginning()

    def _from_the_beginning(self):
        """The detail is about another thing now."""
        self.detail_top = self.detail_left = 0
        self.selection.clear()

    # --- keys and mouse ---

    def moves(self, key):
        return key.spec() in ("up", "down", "pageup", "pagedown", "home", "end")

    def lets_go(self):
        return True

    def on_key(self, key):
        self.message, self.follow = "", True
        spec = key.spec()
        steps = {"up": -1, "down": 1, "pageup": -self._page, "pagedown": self._page, "home": -(10**6), "end": 10**6}
        if key.is_ctrl("c"):
            if not self.selection.active():
                raise KeyboardInterrupt
            lines = self._detail_shown
            self.message = clip.copy(self.selection.text(lines, [False] * len(lines)))
        elif spec in steps:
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
                self.detail_top -= mouse.wheel
            else:
                self.scroll_to(self.top - mouse.wheel)
            return
        if self.selection.dragging:
            if mouse.kind == "drag":
                self.selection.drag(self._place_of(mouse.x, mouse.y))
                return
            self.selection.release()
        zone = frame.zone_at(line, mouse.x)
        self.hover = zone if isinstance(zone, tuple) else None
        if mouse.kind != "press":
            return
        self.message = ""
        if inside(frame.reading, line, mouse.x):
            self.selection.press(self._place_of(mouse.x, mouse.y), self._detail_shown, mouse.double)
            return
        self.selection.clear()
        if self.hover is None:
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

    def _place_of(self, x, y):
        """(line, column) of the text of the detail that is there, or the closest one."""
        first, _, left, _ = self._detail_at
        line = max(0, min(len(self._detail_shown) - 1, self.detail_top + y - first))
        return line, max(0, self.detail_left + x - left)

    def pull(self, x, y):
        if not self.selection.dragging:
            return 0
        first, last, _, _ = self._detail_at
        return 1 if y < first else -1 if y > last else 0

    def on_tilt(self, step, mouse):
        if not self._over_the_detail(mouse):
            self.list_left += TILT_STEP * step
        else:
            self.detail_left += TILT_STEP * step

    def scroll_to(self, top):
        """Moves the list, to look at it: what is marked does not change, and can be out of view."""
        total, shown = self._list_size
        self.top, self.follow = max(0, min(top, total - shown)), False

    def scroll_detail_to(self, top):
        self.detail_top = top

    def slide_detail_to(self, left):
        self.detail_left = left

    def slide_list_to(self, left):
        self.list_left = left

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
            still={("row", self.selected)},
            reading=self._reading(left),
        ).with_way(head, 0, left, wide)

    def _reading(self, left):
        """The place of the text of the detail."""
        if self._detail_at is None:
            return None
        first, last, start, end = self._detail_at
        self._detail_at = first, last, start + left, end + left
        return self._detail_at

    def _list(self, body, height, room, first, found):
        """The part of the list in view, always with the marked row in it. What it has goes to `found`: (zones, cuts,
        bars)."""
        zones, cuts, bars = found
        inner = height - 2
        places = [i for i, (_, key) in enumerate(body) if key is not None]
        marked = places[self.selected] if places else 0
        if self.follow:
            self.top = max(marked - inner + 1, min(self.top, marked))
        self.top, self._list_size = max(0, min(self.top, len(body) - inner)), (len(body), inner)
        position = {place: n for n, place in enumerate(places)}
        bars.append(Bar(room - 1, first + 1, inner, len(body), inner, self.top, self.scroll_to))
        space = room - cards.EDGES - 1
        in_view = [sanitize(text) for text, _ in body[self.top : self.top + inner]]
        longest = max(map(width, in_view), default=0)
        self.list_left = max(0, min(self.list_left, longest - space))
        aside = Bar(first + height - 1, 2, space + 1, longest, space, self.list_left, self.slide_list_to, lying=True)
        bars.append(aside)
        lines = [cards.top(room, self.list_title, active=True)]
        nothing = self.empty(room - cards.EDGES, inner) if not places else []
        for i in range(self.top, self.top + inner):
            text, key = body[i] if i < len(body) else ("", None)
            if nothing:
                lines.append(cards.inside(nothing[i], room, True))
                continue
            text = sanitize(text)
            if self.list_left:
                text, was_cut = window(text, self.list_left, space), False
            else:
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
        self._detail_at, self._detail_shown = None, []
        if key is None:
            return cards.card([], columns, height=height)
        if (key, room) not in self._details:
            lines = [sanitize(line) for line in self.detail(key, room)]
            self._details[key, room] = lines, max(map(width, lines), default=0)
        (lines, longest), inner = self._details[key, room], height - 2
        self._detail_shown = lines
        self.detail_top = max(0, min(self.detail_top, len(lines) - inner))
        self.detail_left = max(0, min(self.detail_left, longest - room))
        shown = [
            self._with_selection(number, line)
            for number, line in enumerate(lines[self.detail_top : self.detail_top + inner], self.detail_top)
        ]
        if self.detail_left:
            shown = [window(line, self.detail_left, room + 1) for line in shown]
        row, column = corner
        if shown:
            self._detail_at = row + 1, row + len(shown), column + 2, column + 2 + room
        bars.append(
            Bar(column + columns - 1, row + 1, inner, len(lines), inner, self.detail_top, self.scroll_detail_to)
        )
        slide = self.slide_detail_to
        bars.append(Bar(row + height - 1, column + 2, room, longest, room, self.detail_left, slide, lying=True))
        return cards.card([cut(line, room) for line in shown], columns, self.title_of(key), height=height)

    def _with_selection(self, number, line):
        span = self.selection.range_in_row(number, width(line))
        return highlight_range(line, *span, style.SELECTION if style.enabled() else style.INVERSE) if span else line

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
