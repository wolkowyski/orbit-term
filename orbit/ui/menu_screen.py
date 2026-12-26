"""Menus: a column of options with sections, chosen with the mouse, the arrows, a number or by searching.

Every menu gets the same features for free: mouse hover and click, wheel scrolling, a number for every option (typing it
lights the option up), the search (type a word and the list is filtered), «see more» for what is used less, sliding
texts that do not fit, the help bar and F1."""

import re

from orbit.core import preferences
from orbit.i18n import t
from orbit.ui import logo, style
from orbit.ui.menu_look import MenuLook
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
    extra: information shown beside it (may carry colors).  about: what it is for, said under the menu.
    number: what is typed to choose it. The menu gives one to every option that has none.
    sign: something before the label, like the box of what can be marked.
    title: True for a section title.
    danger: drawn in red.  gray: the whole line in gray (it may still be chosen).
    keywords: more words that the search should find.
    foot: under the options and apart from them, and always there, even when searching (going back, applying...).
    more: only seen after «see more», or by searching."""

    __slots__ = (
        *("key", "label", "extra", "number", "sign", "title", "danger", "gray", "full", "keywords", "foot", "about"),
        "more",
    )

    def __init__(
        self,
        key=None,
        label="",
        extra="",
        number=None,
        sign="",
        title=False,
        danger=False,
        gray=False,
        full=None,
        keywords="",
        foot=False,
        about="",
        more=False,
    ):
        self.key, self.label, self.extra, self.number, self.title = key, label, extra, number, title
        self.danger, self.gray, self.full, self.keywords, self.foot = danger, gray, full or label, keywords, foot
        self.sign, self.about, self.more = sign, about, more

    @property
    def selectable(self):
        return self.key is not None and not self.title

    def words(self):
        return set(re.findall(r"\w+", fold(f"{self.full} {strip_ansi(self.extra)} {self.keywords}")))


def item(key, label, extra="", **options):
    """An option whose key is also its number, unless it is not one."""
    return Entry(key=key, label=label, extra=extra, number=key if key.isdigit() else None, **options)


def back(label=None):
    return item("0", label or t("common.back"), foot=True)


def numbered(labels):
    """Entries 1, 2, 3... from texts or (text, extra) pairs."""
    pairs = ((label, "") if isinstance(label, str) else label for label in labels)
    return [item(str(number), label, extra) for number, (label, extra) in enumerate(pairs, 1)]


def section(text, more=False):
    return Entry(label=text, title=True, more=more)


MORE, UNFOLD = "@more", "@unfold"  # «see more» of the options, and of what is on top of them
_opened = set()  # the menus in which everything was asked for, while Orbit is open


class MenuScreen(Screen):
    """A menu. Returns the key of the chosen entry (or the value of a shortcut).

    folds: what is said beside each option is only a help, so it can be left out to have them all in view."""

    def __init__(
        self, entries, header=(), shortcuts=None, esc=None, search=True, help_bar=None, focus=None, folds=False
    ):
        super().__init__()
        ways = [part.crumbs for part in header if isinstance(part, style.Head)]
        self._signature = ways[0] if ways else tuple(strip_ansi(e.label) for e in entries if e.number)
        self.entries = entries
        self.header = list(header)
        self.shortcuts = dict(shortcuts or {})
        self.esc = esc if esc is not None else ("0" if any(e.key == "0" for e in self.entries) else None)
        self.search, self.folds = search, folds
        self.help_bar = help_bar
        self.field = TextField(placeholder=t("menu.type_here" if search else "menu.type_number"), max_length=80)
        self.logo = logo.Clock(preferences.get("moving_logo"))
        self.message = ""
        self.mouse_mode = False
        self.hover = None
        self.session = None
        self.editing = None  # (key, TextField) while a value is typed in its own row
        self.zones_drawn = {}  # where each option was drawn, to go from one column to the next
        keys = [e.key for e in self.entries if e.selectable]
        self._focus_key = focus if focus in keys else keys[0] if keys else None
        if any(e.more and e.key == self._focus_key for e in self.entries):
            _opened.add(self._signature)
        self._cuts = {}

    # --- what is shown ---

    @property
    def entries(self):
        return self._entries

    @entries.setter
    def entries(self, entries):
        """Every option has a number: first the ones that are always in view, then «see more» and what it shows."""
        self._entries = list(entries)
        if any(e.more for e in self._entries) and all(e.key != MORE for e in self._entries):
            first = next((i for i, e in enumerate(self._entries) if e.foot), len(self._entries))
            self._entries.insert(first, Entry(key=MORE, foot=True))
        last = max((int(e.number) for e in self._entries if e.number and e.number.isdigit()), default=0)
        without = [e for e in self._entries if e.selectable and not e.number]
        for entry in sorted(without, key=lambda e: (e.more, e.key == MORE)):
            last += 1
            entry.number = str(last)

    def opened(self):
        return self._signature in _opened

    def typed_entry(self):
        """The option whose number (or key) is what was typed."""
        text = self.field.text.strip()
        return next((e for e in self.entries if text and e.selectable and text in (e.number, e.key)), None)

    def query(self):
        text = self.field.text.strip()
        return "" if not text or text.isdigit() or self.typed_entry() else text

    def shown_entries(self):
        """All of them, but the ones that are used less if nobody asked for them."""
        toggle = next((e for e in self.entries if e.key == MORE), None)
        if toggle is None:
            return self.entries
        toggle.label = toggle.full = t("menu.less" if self.opened() else "menu.more")
        return self.entries if self.opened() else [e for e in self.entries if not e.more]

    def visible_entries(self):
        query = self.query()
        if not query or not self.search:
            return self.shown_entries()
        words = re.findall(r"\w+", fold(query)) or [fold(query)]
        matches = [
            e
            for e in self.entries
            if e.title
            or (e.foot and e.key != MORE)
            or (e.selectable and all(any(word.startswith(w) for word in e.words()) for w in words))
        ]
        # a section title only stays if something under it stayed
        result = []
        for i, entry in enumerate(matches):
            if entry.title:
                following = next((m for m in matches[i + 1 :] if m.title or not m.foot), None)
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
        return sum(1 for e in self.visible_entries() if e.selectable and not e.foot)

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

    def _choose(self, key):
        """An option was chosen: `choose` is for the ones of the menu, and «see more» is the same in all of them."""
        if key == UNFOLD:
            for part in self.header:
                if hasattr(part, "unfold"):
                    part.unfold()
        elif key != MORE:
            self.choose(key)
        elif self.opened():
            _opened.discard(self._signature)
            self._focus_key = MORE
        else:
            _opened.add(self._signature)
            self._focus_key = next(e.key for e in self.entries if e.more and e.selectable)

    def on_key(self, key):
        self.mouse_mode = False
        self.logo.touch()
        if self.editing:
            self._edit_key(key)
            return
        spec = key.spec()
        if spec in self.shortcuts:
            self.finish(self.shortcuts[spec])
            return
        if key.is_ctrl("c"):
            if not self.field.selection():
                raise KeyboardInterrupt
            self.field.key(key)
            return
        if spec == "f1" or (spec == "?" and not self.field.text):
            if self.session is not None:
                self.session.help()
            return
        self.message = ""
        if key.name == "enter":
            self._enter()
        elif key.name == "esc":
            if self.field.text:
                self.field.set("")
            elif self.esc is not None:
                self.choose(self.esc)
        elif spec == " " and not self.field.text:
            self._choose(UNFOLD)
        elif self.field.wants(key):
            self._type(self.field.key, key)
        else:
            self._go(key.name)

    def on_paste(self, text):
        if self.editing:
            self.editing[1].paste(text)
        else:
            self._type(self.field.paste, text)

    def _type(self, change, what):
        """Something was typed: a number lights its option up, and a word marks the first one that has it."""
        before = self.field.text
        change(what)
        if self.field.text == before:
            return
        if not self.search and not self.typed_entry():
            self.field.set("".join(c for c in self.field.text if c.isdigit()))
        entry = self.typed_entry()
        if entry is not None:
            if entry.more:
                _opened.add(self._signature)
            self._focus_key = entry.key
        elif self.query():
            found = (e.key for e in self.visible_entries() if e.selectable and not e.foot)
            self._focus_key = next(found, self._focus_key)

    def _go(self, name):
        steps = {"up": -1, "down": 1, "pageup": -8, "pagedown": 8, "home": -(10**6), "end": 10**6}
        if name in steps:
            if self.field.text.isdigit():
                self.field.set("")
            self._move(steps[name])
        elif name in ("left", "right"):
            self._sideways(1 if name == "right" else -1)

    def _enter(self):
        text, entry = self.field.text.strip(), self.typed_entry()
        if not text:
            focused = self.focused()
            if focused is not None:
                self._choose(focused)
        elif entry is not None:
            self.field.set("")
            self._choose(entry.key)
        elif text.isdigit():
            self.message = t("menu.no_number", number=text)
            self.field.set("")
        elif self.match_count():
            self._choose(self.focused())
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
        self.logo.touch()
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
        self.hover = target if target not in ("input", "edit", UNFOLD) else None
        if self.hover is not None:
            self._focus_key = self.hover
        if mouse.kind == "press" and target not in (None, "edit"):
            self._choose(target)

    # --- drawing ---

    def tick(self, now):
        moved, wake = self.marquee.tick(now)
        turned, next_turn = self.logo.tick(now)
        return moved or turned, min((w for w in (wake, next_turn) if w is not None), default=None)

    def lit(self):
        """What is marked: under the mouse or with the keyboard. A number that no option has marks none."""
        if self.mouse_mode:
            return self.hover
        return None if self.field.text.strip().isdigit() and self.typed_entry() is None else self.focused()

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
        """What makes this menu the same menu when it is drawn again: where it is (its options can change)."""
        return self._signature

    # --- plain text (no full screen) ---

    def plain_lines(self):
        """The menu as plain lines for consoles without full screens: all of it, because there nothing unfolds."""
        lines = header_lines(self.header, 78)
        digits = max((len(e.number) for e in self.entries if e.number), default=1)
        for entry in self.entries:
            if entry.title:
                if lines and lines[-1]:
                    lines.append("")
                lines.append(style.section(entry.label))
            elif entry.key is None:
                lines.append(style.gray(" " * (digits + 4) + entry.label))
            elif entry.key != MORE:
                label = f"{entry.sign} {entry.label}".strip()
                label = style.red(label) if entry.danger else label
                extra = f"   {entry.extra}" if entry.extra else ""
                lines.append(f"  {style.cyan(entry.number.rjust(digits))}  {label}{extra}")
        return lines

    def plain_keys(self):
        """{what is typed: the key of its option}."""
        return {e.number: e.key for e in self.entries if e.selectable and e.key != MORE}
