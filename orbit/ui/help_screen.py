"""The help (F1): the keys of the screen that is open and then every other one, in a card for each kind of thing one
wants to do."""

import re

from orbit.i18n import raw, t
from orbit.ui import buttons, cards, style
from orbit.ui.menu_look import block_of
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import cut, pad, width

TWO_COLUMNS = 92  # width from which the cards go side by side
WIDEST = 124


class HelpScreen(Screen):
    """`keys`: the ones of the screen that was open, «[Enter] open  [Esc] back»."""

    keys_help = None

    def __init__(self, keys=""):
        super().__init__()
        self.groups = [(group["title"], group["keys"]) for group in raw("help.groups")]
        if own := re.findall(r"\[([^]]+)\] (.+?)(?=\s{2,}\[|$)", keys):
            self.groups.insert(0, (t("help.this_screen"), own))
        self.lit = True

    def on_key(self, key):
        super().on_key(key)
        if key.name in ("esc", "enter", "f1"):
            self.finish()

    def on_mouse(self, mouse, line, frame):
        self.lit = hit(frame.zones, line, mouse.x) == "back"
        if self.lit and mouse.kind == "press":
            self.finish()

    def render(self, columns, rows):
        left, wide = block_of(columns, WIDEST)
        head = [style.head(t("help.title")).line(wide), *([""] if rows > 22 else [])]
        body = self._cards(wide)
        back, places = buttons.draw([t("common.back")], 0 if self.lit else -1, wide)
        lines = [*head, *body, "", *back]
        top = max(0, (rows - len(lines)) // 2)
        frame = Frame(
            [""] * top + [" " * left + line for line in lines],
            {"back": (top + len(lines) - 1, left + places[0][1], left + places[0][2])},
            header=0 if top else len(head),
            footer=2,
        )
        frame.more = (top + len(lines) - 1, left + wide)
        return frame

    def _cards(self, wide):
        """In a wide window in two columns, each card in the one that is shorter so far."""
        if wide < TWO_COLUMNS:
            return [row for group in self.groups for row in self._card(*group, wide)]
        half = (wide - cards.GAP) // 2
        columns = [], []
        for title, keys in self.groups:
            min(columns, key=len).extend(self._card(title, keys, half))
        return cards.beside(*((rows, half) for rows in columns))

    @staticmethod
    def _card(title, keys, columns):
        """«  Ctrl+K   search everything»: each key as a small button, all of them in a column."""
        names = max(width(key) for key, _ in keys) + 2
        rows = [f"{pad(style.chip(key), names)}  {cut(what, columns - cards.EDGES - names - 2)}" for key, what in keys]
        return cards.card(rows, columns, title)
