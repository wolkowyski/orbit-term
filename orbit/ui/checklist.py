"""A menu to mark several things: Space (or a click) marks one, a button all of them, and Enter goes on."""

from orbit.i18n import t
from orbit.ui import buttons, style
from orbit.ui.menu_screen import Entry, MenuScreen, back

GO, ALL = "@go", "@all"


class Checklist(MenuScreen):
    """Returns the positions of what is marked, or None if the user went back.

    things: (text, what to say beside it) of each one.  go: function (how many are marked) -> text of the button."""

    def __init__(self, things, go, marked=None, header=(), **options):
        self.things, self.go = list(things), go
        self.marked = set(range(len(self.things)) if marked is None else marked)
        super().__init__(self._rows(), header=header, keys_help=t("menu.help_bar_checklist"), focus="#0", **options)

    def _all_marked(self):
        return len(self.marked) == len(self.things)

    def _rows(self):
        rows = []
        for position, (label, extra) in enumerate(self.things):
            on = position in self.marked
            rows.append(Entry(key=f"#{position}", sign="■" if on else "□", label=label, extra=extra, gray=not on))
        every, none, total = t("menu.mark_all"), t("menu.unmark_all"), len(self.things)
        label = buttons.steady(none if self._all_marked() else every, every, none)
        every = Entry(key=ALL, label=label, foot=True)
        label = buttons.steady(self.go(len(self.marked)), self.go(1), self.go(total))
        go = Entry(key=GO, label=label, off=not self.marked, about=t("menu.nothing_marked"), foot=True)
        return [*rows, go, every, back(t("common.cancel"))]

    def wakes(self, key):
        unseen = self.mouse_mode and self.lit() is None and self.aimed() is None
        return super().wakes(key) or (key.is_char() and key.char == " " and unseen)

    def on_key(self, key):
        on_a_thing = (self.focused() or "").startswith("#")
        if key.is_char() and key.char == " " and on_a_thing:
            self.choose(self.focused())
        elif key.is_ctrl("a") and not self.field.text:
            self.choose(ALL)
        elif key.name == "enter" and on_a_thing and not self.field.text:
            self.choose(GO)
        else:
            super().on_key(key)

    def choose(self, key):
        if key == "0":
            self.finish(None)
        elif key == ALL:
            self.marked = set() if self._all_marked() else set(range(len(self.things)))
            self.entries = self._rows()
        elif key != GO:
            self.marked ^= {int(key[1:])}
            self.entries = self._rows()
        elif self.marked:
            self.finish(sorted(self.marked))
        else:
            self.message = t("menu.nothing_marked")


def plain(session, checklist):
    """Without a full screen: the numbers are typed."""
    for number, (label, extra) in enumerate(checklist.things, 1):
        session._print(f"  {style.cyan(str(number).rjust(3))}  {label}  {extra}")
    answer = session._input(t("menu.which_ones")).replace(",", " ").split()
    if not answer:
        return sorted(checklist.marked) or None
    return sorted({int(a) - 1 for a in answer if a.isdigit() and 0 < int(a) <= len(checklist.things)}) or None
