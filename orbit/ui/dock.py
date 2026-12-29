"""What goes on in the background, at the right of the top of every screen: how many programs are running and, in red,
how many failed. With the mouse on it, or with F2, a panel comes down with each one, how long it has been running and
what can be done with it. No screen knows about it: the loop draws it over them and gives it its part of the mouse."""

from orbit.i18n import t
from orbit.ui import cards, style
from orbit.ui.text import cut, pad, width

WIDEST = 58
EACH = 0.5  # seconds between two looks at how they go
KEY = "f2"


class Dock:
    """source: who knows about the programs. `items()` gives [(what tells it apart, its name, what it is, for how long,
    whether it is running, [(action, name of its button)])], and `act(which, action)` does one of them (None: a click on
    its name)."""

    def __init__(self, source):
        self.source = source
        self.items, self.looked_at = [], None
        self.opened, self.by_key = False, False
        self.chosen, self.hover = 0, None  # the button with the keyboard, and what is under the mouse
        self.places, self.area = {}, None  # {(number of the item, action): (row, start, end)}, and all that it takes

    # --- what there is ---

    def look(self, now):
        if self.looked_at is None or now - self.looked_at >= EACH:
            self.looked_at, self.items = now, self.source.items()
            if not self.items:
                self.close()

    def wake(self, now):
        """When to look again, or None if there is nothing going on."""
        return now + EACH if self.items else None

    def close(self):
        self.opened = self.by_key = False
        self.hover = None

    def _buttons(self):
        return [(number, action) for number, item in enumerate(self.items) for action, _ in item[-1]]

    # --- the mouse and the keyboard ---

    def covers(self, place):
        if place is None or self.area is None:
            return False
        x, y = place
        return any(top <= y <= bottom and left <= x < right for top, bottom, left, right in self.area)

    def takes(self, mouse):
        """True if the event was for something of here."""
        on = self.covers((mouse.x, mouse.y)) and mouse.kind != "drag"
        if not on:
            if self.opened and (not self.by_key or mouse.kind == "press"):
                self.close()
            return False
        self.opened, self.by_key = True, False
        self.hover = next(
            (key for key, (row, start, end) in self.places.items() if row == mouse.y and start <= mouse.x < end), None
        )
        if mouse.kind == "press" and self.hover is not None:
            self._do(*self.hover)
        return True

    def key(self, key):
        """True if a key was for it."""
        if key.name == KEY and self.items:
            self.opened = self.by_key = not self.opened
            self.chosen = 0
            return True
        if not self.by_key:
            return False
        buttons = self._buttons()
        if key.name == "esc":
            self.close()
        elif key.name in ("up", "left", "down", "right", "tab") and buttons:
            self.chosen = (self.chosen + (-1 if key.name in ("up", "left") else 1)) % len(buttons)
        elif key.name == "enter" and buttons:
            self._do(*buttons[min(self.chosen, len(buttons) - 1)])
        return True

    def shape(self):
        return "pointer" if self.hover is not None or not self.opened else "default"

    def _do(self, number, action):
        which = self.items[number][0]
        self.looked_at = None
        if action in (None, "again"):  # another screen comes
            self.close()
        self.source.act(which, action)

    # --- drawing ---

    def draw(self, rows, columns, tall):
        """Over the rows of a window of `columns` × `tall`."""
        self.places, self.area = {}, None
        if not self.items or columns < 30:
            return
        rows += [""] * (tall - len(rows))
        running = sum(1 for item in self.items if item[4])
        failed = len(self.items) - running
        parts = [style.green(f"● {running}")] if running else []
        parts += [style.red(f"✘ {failed}")] if failed else []
        handle = style.box(" ".join(parts), False, lit=self.opened)
        end = columns - 1
        start = end - width(handle)
        rows[0] = style.over(pad(rows[0], columns), start, handle)
        self.area = [(0, 0, start, end)]
        if self.opened:
            self._panel(rows, end)

    def _panel(self, rows, end):
        wide = min(WIDEST, end - 2)
        left, room = end - wide, wide - cards.EDGES
        buttons, lit = self._buttons(), self.hover
        if self.by_key:
            lit = buttons[min(self.chosen, len(buttons) - 1)] if buttons else None
        lines = []
        for number, (_, name, about, time, running, actions) in enumerate(self.items):
            row = len(lines) + 2  # under the button that opens it and the edge of the card
            sign = style.green("●") if running else style.red("✘")
            on_name = lit == (number, None)
            name = cut(name, room - width(time) - 5)
            shown = style.lit_text(name) + style.RESET if on_name and style.enabled() else name
            lines.append(pad(f"{sign} {shown}", room - width(time)) + style.gray(time))
            self.places[number, None] = row, left + 2, left + 4 + width(name)
            drawn, size = [], 0
            for action, label in actions:
                drawn.append(style.box(label, False, lit=lit == (number, action)))
                size += width(label) + 5
            about = cut(about, room - size - 3)
            lines.append(pad("  " + (style.gray(about) if running else style.red(about)), room - size + 1))
            place = left + 2 + room - size + 1
            for (action, label), box in zip(actions, drawn, strict=True):
                lines[-1] += box + " "
                self.places[number, action] = row + 1, place, place + width(label) + 4
                place += width(label) + 5
        lines = lines[: max(0, len(rows) - 3) // 2 * 2]
        card = cards.card(lines, wide, t("run.dock_title"), active=True)
        for number, line in enumerate(card, 1):
            if number < len(rows):
                rows[number] = style.over(pad(rows[number], end), left, line)
        self.area.append((1, len(card), left, end))
