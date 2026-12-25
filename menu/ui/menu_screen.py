"""Menus: a column of buttons with sections, chosen with the mouse, the arrows, a number or by searching.

Every menu gets the same features for free: mouse hover and click, wheel scrolling, typing a number, the
search bar (type a word and the list is filtered), sliding texts that do not fit, the help bar and F1."""
import re
from dataclasses import dataclass

from menu.i18n import t
from menu.term.events import key_spec
from menu.ui import style
from menu.ui.marquee import fit
from menu.ui.screen import Frame, Screen, hit
from menu.ui.text import width, fold, strip_ansi, clip
from menu.ui.textfield import TextField

MARGIN, GAP = "  ", "   "


@dataclass
class Entry:
    """One line of a menu.

    key: what the menu returns when it is chosen (None: it cannot be chosen).
    label: the button text; `full` is the complete text when `label` is a shortened one (it slides on hover).
    extra: information shown to the right (may carry colors).
    number: what is shown before the label ("1", "0"...); None shows a bullet.
    title: True for a section title.
    danger: drawn in red.  gray: the whole line in gray (it may still be chosen).
    keywords: more words that the search should find.  keep: always shown, even when searching."""
    key: str = None
    label: str = ""
    extra: str = ""
    number: str = None
    title: bool = False
    danger: bool = False
    gray: bool = False
    full: str = None
    keywords: str = ""
    keep: bool = False

    @property
    def selectable(self):
        return self.key is not None and not self.title


def item(key, label, extra="", **options):
    """A numbered entry: the key is also the number shown."""
    return Entry(key=key, label=label, extra=extra, number=key, **options)


def section(text):
    return Entry(label=text, title=True)


