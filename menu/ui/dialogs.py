"""A question in the middle of the screen: some text, an optional box to type in, and buttons."""
import re

from menu.ui import style
from menu.ui.screen import Frame, Screen, hit
from menu.ui.text import strip_ansi, width, wrap_words
from menu.ui.textfield import TextField

MAX_TEXT_WIDTH = 76
MAX_FIELD_WIDTH = 64


# A row of a list (a file, a commit...): «   - name» or a Git status code like « M name». The rows of one list
# share their left edge, so the list is centered as a block instead of row by row.
LIST_ROW = re.compile(r"^(\s*- |[ MADRCU?!]{2} \S)")


def _margins(content, usable):
    margins = [max(0, (usable - w) // 2) for w, *_ in content]
    i = 0
    while i < len(content):
        if not content[i][4]:
            i += 1
            continue
        j = i
        while j < len(content) and content[j][4]:
            j += 1
        left = max(0, (usable - max(w for w, *_ in content[i:j])) // 2)
        margins[i:j] = [left] * (j - i)
        i = j
    return margins


class Button:
    def __init__(self, label, key, validates=False):
        self.label, self.key, self.validates = label, key, validates


class Dialog(Screen):
    """A centered question. Returns (key of the chosen button, value typed and validated or None).

    lines: texts above, as text or (text, style); "" is a blank line.
    buttons: Button objects (or (label, key, validates) tuples). A validating button checks the box first.
    field: placeholder of the box (None = no box).  validate: returns the final value or raises ValueError.
    esc: what Esc returns (None = Esc does nothing).  enter_button: the button Enter presses from the box.
    shortcuts: {letter: button index}, only without a box.  rows: how many buttons go in each row, for example
    (3, 1, 2); buttons in one row share their width.  hint: a gray line under the buttons."""

    def __init__(self, title, lines, buttons, field=None, value="", validate=None, hint="", esc=None,
                 enter_button=0, initial_focus=None, shortcuts=None, rows=None):
        super().__init__()
        self.title = title
        self.lines = [(x, "normal") if isinstance(x, str) else x for x in lines]
        self.buttons = [b if isinstance(b, Button) else Button(*b) for b in buttons]
        self.field = TextField(value, placeholder=field) if field is not None else None
        self.validate = validate
        self.hint = hint
        self.esc = esc
        self.enter_button = enter_button
        self.shortcuts = shortcuts or {}
        self.button_rows = rows
        self.warning = ""
        self.order = (["field"] if self.field else []) + list(range(len(self.buttons)))
        self.focus = initial_focus if initial_focus is not None else ("field" if self.field else enter_button)
        self.mouse_mode = False
        self.hover = None

    def lit(self, key):
        """True if `key` ("field" or a button index) is drawn highlighted. The box stays white while it has the
        focus; a button is lit under the mouse (or with the keyboard focus when the mouse is not used)."""
        if key == "field" and self.focus == "field":
            return True
        return self.hover == key if self.mouse_mode else self.focus == key

    # --- actions ---

    def _move_focus(self, step):
        if self.field:
            self.field.anchor = None
        if self.focus is None:
            self.focus = self.order[0 if step > 0 else -1]
            return
        self.focus = self.order[(self.order.index(self.focus) + step) % len(self.order)]

    def activate(self, index):
        button = self.buttons[index]
        if not button.validates or self.field is None:
            self.finish((button.key, None))
            return
        text = self.field.text.strip()
        if self.validate is None:
            self.finish((button.key, text))
            return
        try:
            value = self.validate(text)
        except ValueError as error:
            self.warning = str(error)
            self.focus = "field"
            return
        self.finish((button.key, value))

    def on_paste(self, text):
        if self.field:
            self.focus = "field"
            self.field.paste(text)

    def on_key(self, key):
        if key.is_ctrl("c"):
            if self.field is None:
                raise KeyboardInterrupt
            self.warning = ""
            self.field.key(key)
            return
        self.warning = ""
        if self.field:
            self.field.message = ""
        self.mouse_mode = False
        if self.field and (key.is_ctrl("v") or (key.shift and key.name == "insert")):
            self.focus = "field"
            self.field.key(key)
            return
        if key.name == "esc":
            if self.esc is not None:
                self.finish((self.esc, None))
            return
        if key.name == "tab":
            self._move_focus(-1 if key.shift else 1)
            return
        if key.name in ("up", "down"):
            self._move_focus(-1 if key.name == "up" else 1)
            return
        if self.focus == "field":
            if key.name == "enter":
                self.activate(self.enter_button)
            else:
                self.field.key(key)
            return
        if key.name in ("left", "right"):
            step = -1 if key.name == "left" else 1
            if self.focus is None:
                self._move_focus(step)
            else:
                self.focus = (self.focus + step) % len(self.buttons)
            return
        if key.name == "enter":
            if self.focus is not None:
                self.activate(self.focus)
            return
        if self.field is None and key.is_char():
            index = self.shortcuts.get(key.char.lower())
            if index is not None:
                self.activate(index)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        self.mouse_mode = True
        zone = frame.zones.get("field")
        column = mouse.x - zone[1] - 1 if zone else 0
        if self.field and self.field.dragging and mouse.kind in ("drag", "release", "move"):
            self.field.mouse(mouse.kind, column)
            self.hover = "field"
            return
        target = hit(frame.zones, line, mouse.x)
        self.hover = target[1] if isinstance(target, tuple) else target
        if mouse.kind != "press":
            return
        if target is None:
            self.focus = None
            if self.field:
                self.field.anchor = None
        elif target == "field":
            self.focus = "field"
            self.field.mouse("press", column, mouse.double, self.now())
        else:
            self.activate(self.hover)

    # --- drawing ---

    def render(self, columns, rows):
        usable = max(10, columns - 1)
        text_width = max(10, min(MAX_TEXT_WIDTH, usable - 4))
        content = []  # (width, text, [(key, from, width)], cursor column, part of a list)

        def add(text="", w=None, zones=(), cursor=None, listed=False):
            content.append((width(text) if w is None else w, text, list(zones), cursor, listed))

        if self.title:
            add(style.title(self.title))
            add()
        for text, kind in self.lines:
            if not text:
                add()
                continue
            listed = bool(LIST_ROW.match(strip_ansi(text)))
            for part in [text] if "\033" in text or listed else wrap_words(text, text_width):
                add(style.styled(kind, part), listed=listed)
        if self.field:
            add()
            field_width = max(12, min(MAX_FIELD_WIDTH, usable - 8))
            drawn, cursor = self.field.render(field_width, boxed=True, focused=self.focus == "field",
                                              highlighted=self.lit("field"))
            add(drawn, field_width, [("field", 0, field_width)], cursor)
            if self.warning:
                message = style.red(self.warning)
                parts = wrap_words(self.warning, text_width)[:2]
                parts = [style.red(p) for p in parts]
            elif self.field.message:
                message = self.field.message
                parts = [message]
            else:
                parts = []
            add()
            for k in range(2):  # always two rows for the warning, so nothing below jumps when it appears
                add(parts[k] if k < len(parts) else "")
            add()
        else:
            add()
        indexes, groups = list(range(len(self.buttons))), []
        for count in self.button_rows or (len(self.buttons),):
            groups.append(indexes[:count])
            indexes = indexes[count:]
        for g, group in enumerate(groups):
            if g:
                add()
            widths = [width(self.buttons[i].label) + 4 for i in group]
            if self.button_rows:
                widths = [max(widths)] * len(widths)
            total = sum(widths) + 3 * (len(widths) - 1)
            if total <= usable - 2:
                zones, start = [], 0
                for i, w in zip(group, widths):
                    zones.append((("b", i), start, w))
                    start += w + 3
                add("   ".join(self._box(i, w if self.button_rows else None) for i, w in zip(group, widths)),
                    total, zones)
            else:
                for i, w in zip(group, widths):
                    add(self._box(i, w if self.button_rows else None), w, [(("b", i), 0, w)])
        if self.hint:
            add()
            add(style.gray(self.hint))
        top = max(0, (rows - len(content)) // 2)
        lines, zones, cursor = [""] * top, {}, None
        margins = _margins(content, usable)
        for i, (w, text, row_zones, cursor_col, _) in enumerate(content):
            margin = margins[i]
            lines.append(" " * margin + text)
            for key, start, zone_width in row_zones:
                zones[key] = (top + i, margin + start, margin + start + zone_width)
            if cursor_col is not None:
                cursor = (top + i, margin + cursor_col)
        focus = None
        key = "field" if self.focus == "field" else (("b", self.focus) if self.focus is not None else None)
        if key in zones:
            focus = zones[key][0]
        return Frame(lines, zones, cursor=cursor, focus=focus)

    def _box(self, index, box_width=None):
        label = self.buttons[index].label
        if box_width is not None:
            label = label.center(box_width - 4)
        return style.box(label, self.lit(index))
