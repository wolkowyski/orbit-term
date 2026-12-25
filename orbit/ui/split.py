"""A list with, beside it, what the marked row is about: the history, the unsaved changes, the files of a project. In a
narrow window the detail goes under the list."""

from orbit.i18n import t
from orbit.ui import buttons, style
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import clip, cut, pad, sanitize, strip_ansi

SIDE_FROM = 96  # columns from which the detail goes beside the list
LIST_ROWS = 7  # rows of the list, as few as possible, when the detail goes under it


class SplitScreen(Screen):
    """The screens based on it say what to draw:

    crumbs, right     what the top line says
    head_lines(room)  more fixed lines under it
    rows(room)        [(text, key)] of the list; a row with key None is only drawn
    detail(key, room) the lines about a row (they are kept, so moving back does not read them again)
    options()         [(name of the action, text of its button)]
    act(action)       runs one; `keys` = {key press: action} are the same actions from the keyboard."""

    crumbs, right, help_bar = (), "", ""
    keys = {}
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
        side = usable >= SIDE_FROM
        room = int(usable * self.list_part) if side else usable
        header = [*style.head(*self.crumbs, right=self.right)(usable)[:2], *self.head_lines(usable)]
        body = self.rows(room - 2)
        self._choosable = [key for _, key in body if key is not None]
        self.selected = max(0, min(self.selected, len(self._choosable) - 1))
        footer, zones = self._footer(usable)
        height = max(3, rows - len(header) - len(footer))
        under = 0 if side else max(0, min(height - LIST_ROWS, height // 2))
        listed = height - under
        self._page = max(1, listed - 1)
        lines = header + self._list(body, listed, room, zones, len(header))
        about = self._detail_rows(usable - room - 3 if side else usable, height if side else under - 1)
        if side:
            self._list_edge = room
            edge = style.gray("│")
            lines[len(header) :] = [
                f"{pad(line, room)} {edge} {about[i] if i < len(about) else ''}"
                for i, line in enumerate(lines[len(header) :])
            ]
        elif under:
            lines += [style.rule(usable), *(about + [""] * under)[: under - 1]]
        zones = {key: (row + len(lines) if key[0] == "button" else row, a, b) for key, (row, a, b) in zones.items()}
        return Frame(lines + footer, zones)

    def _list(self, body, height, room, zones, first):
        """The part of the list in view, always with the marked row in it."""
        places = [i for i, (_, key) in enumerate(body) if key is not None]
        marked = places[self.selected] if places else 0
        self.top = max(0, min(max(marked - height + 1, min(self.top, marked)), len(body) - height))
        position = {place: n for n, place in enumerate(places)}
        lines = []
        for i in range(self.top, self.top + height):
            text, key = body[i] if i < len(body) else ("", None)
            text = clip(sanitize(text), room - 2)
            if key is not None:
                zones[("row", position[i])] = (first + len(lines), 0, room)
            if key is not None and i == marked:
                text = (
                    style.HIGHLIGHT + pad("▌" + strip_ansi(text), room - 1) + style.RESET
                    if style.enabled()
                    else ">" + strip_ansi(text)
                )
            else:
                text = " " + text
            lines.append(text)
        return lines

    def _detail_rows(self, room, height):
        key = self.current()
        if key is None or height < 1:
            return []
        if (key, room) not in self._details:
            self._details[key, room] = [sanitize(line) for line in self.detail(key, room)]
        lines = self._details[key, room]
        self.detail_top = max(0, min(self.detail_top, len(lines) - height))
        shown = [cut(line, room) for line in lines[self.detail_top : self.detail_top + height]]
        left = len(lines) - self.detail_top - height
        if left > 0 and shown:
            shown[-1] = style.gray(t("menu.more_below", n=left + 1))
        return shown

    def _footer(self, usable):
        """(lines, zones of its buttons, counted from the first of its lines)."""
        options, zones = self.options(), {}
        lines = ["" if not self.message else self.message]
        if options:
            names = [name for _, name in options]
            lit = next((i for i, (action, _) in enumerate(options) if self.hover == ("button", action)), -1)
            boxes, places = buttons.draw(names, lit, usable)
            for (action, _), (row, start, end) in zip(options, places, strict=True):
                zones[("button", action)] = (len(lines) + row, start, end)
            lines += boxes
        lines.append(clip(style.keys(self.help_bar), usable))
        return lines, zones


def paint_diff(line):
    """A line of a diff in its color, without the codes of Git."""
    if line.startswith(("+++", "---", "diff ", "index ", "new file", "deleted file", "similarity", "rename ")):
        return style.gray(line)
    if line.startswith("@@"):
        return style.cyan(line)
    if line.startswith("+"):
        return style.green(line)
    return style.red(line) if line.startswith("-") else line
