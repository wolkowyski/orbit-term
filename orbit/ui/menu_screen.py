"""Menus: a column of options with sections, chosen with the mouse, the arrows, a number or by searching.

Every menu gets the same features for free: mouse hover and click, wheel scrolling, typing a number, the search
(type a word and the list is filtered), sliding texts that do not fit, the help bar and F1."""

import re

from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_look import PROMPT, MenuLook, block_of  # noqa: F401  (other screens take them from here)
from orbit.ui.screen import Screen, hit
from orbit.ui.text import fold, split_rows_by_words, strip_ansi
from orbit.ui.textfield import TextField


def header_lines(header, columns):
    """A header is a list of lines; one can be a function that gives its lines for a width."""
    lines = []
    for part in header:
        lines += part(columns) if callable(part) else split_rows_by_words(part, columns)
    return lines


class Entry:
    """One line of a menu.

    key: what the menu returns when it is chosen (None: it cannot be chosen).
    label: the text; `full` is the complete text when `label` is a shortened one (it slides on hover).
    extra: information shown beside it (may carry colors).  about: what it is for, in a few words.
    number: what is shown before the label ("1", "0"...); None shows a dot.
    title: True for a section title.
    danger: drawn in red.  gray: the whole line in gray (it may still be chosen).
    keywords: more words that the search should find.  keep: always shown, even when searching."""

    __slots__ = ("key", "label", "extra", "number", "title", "danger", "gray", "full", "keywords", "keep", "about")

    def __init__(
        self,
        key=None,
        label="",
        extra="",
        number=None,
        title=False,
        danger=False,
        gray=False,
        full=None,
        keywords="",
        keep=False,
        about="",
    ):
        self.key, self.label, self.extra, self.number, self.title = key, label, extra, number, title
        self.danger, self.gray, self.full, self.keywords, self.keep = danger, gray, full or label, keywords, keep
        self.about = about

    @property
    def selectable(self):
        return self.key is not None and not self.title

    def is_back(self):
        """Going back: it goes under the options, apart from them."""
        return self.keep and self.key == "0"

    def words(self):
        return set(re.findall(r"\w+", fold(f"{self.full} {strip_ansi(self.extra)} {self.keywords}")))


def item(key, label, extra="", **options):
    """A numbered entry: the key is also the number shown."""
    return Entry(key=key, label=label, extra=extra, number=key, **options)


def back(label=None):
    return item("0", label or t("common.back"), keep=True)


def numbered(labels):
    """Entries 1, 2, 3... from texts or (text, extra) pairs."""
    pairs = ((label, "") if isinstance(label, str) else label for label in labels)
    return [item(str(number), label, extra) for number, (label, extra) in enumerate(pairs, 1)]


def section(text):
    return Entry(label=text, title=True)


