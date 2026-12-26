"""How the first screen is laid out: what goes where in a window of any size.

There are two cards. The first one has the projects and, unfolding from them, the properties of the marked one; the
second, what else can be done: beside them in a wide window and under them in a narrow one. A project takes two rows
while they fit (what it is called and how it is; what it is made with and the last thing that was done), and one if
there are many. The logo is as big as the window allows. Everything is centered, and nothing is drawn outside of the
window: the list has its own scroll, so with forty projects the options are in sight."""

from orbit import __version__, home
from orbit.i18n import about, t
from orbit.project.status import ago
from orbit.ui import cards, logo, panel, style
from orbit.ui.screen import Frame
from orbit.ui.text import cut, pad, tail, width, wrap_words

WIDEST = 132
SIDE_BY_SIDE = 84  # width from which the options go beside the projects
OPTIONS_ROOM = 33
FEW = 8  # projects that are in view, if there are as many, before giving the room to the logo
AIRY = 4  # up to how many have a blank row between them
SPARK = 12  # width of the bars of the last weeks
SAYS_LEAST = 24  # columns for how a project is, as few as possible, when something goes at the end of its rows
# How the projects are listed: (rows of each one, rows between them)
WAYS = ((2, 1), (2, 0), (1, 0))


class Look:
    """One drawing. `zones` says what can be clicked."""

    def __init__(self, screen, columns, rows):
        self.screen, self.rows = screen, rows
        usable = max(20, columns - 1)
        self.wide = min(WIDEST, usable - 2) if usable > 40 else usable
        self.left = (usable - self.wide) // 2
        self.zones = {}
        self.lit = screen.lit()
        self.shown, self.current = screen.shown(), screen.current()
        self.count = len(screen.projects)
        self.digits = len(str(self.count + len(home.OPTIONS)))

    # --- the whole screen ---

    def frame(self):
        keys = style.key_rows(t("list.help_bar_removing" if self.screen.removing else "list.help_bar"), self.wide)
        room = self.rows - len(keys) - 2  # what is said and the box to type go over the keys
        beside = self.wide >= SIDE_BY_SIDE
        self.screen.grid = 1 if beside else self._grid()
        brand = self._brand(max(room - self._needs(beside), 2 if room > 12 else 0))
        room -= len(brand)
        body = self._beside(room) if beside else self._stacked(room)
        drawn, column = self.screen.field.render(self.wide)
        lines = [*brand, *body, self._said(), drawn, *keys]
        top = max(0, (self.rows - len(lines)) // 2)
        margin, down = " " * self.left, top + len(brand)
        zones = {k: (r + down, a + self.left, b + self.left) for k, (r, a, b) in self.zones.items()}
        typed_at = top + len(lines) - len(keys) - 1
        zones["input"] = (typed_at, self.left + 1, self.left + self.wide - 1)
        return Frame(
            [""] * top + [margin + line if line else "" for line in lines],
            zones,
            cursor=(typed_at, self.left + column),
            focus=zones.get(self.lit, (None,))[0],
            footer=len(keys),
        )

    def _needs(self, beside):
        """Rows that the cards need so that everything important is in view."""
        properties = len(self._properties(self.wide)) + 1 if self.count else 0
        some = min(max(self.count, 1), FEW) + 2 + properties
        if beside:
            return max(len(home.OPTIONS) + 2, some)
        return some + self._option_rows() + 2

    def _brand(self, spare):
        """The biggest logo for which there is room, and the version."""
        clock = self.screen.logo
        clock.shown = False
        version = style.gray(f"v{__version__}")
        for size, needs in (("big", 11), ("small", 8), ("small", 6)):
            if spare >= needs and self.wide > logo.columns(size):
                clock.shown = True
                rows = [cards.centered(row, self.wide) for row in logo.rows(size, clock.moment(self.screen.now()))]
                return [*rows, *(["", cards.centered(version, self.wide), ""] if needs != 6 else [""])]
        name = style.bold(style.cyan("Orbit")) + (style.RESET if style.enabled() else "")
        line = cards.centered(f"{name}  {version}", self.wide)
        return [line, ""] if spare >= 2 else [line] if spare >= 1 else []

    def _said(self):
        """The row over the box: a mistake, what choosing a project does now, or what the marked option is for."""
        screen = self.screen
        line = ""
        if screen.field.message:
            line = screen.field.message
        elif screen.message:
            line = style.red(screen.message)
        elif self.count and self.current is None:
            line = style.red(t("menu.no_matches", query=screen.field.text))
        elif screen.removing:
            line = style.yellow(t("list.remove_mode"))
        elif screen.notice:
            line = style.green("✓ " + screen.notice)
        elif self.lit[0] == "option":
            line = style.gray(about(f"home:{home.OPTIONS[self.lit[1]]}"))
        return " " + cut(line, self.wide - 1) if line else ""

    # --- projects and options, side by side ---

    def _beside(self, room):
        list_room = self.wide - OPTIONS_ROOM - cards.GAP
        least = len(home.OPTIONS) + 2
        listed = self._projects_card(list_room, max(3, room), least)
        start = list_room + cards.GAP
        for position in range(len(home.OPTIONS)):
            self.zones["option", position] = (1 + position, start, start + OPTIONS_ROOM)
        options = self._options_card(OPTIONS_ROOM, 1, len(listed))
        return cards.beside((listed, list_room), (options, OPTIONS_ROOM))

    # --- the options under the projects ---

    def _grid(self):
        """How many options fit in a row."""
        longest = max(width(t(f"list.{name}")) for name in home.OPTIONS) + self.digits + 3
        return max(1, min(3, (self.wide - cards.EDGES + 1) // (longest + 1)))

    def _option_rows(self):
        return -(-len(home.OPTIONS) // self.screen.grid)

    def _stacked(self, room):
        across = self.screen.grid
        options = self._options_card(self.wide, across)
        listed = self._projects_card(self.wide, max(3, room - len(options)))
        cell = (self.wide - cards.EDGES + 1) // across
        for position in range(len(home.OPTIONS)):
            start = 1 + position % across * cell
            end = start + cell if across > 1 else self.wide - 1
            self.zones["option", position] = (len(listed) + 1 + position // across, start, end)
        if across == 1:
            self.screen.grid = 2  # one column, but under the list: up and down go from one to the other
        return listed + options

    def _options_card(self, columns, across, height=0):
        """The options, `across` in each row."""
        active = self.lit[0] == "option"
        texts = [self._option(position, name) for position, name in enumerate(home.OPTIONS)]
        if across == 1:
            body = [
                (cards.marked if self.lit == ("option", position) else cards.inside)(" " + text, columns, active)
                for position, text in enumerate(texts)
            ]
        else:
            cell, edge, body = (columns - cards.EDGES + 1) // across, cards.edge("│", active), []
            for first in range(0, len(texts), across):
                row = ""
                for position in range(first, min(first + across, len(texts))):
                    chosen = self.lit == ("option", position)
                    row += style.mark(texts[position], cell - 1) if chosen else pad(" " + texts[position], cell - 1)
                    row += " "
                body.append(edge + pad(row, columns - 2) + edge)
        body += [cards.inside("", columns, active)] * (height - 2 - len(body))
        return [cards.top(columns, t("list.options"), active=active), *body, cards.bottom(columns, active=active)]

    def _option(self, position, name):
        """Its number, that goes on after the ones of the projects, and what it does."""
        on = name == "take_out" and self.screen.removing
        label = style.red(t("list.stop_removing")) if on else t(f"list.{name}")
        return f"{style.yellow(str(self.count + position + 1).rjust(self.digits))}  {label}"

    # --- the projects ---

    def _projects_card(self, columns, most, least=0):
        """The list and, under it in the same card, the properties of the marked project. `most`, `least`: its rows."""
        screen, danger = self.screen, self.screen.removing
        active = danger or self.lit[0] == "project"
        if not self.count:
            lines = self._welcome(columns - cards.EDGES)[: most - 2]
            return cards.card(lines, columns, t("list.welcome_title"), height=max(least, len(lines) + 2))
        spare = least - 2 - self._list_rows(WAYS[0]) - 1  # rows of the options that the list does not need
        under = self._properties(columns, 3 if spare >= 3 else 1)
        if most - 2 - len(under) - 1 < min(3, self.count):
            under = []
        room = most - 2 - (len(under) + 1 if under else 0)
        ways = [way for way in WAYS if not way[1] or self.count <= AIRY]
        tall, gap = next((way for way in ways if self._list_rows(way) <= room), WAYS[-1])
        inner = max(1, min(room, max(self._list_rows((tall, gap)), least - 2 - (len(under) + 1 if under else 0))))
        body = self._list(inner, tall, gap, columns, active, danger)
        title = t("list.take_out" if danger else "list.your_projects")
        lines = [cards.top(columns, title, self._totals(columns), active, danger), *body]
        if under:
            self.zones["properties", None] = (len(lines), columns // 2, columns)
            lines.append(cards.divider(columns, t("panel.properties"), panel.toggle(screen.unfolded), active, danger))
            lines += [cards.inside(" " + row, columns, active, danger) for row in under]
        return [*lines, cards.bottom(columns, active=active, danger=danger)]

    def _list_rows(self, way):
        return self.count * sum(way) - way[1]

    def _list(self, inner, tall, gap, columns, active, danger):
        """The rows of the list in view, always with the marked project in it."""
        screen, each = self.screen, tall + gap
        fits = max(1, (inner + gap) // each)
        screen.page = max(1, fits - 1)
        if screen.follow:
            screen.top = max(screen.focus - fits + 1, min(screen.top, screen.focus))
        screen.top = max(0, min(screen.top, len(self.shown) - fits))
        bar = cards.thumb(len(self.shown), fits, screen.top)
        sizes = self._sizes(columns - cards.EDGES, tall)
        body = []
        for position in range(screen.top, min(len(self.shown), screen.top + fits)):
            chosen = self.lit == ("project", position)
            on_bar = bar is not None and bar[0] <= position - screen.top <= bar[1]
            for part, text in enumerate(self._rows(*self.shown[position], sizes, tall)):
                self.zones[("project", position, part) if part else ("project", position)] = (1 + len(body), 0, columns)
                body.append((cards.marked if chosen else cards.inside)(text, columns, active, danger, on_bar))
            body += [cards.inside("", columns, active, danger)] * gap
        blank = cards.inside("", columns, active, danger)
        return (body + [blank] * inner)[:inner]

    def _sizes(self, room, tall):
        """(width of the name, of how it is, and {what else fits: its width})."""
        room -= self.digits + 6  # the number, the star and what separates them
        states = [s for _, p in self.shown if (s := home.known(p))]
        names = max([10, *(width(p["name"]) for _, p in self.shown)])
        if tall == 2:
            names = max([names, *(width(panel.made_with(s)) for s in states)])
            name = min(names, 34, max(12, room // 2))
            end = SPARK if room - name - 3 - SAYS_LEAST >= SPARK + 3 else 0
            return name, room - name - 3 - (end + 3 if end else 0), {"end": end}
        state = max([8, *(width(panel.brief(s)) for s in states)])
        branch = min(18, max([4, *(width(s.branch) for s in states)]))
        name = min(names, 30, max(8, room - state - 2))
        room -= name + 2 + state
        fits = {}
        for key, size in (("tech", 10), ("when", 12), ("branch", branch), ("activity", SPARK)):
            if room >= size + 2:
                fits[key] = size
                room -= size + 2
        return name + min(room, max(0, names - name)), state, fits

    def _rows(self, number, project, sizes, tall):
        """A project, in one row or in two."""
        name_room, state_room, fits = sizes
        status = home.known(project)
        lost = status and not status.exists
        star = style.yellow("★") if project["favorite"] else " "
        name = cut(project["name"], name_room)
        name = style.red(name) if self.screen.removing or lost else name
        lead = f" {style.yellow(str(number).rjust(self.digits))}  {star} "
        if tall == 1:
            return [lead + pad(name, name_room) + "  " + self._in_one(status, state_room, fits)]
        name = (style.bold(name) + style.RESET) if style.enabled() else name
        above, below = f"{lead}{pad(name, name_room)}   ", " " * (self.digits + 5)
        if status is None:
            return [above + style.gray("…"), ""]
        if lost:
            where = style.gray(tail(project["folder"], name_room + state_room))
            return [above + style.red(t("list.missing")), below + where]
        below += pad(cut(panel.made_with(status), name_room), name_room) + "   "
        if not status.has_git:
            return [above + style.gray(t("main.no_git")), below]
        when = ago(status.commit_time) if status.commit_time else ""
        said = panel.how(status, state_room)
        if fits["end"]:
            last = cut(status.subject, state_room)
            return [
                f"{above}{pad(said, state_room)}   {home.spark(status.activity)}",
                f"{below}{pad(last, state_room)}   {style.gray(when.rjust(fits['end']))}",
            ]
        subject = cut(status.subject, max(0, state_room - width(when) - 2))
        return [above + said, f"{below}{subject}  {style.gray(when)}"]

    @staticmethod
    def _in_one(status, state_room, fits):
        if status is None:
            return style.gray("…")
        if not status.exists:
            return style.red(t("list.missing"))
        cells = []
        if "tech" in fits:
            tech = status.stack
            cells.append(pad(style.color(tech.color, cut(tech.name, 10)) if tech else "", 10))
        if "branch" in fits:
            cells.append(pad(style.gray(cut(status.branch, fits["branch"])), fits["branch"]))
        cells.append(pad(panel.brief(status), state_room))
        if "when" in fits:
            cells.append(pad(style.gray(cut(ago(status.commit_time), 12) if status.commit_time else ""), 12))
        if "activity" in fits:
            cells.append(home.spark(status.activity) if status.has_git else "")
        return "  ".join(cells)

    def _properties(self, columns, rows=1):
        """How the marked project is, in `rows` or, unfolded, in seven: the same for all of them, so nothing jumps when
        going from one to the next."""
        project, room = self.current, columns - cards.EDGES - 1
        status = home.known(project) if project is not None else None
        tall = 7 if self.screen.unfolded else rows
        if status is None:
            said = [style.gray("…")] if project is not None else []
        elif self.screen.unfolded and status.exists:
            said = panel.everything(status, project["folder"], room)
        else:
            said = panel.usual(status, project["folder"], room, tall)
        return said + [""] * (tall - len(said))

    def _welcome(self, room):
        lines = [style.bold(style.cyan(t("list.welcome"))) + (style.RESET if style.enabled() else ""), ""]
        for key in ("list.welcome_1", "list.welcome_2"):
            lines += [*wrap_words(t(key), room), ""]
        return lines + [style.gray(part) for part in wrap_words(t("list.welcome_knows"), room)]

    def _totals(self, columns):
        """Beside the title: how many projects there are and how many need something, as much as fits."""
        states = [s for p in self.screen.projects if (s := home.known(p)) and s.exists]
        parts = [style.gray(t("list.projects", n=self.count))]
        for key, paint, n in (
            ("list.with_changes", style.yellow, sum(1 for s in states if s.changes)),
            ("list.to_upload", style.cyan, sum(1 for s in states if s.ahead)),
        ):
            if n:
                parts.append(paint(t(key, n=n)))
        between = style.gray(" · ")
        while len(parts) > 1 and width(between.join(parts)) > columns // 2:
            parts.pop()
        return between.join(parts)


def draw(screen, columns, rows):
    return Look(screen, columns, rows).frame()