class MenuScreen(Screen):
    """A menu. Returns the key of the chosen entry (or the value of a shortcut)."""

    def __init__(self, entries, header=(), question=None, shortcuts=None, esc=None, search=True, help_lines=None):
        super().__init__()
        self.entries = list(entries)
        self.header = list(header)
        self.question = t("common.choose_option") if question is None else question
        self.shortcuts = dict(shortcuts or {})
        self.esc = esc if esc is not None else ("0" if any(e.key == "0" for e in self.entries) else None)
        self.search = search
        self.help_lines = help_lines
        self.field = TextField(max_length=40)
        self.message = ""
        self.mouse_mode = False
        self.hover = None
        self.session = None
        self.editing = None          # (key, TextField) while a value is typed in its own row
        self._edit_cursor = None
        selectable = [e.key for e in self.entries if e.selectable]
        self.index = 0
        self._focus_key = selectable[0] if selectable else None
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
        matches = []
        for entry in self.entries:
            if entry.title:
                matches.append(entry)
                continue
            haystack = set(re.findall(r"\w+", fold(f"{entry.label} {entry.full or ''} {entry.keywords}")))
            if entry.keep or (entry.selectable and all(any(h.startswith(w) for h in haystack) for w in words)):
                matches.append(entry)
        # a section title only stays if something under it stayed
        result = []
        for i, entry in enumerate(matches):
            if entry.title:
                following = next((m for m in matches[i + 1:] if m.title or not m.keep), None)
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

    def choose(self, key):
        self.finish(key)

    def on_key(self, key):
        self.mouse_mode = False
        if self.editing:
            self._edit_key(key)
            return
        spec = key_spec(key)
        if spec in self.shortcuts:
            self.finish(self.shortcuts[spec])
            return
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        if spec == "f1" or (spec == "?" and not self.field.text):
            self.show_help()
            return
        self.message = ""
        if key.name in ("up", "down"):
            self._move(-1 if key.name == "up" else 1)
            if self.field.text.isdigit():
                self.field.set("")
            return
        if key.name in ("pageup", "pagedown"):
            self._move(-5 if key.name == "pageup" else 5)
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
            keys = [e.key for e in self.visible_entries() if e.selectable and not e.keep]
            if keys:
                self._focus_key = keys[0]

    def _enter(self):
        text = self.field.text.strip()
        if not text:
            focused = self.focused()
            if focused is not None:
                self.choose(focused)
            return
        if self._is_key(text):
            self.field.set("")
            self.choose(text)
            return
        if text.isdigit():
            self.field.set("")
            self.message = t("common.invalid_option")
            return
        if self.match_count():
            self.choose(self.focused())
        else:
            self.message = t("menu.no_matches", query=text)

    def show_help(self):
        if self.session is not None:
            self.session.help(self.help_lines)

    # --- editing a value in its own row (settings) ---

    def start_edit(self, key, value):
        self.editing = (key, TextField(value))

    def submit_edit(self, key, text):
        """Saves what was typed. Returns (close the box, message). Screens that edit override it."""
        return True, ""

    def _edit_key(self, key):
        entry_key, box = self.editing
        if key.is_ctrl("c"):
            box.key(key)
            return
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
            box = self.editing[1]
            zone = frame.zones.get("edit")
            column = mouse.x - zone[1] if zone else 0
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
        part = next((p for p, (row, start, end) in self._cuts.items()
                     if row == line and start <= mouse.x < end), None)
        self.marquee.point(part, self.now())
        self.hover = target if target not in ("input", "edit") else None
        if target == "input" and mouse.kind == "press":
            self.field.mouse("press", mouse.x - field_zone[1], mouse.double)
            return
        if self.hover is None:
            return
        self._focus_key = self.hover
        if mouse.kind == "press":
            self.activate(self.hover)

    def activate(self, key):
        """A click on an entry. Settings override it (a click opens the value for typing)."""
        self.choose(key)

    # --- drawing ---

    def lit(self):
        return self.hover if self.mouse_mode else self.focused()

    def render(self, columns, rows):
        entries = self.visible_entries()
        lit = self.lit()
        usable = max(12, columns - 1)
        self._cuts = {}
        numbered = [e for e in self.entries if e.selectable]
        digits = max((len(e.number) for e in numbered if e.number), default=1)
        label_width = max((width(self._prefix(e, digits)) + width(e.full or e.label) for e in numbered), default=0)
        natural = 0
        for e in self.entries:
            if e.title:
                continue
            row_width = len(MARGIN) + label_width + 1
            if e.extra:
                row_width += len(GAP) + width(e.extra)
            natural = max(natural, row_width)
        block = min(max(natural, 12), usable)
        start = max(0, (usable - block) // 2)
        middle = start + block // 2
        available = block - len(MARGIN)
        lines, zones = [], {}

        def slide(part, text, columns_, row, col, shown=None):
            drawn, was_cut = fit(text, columns_, self.marquee.step_for(part), shown)
            if was_cut:
                self._cuts[part] = (row, col, col + columns_)
            return drawn

        def centered(part, text):
            row = len(lines)
            if width(text) > usable:
                return slide(part, text, usable, row, 0)
            return " " * max(0, min(usable - width(text), middle - width(text) // 2)) + text

        for i, line in enumerate(self.header):
            lines.append(centered(f"header{i}", line))
        for index, entry in enumerate(entries):
            if entry.title:
                if lines and lines[-1]:
                    lines.append("")
                lines.append(centered(f"title{index}", style.section(entry.label)))
                continue
            lines.append(self._entry_line(entry, index, lit, digits, label_width, start, available, usable,
                                          len(lines), zones, slide))
        footer_start = len(lines)
        lines.append("")
        message = self._message_line()
        if message:
            text = MARGIN + message
            left = max(0, min(start, usable - width(text)))
            lines.append(" " * left + slide("message", text, usable - left, len(lines), left))
        else:
            lines.append("")
        cursor = None
        if self.editing:
            lines.append(" " * start + MARGIN + style.gray(t("settings.edit_hint")))
            cursor = self._edit_cursor
        else:
            label = " " * start + MARGIN + self.question
            room = max(4, usable - width(label))
            drawn, column = self.field.render(room, boxed=False)
            zones["input"] = (len(lines), width(label), width(label) + room)
            cursor = (len(lines), width(label) + column)
            lines.append(label + drawn)
        help_text = MARGIN + t("menu.help_bar" if self.search else "menu.help_bar_no_search")
        left = max(0, min(start, usable - width(help_text)))
        lines.append(" " * left + style.gray(clip(help_text, usable - left)))
        top = 0
        stable = self._full_height(len(lines) - footer_start)
        if stable < rows:  # centered from top to bottom, measured with every entry so it does not jump
            top = max(0, (rows - stable) // 2)
            lines = [""] * top + lines
            zones = {k: (r + top, a, b) for k, (r, a, b) in zones.items()}
            self._cuts = {k: (r + top, a, b) for k, (r, a, b) in self._cuts.items()}
            cursor = (cursor[0] + top, cursor[1]) if cursor else None
        focus = zones[self.focused()][0] if self.focused() in zones else None
        return Frame(lines, zones, cursor=cursor, focus=focus, footer=len(lines) - footer_start - top)

    def _full_height(self, footer):
        height, previous_blank = len(self.header), not self.header or not self.header[-1]
        for entry in self.entries:
            if entry.title:
                height += 1 if previous_blank else 2
            else:
                height += 1
            previous_blank = False
        return height + footer

    def _message_line(self):
        if self.editing:
            return self.editing[1].message or (style.red(self.message) if self.message else "")
        if self.field.message:
            return self.field.message
        if self.message:
            return style.red(self.message)
        query = self.query()
        if query:
            count = self.match_count()
            return style.gray(t("menu.matches", count=count)) if count else style.red(t("menu.no_matches", query=query))
        return ""

    def signature(self):
        """What makes this menu the same menu when it is drawn again: its numbered options (the recent actions
        and the texts beside the options change, so they do not count)."""
        return tuple((e.number, strip_ansi(e.label)) for e in self.entries if e.number)

    @staticmethod
    def _prefix(entry, digits):
        """«1. » or «* », right-aligned so «9.» and «10.» line up."""
        return f"{entry.number:>{digits}}. " if entry.number else "*".rjust(digits) + "  "

    def _entry_line(self, entry, index, lit, digits, label_width, start, available, usable, row, zones, slide):
        indent = " " * (digits + 2)
        if entry.key is None:  # a gray line that cannot be chosen
            shown_text, full_text, number = f"{indent}{entry.label}", f"{indent}{entry.full or entry.label}", ""
        else:
            number = self._prefix(entry, digits).rstrip()
            shown_text, full_text = f" {entry.label}", f" {entry.full or entry.label}"
        chosen = entry.key is not None and entry.key == lit
        prefix = MARGIN[:-1] + (">" if chosen else " ")
        if chosen and style.enabled():
            prefix = MARGIN[:-1] + style.HIGHLIGHT + ">" + style.RESET
        editing = self.editing is not None and self.editing[0] == entry.key
        extra = entry.extra
        reserve = min(width(extra), 12) + len(GAP) if (extra or editing) else 0
        if editing:
            reserve = 12 + len(GAP)
        button_width = max(1, min(label_width + 1, available - reserve))
        part = f"{entry.key or index}|btn"
        column = start + len(MARGIN)

        def paint(text):
            if entry.gray or entry.key is None:
                return style.gray(number + text)
            if number and entry.number:
                return style.yellow(number) + (style.red(text) if entry.danger else text)
            return style.gray(number) + (style.red(text) if entry.danger else text)

        if chosen:
            drawn = slide(part, number + full_text, button_width, row, column, shown=number + shown_text)
            if style.enabled():
                button = style.HIGHLIGHT + strip_ansi(drawn) + " " * max(0, button_width - width(drawn)) + style.RESET
            else:
                button = drawn + " " * max(0, button_width - 1 - width(drawn)) + "<"
        else:
            drawn = slide(part, paint(full_text), button_width, row, column, shown=paint(shown_text))
            button = drawn + " " * max(0, button_width - width(drawn))
        line = " " * start + prefix + button
        if editing:
            box = self.editing[1]
            extra_start = column + button_width + len(GAP)
            room = max(8, usable - extra_start)
            drawn, cursor_col = box.render(room, boxed=True, focused=True)
            zones["edit"] = (row, extra_start + 1, extra_start + room - 1)
            self._edit_cursor = (row, extra_start + cursor_col)
            line += GAP + drawn
        elif extra:
            extra_start = column + button_width + len(GAP)
            room = max(0, available - button_width - len(GAP))
            line += GAP + slide(f"{entry.key or index}|ext", extra, room, row, extra_start)
        if entry.key is not None:
            zones[entry.key] = (row, column, column + button_width)
        return line

    # --- plain text (no full screen) ---

    def plain_lines(self):
        """The menu as plain lines for consoles without full screens."""
        lines = list(self.header)
        digits = max((len(e.number) for e in self.entries if e.number), default=1)
        for entry in self.entries:
            if entry.title:
                if lines and lines[-1]:
                    lines.append("")
                lines.append(MARGIN + style.section(entry.label))
            elif entry.key is None or not entry.number:
                if entry.key is None:
                    lines.append(MARGIN + style.gray(" " * (digits + 2) + entry.label))
            else:
                label = style.red(entry.label) if entry.danger else entry.label
                if entry.gray:
                    label = style.gray(entry.label)
                extra = f"{GAP}{entry.extra}" if entry.extra else ""
                lines.append(f"{MARGIN}{style.yellow(entry.number.rjust(digits) + '.')} {label}{extra}")
        return lines

    def plain_keys(self):
        return [e.key for e in self.entries if e.selectable and e.number]
