"""A question on a card in the middle of the screen: some text, an optional box to type in, and buttons."""

from orbit.core import preferences
from orbit.ui import buttons, cards, style
from orbit.ui.screen import MOVES, Frame, Screen
from orbit.ui.text import cut, split_rows_by_words, wrap_words
from orbit.ui.textfield import TextField

CARD, WIDEST = 80, 100  # the usual width of the card, and up to where it grows to have its buttons in one row


class Button:
    def __init__(self, label, key, validates=False):
        self.label, self.key, self.validates = label, key, validates


class Dialog(Screen):
    """A question. Returns (key of the chosen button, value typed and validated or None).

    lines: texts above, as text or (text, style); "" is a blank line.
    buttons: Button objects (or (label, key, validates) tuples). A validating button checks the box first.
    field: placeholder of the box (None = no box).  validate: returns the final value or raises ValueError.
    esc: what Esc returns (None = Esc does nothing).  enter_button: the button Enter presses from the box.
    shortcuts: {letter: button index}, only without a box.  hint: a gray line under the buttons.
    A line of the kind "hint" explains how, and the settings can leave it out. The addresses that it shows are examples
    or what is being asked, so they are not to be opened."""

    links = False

    def __init__(
        self,
        title,
        lines,
        buttons,
        field=None,
        value="",
        validate=None,
        hint="",
        esc=None,
        enter_button=0,
        initial_focus=None,
        shortcuts=None,
    ):
        super().__init__()
        self.title = title
        lines = [(x, "normal") if isinstance(x, str) else x for x in lines]
        self.lines = [line for line in lines if line[1] != "hint" or preferences.get("hints")]
        while self.lines and not self.lines[-1][0]:
            self.lines.pop()  # what was between the text and a hint that is not there
        self.buttons = [b if isinstance(b, Button) else Button(*b) for b in buttons]
        self.field = TextField(value, placeholder=field) if field is not None else None
        self.validate = validate
        self.hint = hint
        self.esc = esc
        self.enter_button = enter_button
        self.shortcuts = shortcuts or {}
        self.warning = ""
        self.order = (["field"] if self.field else []) + list(range(len(self.buttons)))
        self.focus = initial_focus if initial_focus is not None else ("field" if self.field else enter_button)
        self.hover = None

    def signature(self):
        return "dialog", self.title, *(text for text, _ in self.lines)

    # --- what the loop asks about the keyboard ---

    def typing(self):
        return self.focus == "field"

    def lets_go(self):
        return not self.typing()

    def moves(self, key):
        return key.name in (("up", "down", "tab") if self.typing() else MOVES)

    def wakes(self, key):
        return self.mouse_mode and self.hover is None and not self.typing() and (self.moves(key) or key.name == "enter")

    def lit(self, key):
        """True if `key` ("field" or a button index) is drawn highlighted. The box stays white while it has the
        focus; a button is lit under the mouse (or with the keyboard focus when the mouse is not used)."""
        if key == "field" and self.focus == "field":
            return True
        return self.hover == key if self.mouse_mode else self.focus == key

    def leave(self):
        if self.esc is not None:
            self.finish((self.esc, None))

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
        if self.field and (key.is_ctrl("v") or (key.shift and key.name == "insert")):
            self.focus = "field"
            self.field.key(key)
            return
        if key.name == "esc":
            self.leave()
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
        self._key_on_buttons(key)

    def _key_on_buttons(self, key):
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
        zone = frame.zones.get("field")
        column = mouse.x - zone[1] - 1 if zone else 0
        if self.field and self.field.dragging and mouse.kind in ("drag", "release", "move"):
            self.field.mouse(mouse.kind, column)
            self.hover = "field"
            return
        target = frame.zone_at(line, mouse.x)
        self.hover = target[1] if isinstance(target, tuple) else target
        if mouse.kind != "press":
            return
        if target is None:
            self.focus = self.enter_button if self.buttons else None
            if self.field:
                self.field.anchor = None
        elif target == "field":
            self.focus = "field"
            self.field.mouse("press", column, mouse.double, self.now())
        else:
            self.activate(self.hover)

    # --- drawing ---

    def render(self, columns, rows):
        usable = max(16, columns - 1)
        labels = [button.label for button in self.buttons]
        card = min(usable, max(CARD, min(buttons.size(labels) + 6, WIDEST)))
        left, room = (usable - card) // 2, card - 6  # inside: a border and two spaces on each side
        above, below, zones, cuts, cursor = [], [], {}, {}, None  # above: what scrolls; below: what is always in view
        for text, kind in self.lines:
            if text.startswith("   "):  # a name of a list of files
                part, was_cut = self.fitted(len(above), text, room)
                parts = [part]
                if was_cut:
                    cuts[len(above)] = (len(above), 0, room)
            else:
                parts = split_rows_by_words(text, room) if "\033" in text else wrap_words(text, room)
            above += [style.styled(kind, part) for part in parts]
        if self.field:
            drawn, column = self.field.render(room, focused=self.focus == "field", highlighted=self.lit("field"))
            below.append("")
            zones["field"] = (len(below), 0, room)
            cursor = (len(below), column) if column is not None else None
            said = (
                [style.red(part) for part in wrap_words(self.warning, room)[:2]]
                if self.warning
                else [self.field.message]
                if self.field.message
                else []
            )
            below += [drawn, *said, *[""] * (2 - len(said))]  # always two rows, so nothing jumps
        else:
            below.append("")
        lit = next((i for i in range(len(labels)) if self.lit(i)), -1)
        boxes, places = buttons.draw(labels, lit, room)
        zones |= {("b", i): (len(below) + row, start, end) for i, (row, start, end) in enumerate(places)}
        below += boxes
        if self.hint:
            below += ["", style.gray(cut(self.hint, room))]
        body = [
            cards.top(card, self.title, active=True),
            *(cards.inside(f" {line}", card, active=True) for line in ["", *above, *below, ""]),
            cards.bottom(card, active=True),
        ]
        top = max(0, (rows - len(body)) // 2)
        first_below = top + 2 + len(above)
        margin = " " * left

        def placed(zones, first):
            return {key: (first + row, left + 3 + a, left + 3 + b) for key, (row, a, b) in zones.items()}

        zones = placed(zones, first_below)
        if cursor:
            cursor = first_below + cursor[0], left + 3 + cursor[1]
        return Frame(
            [""] * top + [margin + line for line in body],
            zones,
            cursor=cursor,
            focus=zones.get("field" if self.focus == "field" else ("b", self.focus), (None,))[0],
            footer=len(below) + 2,
            cuts=placed(cuts, top + 2),
            edge=left + card - 1,
        )
