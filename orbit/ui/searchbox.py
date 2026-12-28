"""The box to look for something, under every list, and what goes with it: the help (F1), at the end of its edge. It is
always ready, so one only has to type. It lights up when it is being used: when something is typed or with a click on
it. A click on any other place lets it go."""

from orbit.ui import cards, style
from orbit.ui.pointer import HELP
from orbit.ui.text import width
from orbit.ui.textfield import TextField

SIGN = "›"
FRAMED = 3  # rows with its frame


class SearchBox(TextField):
    def __init__(self, placeholder):
        super().__init__(placeholder=placeholder, max_length=80)
        self.used = False

    def lit(self):
        return self.used or bool(self.text)

    def set(self, value):
        super().set(value)
        self.used = False

    def takes(self, mouse, zone, here):
        """Whether a mouse event was for the box. zone: where it is.  here: the mouse is on it."""
        if mouse.kind == "press":
            self.used = here
            if not here:
                self.anchor = None
        elif not self.dragging:
            return False
        return (here or self.dragging) and self.mouse(mouse.kind, mouse.x - zone[1], mouse.double)

    def draw(self, columns, framed=True):
        """(rows, zones, cursor or None), in three rows with its frame or, in a low window, in one."""
        lit, helps = self.lit(), style.help_line()
        if not framed:
            room = columns - width(helps) - 3
            drawn, cursor = self.render(room, focused=lit)
            zones = {"input": (0, 1, room - 1), HELP: (0, columns - width(helps), columns)}
            return [f"{drawn}   {helps}"], zones, (0, cursor) if lit else None
        room = columns - cards.EDGES - 2
        text = f"{style.cyan(SIGN) if lit else style.gray(SIGN)} {self.line(room)}"
        rows = [cards.top(columns, active=lit), cards.inside(text, columns, lit), cards.bottom(columns, helps, lit)]
        zones = {"input": (1, 4, 4 + room), HELP: (2, columns - 3 - width(helps), columns - 3)}
        return rows, zones, (1, 4 + self.cursor_column()) if lit else None