class MenuScreen(Screen):
    """A menu. Returns the key of the chosen entry (or the value of a shortcut).

    folds: what is said beside each option is only a help, so it can be left out to have them all in view."""

    def __init__(
        self, entries, header=(), shortcuts=None, esc=None, search=True, help_bar=None, focus=None, folds=False
    ):
        super().__init__()
        self.entries = list(entries)
        self.header = list(header)
        self.shortcuts = dict(shortcuts or {})
        self.esc = esc if esc is not None else ("0" if any(e.key == "0" for e in self.entries) else None)
        self.search, self.folds = search, folds
        self.help_bar = help_bar
        self.field = TextField(max_length=40)
        self.message = ""
        self.mouse_mode = False
        self.hover = None
        self.session = None
        self.editing = None  # (key, TextField) while a value is typed in its own row
        self.zones_drawn = {}  # where each option was drawn, to go from one column to the next
        keys = [e.key for e in self.entries if e.selectable]
        self._focus_key = focus if focus in keys else keys[0] if keys else None
        self._cuts = {}

    # --- what is shown ---

    def query(self):
        text = self.field.text.strip()
        return "" if not text or text.isdigit() or self._is_key(text) else text

    def _is_key(self, text):
        return any(e.selectable and e.key == text for e in self.entries)

    def visible_entries(self):
        query = self.query()
        if not query or not self.search:
            return self.entries
        words = re.findall(r"\w+", fold(query)) or [fold(query)]
        matches = [
            e
            for e in self.entries
            if e.title or e.keep or (e.selectable and all(any(word.startswith(w) for word in e.words()) for w in words))
        ]
        # a section title only stays if something under it stayed
        result = []
        for i, entry in enumerate(matches):
            if entry.title:
                following = next((m for m in matches[i + 1 :] if m.title or not m.keep), None)
                if following is None or following.title:
                    continue
            result.append(entry)
        return result

    def selectable_keys(self):
        return [e.key for e in self.visible_entries() if e.selectable]

    def focused(self):
        keys = self.selectable_keys()
        if not keys:
            return None
        if self._focus_key not in keys:
            self._focus_key = keys[0]
        return self._focus_key

    def match_count(self):
        return sum(1 for e in self.visible_entries() if e.selectable and not e.keep)

    # --- keyboard ---

    def _move(self, step):
        """One option up or down goes around the ends; a page stops at them."""
        keys = self.selectable_keys()
        if keys:
            target = keys.index(self.focused()) + step
            self._focus_key = keys[target % len(keys) if abs(step) == 1 else max(0, min(len(keys) - 1, target))]

    def _sideways(self, step):
        """To the closest option of the next column, if there is one."""
        zones = {k: self.zones_drawn[k] for k in self.selectable_keys() if k in self.zones_drawn}
        if (here := zones.get(self.focused())) is None:
            return
        row, start, _ = here
        there = {k: z for k, z in zones.items() if (z[1] - start) * step > 0 and k != "0"}
        if there:
            self._focus_key = min(there, key=lambda k: (abs(there[k][1] - start), abs(there[k][0] - row)))

    def choose(self, key):
        self.finish(key)

    def on_key(self, key):
        self.mouse_mode = False
        if self.editing:
            self._edit_key(key)
            return
        spec = key.spec()
        if spec in self.shortcuts:
            self.finish(self.shortcuts[spec])
            return
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        if spec == "f1" or (spec == "?" and not self.field.text):
            if self.session is not None:
                self.session.help()
            return
        self.message = ""
        steps = {"up": -1, "down": 1, "pageup": -8, "pagedown": 8}
        if key.name in steps:
            self._move(steps[key.name])
            if self.field.text.isdigit():
                self.field.set("")
            return
        if key.name in ("left", "right") and not self.field.text:
            self._sideways(1 if key.name == "right" else -1)
            return
        if key.name == "enter":
            self._enter()
            return
        if key.name == "esc":
            if self.field.text:
                self.field.set("")
            elif self.esc is not None:
                self.choose(self.esc)
            return
        before = self.query()
        self.field.key(key)
        if not self.search and not self.field.text.isdigit() and not self._is_key(self.field.text):
            self.field.set("".join(c for c in self.field.text if c.isdigit()))
        if self.query() != before and self.query():
            self._focus_key = next(
                (e.key for e in self.visible_entries() if e.selectable and not e.keep), self._focus_key
            )

    def _enter(self):
        text = self.field.text.strip()
        if not text:
            focused = self.focused()
            if focused is not None:
                self.choose(focused)
        elif self._is_key(text):
            self.field.set("")
            self.choose(text)
        elif text.isdigit():
            self.field.set("")
            self.message = t("common.invalid_option")
        elif self.match_count():
            self.choose(self.focused())
        else:
            self.message = t("menu.no_matches", query=text)

    # --- editing a value in its own row (settings) ---

    def start_edit(self, key, value):
        self.editing = (key, TextField(value))

    def submit_edit(self, key, text):
        """Saves what was typed. Returns (close the box, message). Screens that edit override it."""
        return True, ""

    def _edit_key(self, key):
        entry_key, box = self.editing
        action = box.key(key)
        if action == "esc":
            self.editing, self.message = None, ""
        elif action == "enter":
            close, message = self.submit_edit(entry_key, box.text)
            self.message = message or ""
            if close:
                self.editing = None

    # --- mouse ---

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            self.marquee.stop()
            return
        self.mouse_mode = True
        target = hit(frame.zones, line, mouse.x)
        if self.editing:
            zone = frame.zones.get("edit")
            box, column = self.editing[1], mouse.x - zone[1] if zone else 0
            if box.dragging and mouse.kind in ("drag", "release", "move"):
                box.mouse(mouse.kind, column)
                return
            if mouse.kind == "press":
                if target == "edit":
                    box.mouse("press", column, mouse.double)
                else:
                    self.editing = None
                return
        field_zone = frame.zones.get("input")
        if self.field.dragging and mouse.kind in ("drag", "release", "move"):
            self.field.mouse(mouse.kind, mouse.x - field_zone[1] if field_zone else 0)
            return
        self.marquee.point(
            next((p for p, (row, start, end) in self._cuts.items() if row == line and start <= mouse.x < end), None),
            self.now(),
        )
        if target == "input" and mouse.kind == "press":
            self.field.mouse("press", mouse.x - field_zone[1], mouse.double)
            return
        self.hover = target if target not in ("input", "edit") else None
        if self.hover is not None:
            self._focus_key = self.hover
            if mouse.kind == "press":
                self.choose(self.hover)

    # --- drawing ---

    def lit(self):
        return self.hover if self.mouse_mode else self.focused()

    def render(self, columns, rows):
        return MenuLook(self, columns, rows).frame()

    def _message_line(self):
        if self.editing:
            return self.editing[1].message or (style.red(self.message) if self.message else "")
        if self.field.message:
            return self.field.message
        if self.message:
            return style.red(self.message)
        query = self.query()
        if query:
            found = self.match_count()
            return style.gray(t("menu.matches", n=found)) if found else style.red(t("menu.no_matches", query=query))
        return ""

    def signature(self):
        """What makes this menu the same menu when it is drawn again: its numbered options (the recent actions
        and the texts beside the options change, so they do not count)."""
        return tuple((e.number, strip_ansi(e.label)) for e in self.entries if e.number)

    # --- plain text (no full screen) ---

    def plain_lines(self):
        """The menu as plain lines for consoles without full screens."""
        lines = header_lines(self.header, 78)
        digits = max((len(e.number) for e in self.entries if e.number), default=1)
        for entry in self.entries:
            if entry.title:
                if lines and lines[-1]:
                    lines.append("")
                lines.append(style.section(entry.label))
            elif entry.key is None:
                lines.append(style.gray(" " * (digits + 4) + entry.label))
            elif entry.number:
                label = style.red(entry.label) if entry.danger else entry.label
                extra = f"   {entry.extra}" if entry.extra else ""
                lines.append(f"  {style.cyan(entry.number.rjust(digits))}  {label}{extra}")
        return lines

    def plain_keys(self):
        return [e.key for e in self.entries if e.selectable and e.number]
