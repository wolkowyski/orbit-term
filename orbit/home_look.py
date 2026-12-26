"""How the first screen is laid out: what goes where in a window of any size.

On top the projects and, beside them, how the marked one is; under both, what else can be done, in three cards that are
always in the same place. In a narrow window how it is goes under the list, in as many rows as there are. The list is as
tall as what is beside it, and more only if it has more projects: with one of them it does not take the window. A
project takes two rows if there are few and one if there are many. The logo is as big as the window allows. Everything
is centered, and nothing is drawn outside of the window: the list has its own scroll."""

from orbit import __version__, home
from orbit.i18n import about, t
from orbit.project.status import ago
from orbit.ui import cards, logo, panel, style
from orbit.ui.screen import Frame
from orbit.ui.text import cut, pad, tail, width, wrap_words

WIDEST = 132
SIDE_FROM = 94  # width from which how the marked project is goes beside the list
FACTS = 8  # rows of everything that is known of a project
FEW = 8  # projects that are in view, if there are as many, before giving the room to the logo
SPARK = 12  # width of the bars of the last weeks
SAYS_LEAST = 14  # columns for how a project is, as few as possible, when something goes at the end of its rows
LOGOS = (("big", 11), ("small", 8), ("small", 6))  # each size and the rows it needs, with the version and some air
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
        self.digits = len(str(self.count))
        self.beside = self.count > 0 and self.wide >= SIDE_FROM

    # --- the whole screen ---

    def frame(self):
        keys = [style.help_line()]
        options, places = self._options()
        room = self.rows - len(keys) - 2 - len(options)  # what is said and the box to type go over the keys
        brand = self._brand(max(room - self._needs(), 2 if room > 9 else 0))
        room -= len(brand)
        body = self._projects_and_facts(room) if self.beside else self._projects_card(self.wide, max(3, room))
        drawn, column = self.screen.field.render(self.wide)
        lines = [*brand, *body, *options, self._said(), drawn, *keys]
        top = max(0, (self.rows - len(lines)) // 2)
        margin, down = " " * self.left, top + len(brand)
        zones = {k: (r + down, a + self.left, b + self.left) for k, (r, a, b) in self.zones.items()}
        down += len(body)
        self.screen.places = {i: (r + down, a + self.left, b + self.left) for i, (r, a, b) in places.items()}
        zones |= {("option", i): place for i, place in self.screen.places.items()}
        typed_at = top + len(lines) - len(keys) - 1
        zones["input"] = (typed_at, self.left + 1, self.left + self.wide - 1)
        return Frame(
            [""] * top + [margin + line if line else "" for line in lines],
            zones,
            cursor=(typed_at, self.left + column),
            focus=zones.get(self.lit, (None,))[0],
            footer=len(keys),
        )

    def _needs(self):
        """Rows that the projects need so that everything important is in view."""
        listed = min(max(self.count, 1), FEW) + 2
        if not self.count:
            return min(len(self._welcome(self.wide - cards.EDGES)), FACTS + 3) + 2
        return max(listed, FACTS + 2) if self.beside else listed + 2

    def _brand(self, spare):
        """The biggest logo for which there is room, and the version."""
        clock = self.screen.logo
        clock.shown = False
        version = style.gray(f"v{__version__}")
        for size, needs in LOGOS:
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
        elif self.count and self.current is None and screen.option is None:
            line = style.red(t("menu.no_matches", query=screen.field.text))
        elif screen.removing:
            line = style.yellow(t("list.remove_mode"))
        elif screen.notice:
            line = style.green("✓ " + screen.notice)
        elif self.lit[0] == "option":
            line = style.gray(about(f"home:{home.OPTIONS[self.lit[1]]}"))
        return " " + cut(line, self.wide - 1) if line else ""

    # --- what else can be done ---

    def _options(self):
        """(rows, {position: place}): a card for each group, side by side, or one with all of them if they do not
        fit."""
        groups, first = [], 0
        for title, names in home.GROUPS:
            groups.append((t(title), range(first, first + len(names))))
            first += len(names)
        room = self.wide - cards.GAP * (len(groups) - 1)
        needs = [
            max(width(title) + 7, *(width(self._name(i)) + cards.EDGES + 1 for i in some)) for title, some in groups
        ]
        if wides := cards.shared(needs, room):
            return self._cards(groups, wides)
        longest = max(width(self._name(i)) for i in range(first))
        across = max(1, (self.wide - cards.EDGES + 1) // (longest + 3))
        return self._one_card(range(first), min(across, 3))

    def _cards(self, groups, wides):
        places, blocks, start = {}, [], 0
        for (title, positions), wide in zip(groups, wides, strict=True):
            active = self.lit[0] == "option" and self.lit[1] in positions
            rows = [cards.top(wide, title, active=active)]
            for position in positions:
                places[position] = (len(rows), start, start + wide)
                draw = cards.marked if self.lit == ("option", position) else cards.inside
                rows.append(draw(" " + self._name(position), wide, active))
            blocks.append(([*rows, cards.bottom(wide, active=active)], wide))
            start += wide + cards.GAP
        return cards.beside(*blocks), places

    def _one_card(self, positions, across):
        active, places = self.lit[0] == "option", {}
        cell, side = (self.wide - cards.EDGES + 1) // across, cards.edge("│", active)
        rows = [cards.top(self.wide, t("list.options"), active=active)]
        for first in positions[::across]:
            row = ""
            for column, position in enumerate(positions[first : first + across]):
                start = 1 + column * cell
                places[position] = (len(rows), start, start + cell if across > 1 else self.wide - 1)
                name, chosen = " " + self._name(position), self.lit == ("option", position)
                row += (style.mark(name, cell - 1) if chosen else pad(" " + name, cell - 1)) + " "
            rows.append(side + pad(row, self.wide - 2) + side)
        return [*rows, cards.bottom(self.wide, active=active)], places

    def _name(self, position):
        name = home.OPTIONS[position]
        on = name == "take_out" and self.screen.removing
        return style.red(t("list.stop_removing")) if on else t(f"list.{name}")

    # --- the projects ---

    def _projects_and_facts(self, room):
        """The list and, beside it, a card as tall with how the marked project is. A click on it opens the project."""
        listed = int(self.wide * 0.52)
        rest = self.wide - listed - cards.GAP
        rows = self._projects_card(listed, max(3, room), FACTS + 2)
        if self.current is not None:
            for row in range(len(rows)):
                self.zones["project", self.screen.focus, "facts", row] = (row, listed + cards.GAP, self.wide)
        return cards.beside((rows, listed), (self._facts_card(rest, len(rows)), rest))

    def _facts_card(self, columns, height):
        project, room = self.current, columns - cards.EDGES - 1
        if project is None:
            return cards.card([], columns, t("panel.properties"), height=height)
        status = home.known(project)
        if status is None:
            lines = [style.gray("…")]
        elif not status.exists:
            lines = panel.usual(status, project["folder"], room)
        else:
            lines = panel.everything(status, project["folder"], room)
            if status.has_git and not panel.map_room(room) and height - 2 >= FACTS + 8:
                lines += ["", *panel.map_rows(status.activity)]
        made = panel.about(status) if status and status.exists else ""
        return cards.card([" " + line for line in lines[: height - 2]], columns, project["name"], made, height=height)

    def _projects_card(self, columns, most, least=0):
        """The list and, if there is nothing beside it, how the marked project is under it. `most`, `least`: rows."""
        danger = self.screen.removing
        active = danger or self.lit[0] == "project"
        if not self.count:
            lines = self._welcome(columns - cards.EDGES)[: most - 2]
            return cards.card(lines, columns, t("list.welcome_title"), height=max(least, len(lines) + 2))
        some = min(self.count, FEW)
        under = [] if self.beside else self._usual(columns, most - 2 - some - 1)
        room = most - 2 - (len(under) + 1 if under else 0)
        tallest = min(room, max(least - 2, some))
        tall, gap = next((way for way in WAYS if self._list_rows(way) <= tallest), WAYS[-1])
        inner = max(1, min(room, max(self._list_rows((tall, gap)), least - 2)))
        body = self._list(inner, tall, gap, columns, active, danger)
        title = t("list.take_out" if danger else "list.your_projects")
        lines = [cards.top(columns, title, self._totals(columns), active, danger), *body]
        if under:
            lines.append(cards.divider(columns, t("panel.properties"), "", active, danger))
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
        for key, size in (("tech", 10), ("activity", SPARK), ("when", 12), ("branch", branch)):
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
                f"{above}{pad(said, state_room)}   {panel.spark(status.activity)}",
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
            cells.append(panel.spark(status.activity) if status.has_git else "")
        return "  ".join(cells)

    def _usual(self, columns, room):
        """How the marked project is, under the list, in the rows there are: always as many, so nothing jumps when going
        from one to the next."""
        rows = next((rows for rows in (FACTS, 3, 1) if rows <= room), 0)
        project, inside = self.current, columns - cards.EDGES - 1
        status = home.known(project) if project is not None else None
        if not rows:
            return []
        if status is None:
            said = [style.gray("…")] if project is not None else []
        elif rows == FACTS and status.exists:
            said = panel.everything(status, project["folder"], inside)
        else:
            said = panel.usual(status, project["folder"], inside, rows)
        return said + [""] * (rows - len(said))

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
        while len(parts) > 1 and width(between.join(parts)) > columns - width(t("list.your_projects")) - 12:
            parts.pop()
        return between.join(parts)


def draw(screen, columns, rows):
    return Look(screen, columns, rows).frame()
