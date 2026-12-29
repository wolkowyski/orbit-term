"""Menus: options in sections, chosen with the mouse, the arrows or by typing.

Every menu gets the same features for free: mouse hover and click, wheel scrolling, the search (type a word and the
list is filtered), sliding texts that do not fit, and F1. Each one says what else it needs: numbers, for the menus that
are used all the time; its sections as tabs, when they are too many to be in view at once; or side by side."""

import re

from orbit.i18n import t
from orbit.term.events import Key
from orbit.ui import logo, style
from orbit.ui.menu_look import CANCEL, SAVE, MenuLook
from orbit.ui.screen import MOVES, Screen, closest
from orbit.ui.searchbox import SearchBox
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
    sign: something before the label, like the box of what can be marked.
    title: True for a section title.
    danger: drawn in red.  gray: the whole line in gray (it may still be chosen).
    keywords: more words that the search should find.
    foot: a button under the options, always there, even when searching (going back, applying...).
    off: it does nothing now: it is never marked, and with the mouse on it the line under the menu says what is missing.
    tools: [(action, sign)] that can be done with it, as small buttons at the end of its row while it is marked. The
    menu returns (action, key).
    still: it is the one that is chosen now, so choosing it does nothing.
    hidden: only seen by searching it."""

    def __init__(
        self,
        key=None,
        label="",
        extra="",
        sign="",
        title=False,
        danger=False,
        gray=False,
        full=None,
        keywords="",
        foot=False,
        about="",
        hidden=False,
        off=False,
        still=False,
        tools=(),
    ):
        self.key, self.label, self.extra, self.sign, self.title = key, label, extra, sign, title
        self.danger, self.gray, self.full, self.keywords, self.foot = danger, gray or off, full or label, keywords, foot
        self.off, self.still, self.tools = off, still, tools
        self.about, self.hidden = about, hidden
        self.number, self.tab, self.section = "", 0, 0  # the menu says them

    @property
    def selectable(self):
        return self.key is not None and not self.title

    @property
    def usable(self):
        return self.selectable and not self.off

    def has(self, wanted, only_name=False):
        """True if each of the words begins one of its own."""
        text = self.full if only_name else f"{self.full} {strip_ansi(self.extra)} {self.keywords}"
        words = set(re.findall(r"\w+", fold(text)))
        return all(any(word.startswith(w) for word in words) for w in wanted)


def item(key, label, extra="", **options):
    return Entry(key=key, label=label, extra=extra, **options)


def back(label=None):
    return Entry(key="0", label=label or t("common.back"), foot=True)


def numbered(labels):
    """Entries with the keys 1, 2, 3... from texts or (text, extra) pairs."""
    pairs = ((label, "") if isinstance(label, str) else label for label in labels)
    return [item(str(number), label, extra) for number, (label, extra) in enumerate(pairs, 1)]


def section(text, **options):
    return Entry(label=text, title=True, **options)


UNFOLD = "@unfold"  # «see more» of what is on top of the options


class MenuScreen(Screen):
    """A menu. Returns the key of the chosen entry (or the value of a shortcut).

    folds: what is said beside each option is only a help, so it can be left out to have them all in view.
    numbers: each option has one, and typing it lights the option up. For the menus of actions and the lists to pick
    one thing from; not for settings, nor for what is marked or found.
    values: what is beside each option is its value, as in «Theme: Graphite».
    tabs: each section is a tab, and only one of them is in view.
    beside: the sections go side by side as soon as there is room.
    asks: it is only a question, like which commit. What comes after it is not inside of it.
    typed: what was already being searched. When it finishes, what was typed to find what was chosen."""

    def __init__(
        self,
        entries,
        header=(),
        shortcuts=None,
        esc=None,
        keys_help=None,
        focus=None,
        folds=False,
        numbers=False,
        values=False,
        tabs=False,
        beside=False,
        asks=False,
        typed="",
    ):
        super().__init__()
        self.numbers, self.tabs, self.beside, self.folds, self.values = numbers, tabs, beside, folds, values
        self.asks, self.header = asks, list(header)
        self.entries = entries
        self.shortcuts = dict(shortcuts or {})
        self.esc = esc if esc is not None else ("0" if any(e.key == "0" for e in self.entries) else None)
        self.keys_help = keys_help or ""
        self.field, self.typed = SearchBox(t("menu.type_here")), ""
        self.field.set(typed)
        self.field.anchor = 0 if typed else None  # all of it selected: typing again takes its place
        self.logo = logo.Clock()
        self.message = ""
        self.notice = ""  # how what was done before ended
        self.hover = None
        self.editing = None  # (key, TextField) while a value is typed in its own row
        self.zones_drawn = {}  # where each option was drawn, to go from one to the one beside it
        labels = tuple(strip_ansi(e.label) for e in self.entries if e.selectable)
        self._signature = self.head().crumbs if self.head() else labels
        first = next((e for e in self.entries if e.key == focus and e.usable), None)
        first = first or next((e for e in self.entries if e.usable and not e.hidden), None)
        self.tab, self._focus_key = (first.tab, first.key) if first else (0, None)

    def head(self):
        return next((part for part in self.header if isinstance(part, style.Head)), None)

    # --- what is shown ---

    @property
    def entries(self):
        return self._entries

    @entries.setter
    def entries(self, entries):
        """The numbers start again in each tab."""
        self._entries = list(entries)
        self.tab_names, number, sections = [], 0, 0
        for entry in self._entries:
            if entry.title:
                sections += 1
            entry.section = sections
            if entry.title and self.tabs:
                self.tab_names.append(entry.label)
                number = 0
            entry.tab = max(0, len(self.tab_names) - 1)
            if self.numbers and entry.selectable and not entry.foot:
                number += 1
                entry.number = str(number)

    def typed_entry(self):
        """The option whose number is what was typed. 0 goes back."""
        text = self.field.text.strip()
        if not (self.numbers and text.isdigit()):
            return None
        some = self.shown_entries()
        return next((e for e in some if e.selectable and (e.number == text or e.key == text == "0")), None)

    def query(self):
        text = self.field.text.strip()
        return "" if self.numbers and text.isdigit() else text

    def _wanted(self):
        """The words that are being searched."""
        return re.findall(r"\w+", fold(self.query())) or [fold(self.query())]

    def shown_entries(self):
        """What is in view when nothing is being searched."""
        if self.tabs:
            return [e for e in self.entries if e.foot or (e.tab == self.tab and not e.title)]
        return [e for e in self.entries if not e.hidden]

    def visible_entries(self):
        if not self.query():
            return self.shown_entries()
        words = self._wanted()
        matches = [e for e in self.entries if e.title or e.foot or (e.selectable and e.has(words))]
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
        """The options, the button of what unfolds, and the buttons under everything."""
        entries, unfolds = self.visible_entries(), any(hasattr(part, "unfold") for part in self.header)
        keys = [e.key for e in entries if e.usable and not e.foot]
        return keys + [UNFOLD] * (unfolds and UNFOLD in self.zones_drawn and not self.query()) + self.foot_keys()

    def foot_keys(self):
        return [e.key for e in self.entries if e.foot and e.usable]

    def focused(self):
        keys = self.selectable_keys()
        if not keys:
            return None
        return self._focus_key if self._focus_key in keys else keys[0]

    def match_count(self):
        return sum(1 for e in self.visible_entries() if e.usable and not e.foot)

    # --- keyboard ---

    def typing(self):
        return self.editing is not None or self.field.lit()

    def lets_go(self):
        return not self.typing()

    def moves(self, key):
        return key.name in MOVES and not self.editing and not self.field.wants(key)

    def wakes(self, key):
        if self.editing or self.lit() is not None or self.aimed() is not None:
            return False
        between_tabs = self.tabs and key.name in ("tab", "left", "right")
        return not between_tabs and (self.moves(key) or (key.name == "enter" and not self.field.text))

    def _vertical(self, name):
        """To the option over or under the marked one, or around the ends. A list in two columns is still one list."""
        options = [e for e in self.visible_entries() if e.usable and not e.foot]
        here = next((n for n, e in enumerate(options) if e.key == self.focused()), None)
        if here is not None:
            beside = here + (1 if name == "down" else -1)
            together = 0 <= beside < len(options) and options[beside].section == options[here].section
            if together or (self.query() and 0 <= beside < len(options)):
                self._focus_key = options[beside].key
                return
        places = {key: self.zones_drawn[key] for key in self.selectable_keys() if key in self.zones_drawn}
        if not places:
            return
        if UNFOLD in places:  # it is at one end of its card, and has to be found from any column
            places[UNFOLD] = (places[UNFOLD][0], 0, 10**6)
        row, start, end = places.get(self.focused(), (0, 0, 0))
        found = closest(places, (row, start, end), name)
        if found is None:
            rows = [place[0] for place in places.values()]
            found = closest(places, (min(rows) - 1 if name == "down" else max(rows) + 1, start, end), name)
        self._focus_key = found

    def _sideways(self, name):
        """To the next tab or, without them, to the closest option of the next column. Among the buttons, along them."""
        foot, focused, step = self.foot_keys(), self.focused(), 1 if name == "right" else -1
        if focused == UNFOLD:
            return
        if focused in foot:
            self._focus_key = foot[(foot.index(focused) + step) % len(foot)]
        elif self.tabs:
            if not self.query():
                self.show_tab(self.tab + step)
        elif focused in self.zones_drawn:
            options = {e.key for e in self.visible_entries() if e.usable and not e.foot}
            places = {k: z for k, z in self.zones_drawn.items() if k in options}
            self._focus_key = closest(places, self.zones_drawn[focused], name) or focused

    def show_tab(self, number):
        self.field.set("")
        self.tab = number % len(self.tab_names)
        self._focus_key = next((e.key for e in self.shown_entries() if e.usable), None)

    def _to_the_buttons(self):
        """Tab goes to the buttons and back to the options."""
        keys, foot = self.selectable_keys(), self.foot_keys()
        options = [key for key in keys if key not in foot]
        if foot and options:
            self._focus_key = options[0] if self.focused() in foot else foot[0]

    def choose(self, key):
        self.typed = self.query()
        self.finish(key)

    def leave(self):
        if self.esc is not None:
            self.choose(self.esc)

    def _choose(self, key):
        """`choose` is for the options of each menu; what is the same in all of them is done here."""
        if key == UNFOLD:
            for part in self.header:
                if hasattr(part, "unfold"):
                    part.unfold()
        elif isinstance(key, tuple) and key[0] == "@tool":
            self.finish((key[2], key[1]))
        elif isinstance(key, tuple):
            self.show_tab(key[1])
        elif entry := next((e for e in self.entries if e.key == key and e.off), None):
            self.message = entry.about
        else:
            self.choose(key)

    def on_key(self, key):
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
        if spec == "?" and not self.field.text and self.session is not None:
            self.session.help(self.keys_help)
            return
        self.message = self.notice = ""
        if key.name == "enter":
            self._enter()
        elif key.name == "esc":
            if self.field.lit():
                self.field.set("")
            elif self.esc is not None:
                self.choose(self.esc)
        elif spec == " " and not self.field.text:
            self._choose(UNFOLD)
        elif key.name == "tab":
            self.show_tab(self.tab + (-1 if key.shift else 1)) if self.tabs else self._to_the_buttons()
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
        """Something was typed: a number lights its option up, and a word marks the first one that has it, in its name
        if there is one."""
        before = self.field.text
        change(what)
        if self.field.text == before:
            return
        entry = self.typed_entry()
        if entry is not None:
            self._focus_key = entry.key
        elif self.query():
            found = [e for e in self.visible_entries() if e.usable and not e.foot]
            named = (e.key for e in found if e.has(self._wanted(), only_name=True))
            self._focus_key = next(named, found[0].key if found else self._focus_key)

    def _go(self, name):
        pages = {"pageup": -8, "pagedown": 8, "home": -(10**6), "end": 10**6}
        if (name in pages or name in ("up", "down")) and self.numbers and self.field.text.isdigit():
            self.field.set("")
        self.field.used = False
        if name in ("up", "down"):
            self._vertical(name)
        elif name in ("left", "right"):
            self._sideways(name)
        elif name in pages:
            foot = {UNFOLD, *self.foot_keys()}
            keys = [key for key in self.selectable_keys() if key not in foot]
            if keys:
                here = keys.index(self.focused()) if self.focused() in keys else len(keys) - 1
                self._focus_key = keys[max(0, min(len(keys) - 1, here + pages[name]))]

    def _enter(self):
        text, entry = self.field.text.strip(), self.typed_entry()
        if not text:
            focused = self.focused()
            if focused is not None:
                self._choose(focused)
        elif entry is not None:
            self.field.set("")
            self._choose(entry.key)
        elif self.numbers and text.isdigit():
            self.message = t("menu.no_number", number=text)
            self.field.set("")
        elif self.match_count():
            chosen = self.focused()
            self.tab = next(e.tab for e in self.entries if e.key == chosen)
            self._choose(chosen)
            self.field.set("")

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
            return
        target = frame.zone_at(line, mouse.x)
        zone = frame.zones.get("edit")
        if self.editing and self.editing[1].dragging:
            self.editing[1].mouse(mouse.kind, mouse.x - (zone[1] if zone else 0))
            return
        if "input" in frame.zones and self.field.takes(mouse, frame.zones["input"], target == "input"):
            return
        self.hover = target if target not in ("input", "edit") else None
        if isinstance(target, tuple) and target[0] == logo.ZONE:
            self.hover = None
            if mouse.kind == "press":
                self.logo.spin(self.now())
        if not self.editing and self.hover in self.selectable_keys():
            self._focus_key = self.hover
        if mouse.kind != "press":
            return
        if self.editing and target == "edit":
            self.editing[1].mouse("press", mouse.x - zone[1], mouse.double)
        elif self.hover in (SAVE, CANCEL):
            self._edit_key(Key("enter" if self.hover == SAVE else "esc"))
        else:
            self.editing = None  # a click on any other place closes the box
            if self.hover is not None:
                self._choose(self.hover)

    # --- drawing ---

    def tick(self, now):
        moved, wake = self.marquee.tick(now)
        turned, next_turn = self.logo.tick(now)
        return moved or turned, min((w for w in (wake, next_turn) if w is not None), default=None)

    def lit(self):
        """What is marked: what is under the mouse or, moving with the keyboard, what the arrows chose. What does
        nothing now never is."""
        if self.mouse_mode:
            if isinstance(self.hover, tuple) and self.hover[0] == "@tool":
                return self.hover[1]
            dead = self.hover is None or self.hover == ("@tab", self.tab) or self.is_off(self.hover)
            return None if dead else self.hover
        return self.focused() if not self.query() or self.match_count() else None

    def is_off(self, key):
        return any(entry.off and entry.key == key for entry in self.entries)

    def aimed(self):
        """What Enter would choose of what is being typed: the option with that number, or the first one with that
        word. It is hardly marked, because it is not where one is."""
        if self.editing or not self.mouse_mode or not self.field.text.strip():
            return None
        entry = self.typed_entry()
        if entry is not None:
            return entry.key
        return self.focused() if self.query() and self.match_count() else None

    def told(self):
        """The option that the last row is about: the marked one, also if it does nothing now, or the one
        whose value is being typed."""
        if self.editing:
            return self.editing[0]
        return (self.hover if self.mouse_mode else self.focused()) or self.aimed()

    def render(self, columns, rows):
        return MenuLook(self, columns, rows).frame()

    def message_line(self):
        if self.editing:
            return self.editing[1].message or (style.red(self.message) if self.message else "")
        if self.field.message:
            return self.field.message
        if self.message:
            return style.red(self.message)
        query = self.query()
        if query:
            found = self.match_count()
            return style.gray(t("menu.matches", n=found)) if found else ""
        return self.notice

    def signature(self):
        """Where it is: its options can change."""
        return self._signature

    # --- plain text (no full screen) ---

    def _plain_numbers(self):
        """[(what is typed, entry)]: there every option has a number, because there is nothing else to choose with."""
        found, number = [], 0
        for entry in self.entries:
            if entry.key in ("0", "+", "-"):
                found.append((entry.key, entry))
            elif entry.selectable:
                number += 1
                found.append((str(number), entry))
            else:
                found.append(("", entry))
        return found

    def plain_lines(self):
        """The menu as plain lines for consoles without full screens."""
        lines, options = header_lines(self.header, 78), self._plain_numbers()
        digits = max((len(number) for number, _ in options), default=1)
        for number, entry in options:
            if entry.title:
                if lines and lines[-1]:
                    lines.append("")
                lines.append(style.section(entry.label))
            elif entry.key is None:
                lines.append(style.gray(" " * (digits + 4) + entry.label))
            else:
                label = f"{entry.sign} {entry.label}".strip()
                label = style.red(label) if entry.danger else label
                extra = f"   {entry.extra}" if entry.extra else ""
                lines.append(f"  {style.cyan(number.rjust(digits))}  {label}{extra}")
        return lines

    def plain_keys(self):
        """{what is typed: the key of its option}."""
        return {number: entry.key for number, entry in self._plain_numbers() if number}
