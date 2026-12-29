"""How the first screen is laid out: what goes where in a window of any size.

On top a card with the projects, a row for each one, and under them the properties of the marked one. Then what else can
be done, in three cards that are always in the same place, and the box to search. The card is as tall as what it has:
with one project it does not take the window, and with many the list has its own scroll. The logo is as big as the
window allows. Everything is centered, and nothing is drawn outside of the window."""

from orbit import __version__, home
from orbit.core import preferences
from orbit.i18n import about, t
from orbit.project.status import ACTIVITY_WEEKS, ago
from orbit.ui import cards, logo, panel, style
from orbit.ui.screen import Frame
from orbit.ui.scrollbar import Bar
from orbit.ui.text import cut, pad, width, wrap_words

WIDEST = 104
FEW = 8  # projects that are in view, if there are as many, before giving the room to the logo
TALL = 42  # rows of a window from which the properties have the map of activity
LOGOS = (("big", 11), ("small", 8), ("small", 6))  # each size and the rows it needs, with the version and some air
# What goes with the cards, from the most comfortable: (rows between them, the box to search has its frame)
AIR = ((1, True), (0, True), (0, False))


class Look:
    """One drawing. `zones` says what can be clicked."""

    def __init__(self, screen, columns, rows):
        self.screen, self.rows = screen, rows
        usable = max(20, columns - 1)
        self.wide = min(WIDEST, usable - 2) if usable > 40 else usable
        self.left = (usable - self.wide) // 2
        self.zones, self.cuts, self.bars = {}, {}, []
        self.lit, self.aimed, self.logo_at = screen.lit(), screen.aimed(), None
        self.shown, self.current = screen.shown(), screen.current()
        self.count = len(screen.projects)
        self.digits = len(str(self.count))
        some_git = any(s.has_git for p in screen.projects if (s := home.known(p)))
        self.mapped = some_git and rows >= TALL and panel.map_room(self.wide - cards.EDGES - 1) > 0

    # --- the whole screen ---

    def frame(self):
        options, places = self._options()
        if self.screen.query():  # as tall as with all of them, so nothing moves
            found, places = self._found_options()
            options = found + [""] * (len(options) - len(found))
        needs = self._needs()
        least = needs - max(0, self._rows_of_properties() - 5) if self.rows < 30 and self.count else needs
        for air, framed in AIR:
            box, box_zones, cursor = self.screen.field.draw(self.wide, framed)
            under = [*[""] * air, *options, *[""] * air, *box, self._said()]
            if self.rows - len(under) >= least + (2 if air else 0):
                break
        room = self.rows - len(under)
        brand = self._brand(max(room - needs, 2 if room > 9 else 0))
        body = self._projects_card(max(3, room - len(brand)))
        if self.count and not self.shown:  # no project has what was typed: the options go first, if one does
            tall, rest = len(body) + air + len(options), under[air + len(options) :]
            under, body, air = [*self._without_projects(places and options, tall), *rest], [], 0
        lines = [*brand, *body, *under]
        top = max(0, (self.rows - len(lines)) // 2)
        margin, first = " " * self.left, top + len(brand)

        def placed(zones, down):
            return {key: (row + down, a + self.left, b + self.left) for key, (row, a, b) in zones.items()}

        after = first + len(body) + air
        self.screen.places = placed(places, after)
        zones = placed(self.zones, first) | {("option", i): place for i, place in self.screen.places.items()}
        typed_at = top + len(lines) - 1 - len(box)
        if self.logo_at:
            tall, start, end = self.logo_at
            zones |= placed({(logo.ZONE, row): (row, start, end) for row in range(tall)}, top)
        for bar in self.bars:
            bar.at, bar.first = bar.at + self.left, bar.first + first
        return Frame(
            [""] * top + [margin + line if line else "" for line in lines],
            zones | placed(box_zones, typed_at),
            cursor=(typed_at + cursor[0], self.left + cursor[1]) if cursor else None,
            focus=zones.get(self.lit, (None,))[0],
            cuts=placed(self.cuts, first),
            bars=self.bars,
        )

    def _without_projects(self, options, tall):
        """The options that were found or, if there are none, that there is nothing."""
        if options:
            return options + [""] * (tall - len(options))
        clock, said = self.screen.logo, (t("menu.nothing_with", query=self.screen.query()), t("menu.esc_clears"))
        clock.shown = True
        return logo.lost(tall, self.wide, said, clock.moment(self.screen.now()))

    def _needs(self):
        """Rows that the projects need so that everything important is in view."""
        if not self.count:
            return len(self._welcome(self.wide - cards.EDGES)) + 2
        few = max(4, min(FEW, self.rows - 25))  # in a low window the logo goes first: the list has its own scroll
        return min(self.count, few) + 3 + self._rows_of_properties()

    def _brand(self, spare):
        """The biggest logo for which there is room, and the version."""
        clock = self.screen.logo
        clock.shown = False
        version = style.gray(f"v{__version__}")
        for size, needs in LOGOS if clock.wanted else ():
            if spare >= needs and self.wide > logo.columns(size):
                clock.shown = True
                rows = [cards.centered(row, self.wide) for row in logo.rows(size, clock.moment(self.screen.now()))]
                self.logo_at = len(rows), *logo.place(size, self.wide)
                return [*rows, *(["", cards.centered(version, self.wide), ""] if needs != 6 else [""])]
        name = style.bold(style.cyan("Orbit")) + (style.RESET if style.enabled() else "")
        line = cards.centered(f"{name}  {version}", self.wide)
        return [line, ""] if spare >= 2 else [line] if spare >= 1 else []

    def _said(self):
        """The last row: a mistake, what choosing a project does now, or what the marked option is for."""
        screen = self.screen
        line, told = "", self.lit if self.lit[0] else self.aimed or self.lit
        if screen.field.message:
            line = screen.field.message
        elif screen.message:
            line = style.red(screen.message)
        elif screen.removing:
            line = style.yellow(t("list.remove_mode"))
        elif screen.notice:
            line = screen.notice
        elif told[0] == "option" and preferences.get("explanations"):
            line = style.gray(about(f"home:{home.OPTIONS[told[1]]}"))
        return "  " + cut(line, self.wide - 4) if line else ""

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

    def _found_options(self):
        """The options that have what was typed, or no rows if none does."""
        found = self.screen.options()
        if not found:
            return [], {}
        across = min(3, len(found), max(1, (self.wide - 3) // (max(width(self._name(i)) for i in found) + 3)))
        return self._one_card(found, across)

    def _draw_option(self, position, plain, marked, soft):
        """Which of the three ways of drawing a row is the one of an option."""
        here = "option", position
        return marked if self.lit == here else soft if self.aimed == here else plain

    def _cards(self, groups, wides):
        places, blocks, start = {}, [], 0
        for (title, positions), wide in zip(groups, wides, strict=True):
            active = self.lit[0] == "option" and self.lit[1] in positions
            rows = [cards.top(wide, title, active=active)]
            for position in positions:
                places[position] = (len(rows), start, start + wide)
                draw = self._draw_option(position, cards.inside, cards.marked, cards.pointed)
                rows.append(draw(" " + self._name(position), wide, active))
            blocks.append(([*rows, cards.bottom(wide, active=active)], wide))
            start += wide + cards.GAP
        return cards.beside(*blocks), places

    def _one_card(self, positions, across):
        active, places = self.lit[0] == "option", {}
        cell = (self.wide - cards.EDGES + 1) // across if across > 1 else self.wide - 1
        side = cards.edge("│", active)
        rows = [cards.top(self.wide, t("list.options"), active=active)]
        for first in range(0, len(positions), across):
            row = ""
            for column, position in enumerate(positions[first : first + across]):
                start = 1 + column * cell
                places[position] = (len(rows), start, start + cell if across > 1 else self.wide - 1)
                name = " " + self._name(position)
                draw = self._draw_option(
                    position, lambda text, size: pad(" " + text, size), style.mark, style.soft_mark
                )
                row += draw(name, cell - 1) + " "
            rows.append(side + pad(row, self.wide - 2) + side)
        return [*rows, cards.bottom(self.wide, active=active)], places

    def _name(self, position):
        name = home.OPTIONS[position]
        on = name == "take_out" and self.screen.removing
        if name != "take_out":
            return t(f"list.{name}")
        names = t("list.take_out"), t("list.stop_removing")
        said = pad(names[on], max(map(width, names)))  # its card never changes size
        return style.red(said) if on else said

    # --- the projects ---

    def _projects_card(self, most):
        """The list and, under it, the properties of the marked project, in up to `most` rows."""
        wide, danger = self.wide, self.screen.removing
        active = danger or self.lit[0] == "project"
        if not self.count:
            return cards.card(self._welcome(wide - cards.EDGES)[: most - 2], wide, t("list.welcome_title"))
        listed = min(self.count, max(1, min(4, most - 4)))
        properties = self._properties(most - 3 - listed)
        listed = min(self.count, most - 2 - (len(properties) + 1 if properties else 0))
        title = t("list.take_out" if danger else "list.your_projects")
        lines = [cards.top(wide, title, self._totals(), active, danger), *self._list(listed, active, danger)]
        if properties:
            self.cuts |= {key: (len(lines) + 1 + row, a + 3, b + 3) for key, (row, a, b) in properties.cuts.items()}
            lines.append(cards.divider(wide, t("panel.properties"), "", active, danger))
            lines += [cards.inside(" " + row, wide, active, danger) for row in properties]
        return [*lines, cards.bottom(wide, active=active, danger=danger)]

    def _list(self, fits, active, danger):
        """The rows of the list in view, always with the marked project in it."""
        screen, wide = self.screen, self.wide
        screen.page = max(1, fits - 1)
        if screen.follow:
            screen.top = max(screen.focus - fits + 1, min(screen.top, screen.focus))
        screen.top = max(0, min(screen.top, len(self.shown) - fits))
        self.bars.append(Bar(wide - 1, 1, fits, len(self.shown), fits, screen.top, screen.scroll_to))
        sizes, body = self._sizes(wide - cards.EDGES), []
        for position in range(screen.top, min(len(self.shown), screen.top + fits)):
            text = self._row(*self.shown[position], sizes, 1 + len(body))
            self.zones["project", position] = (1 + len(body), 0, wide)
            # The one that the properties are about is told from the others also while something else is marked.
            about = screen.focus if screen.option is None or not screen.query() else None
            draw = cards.pointed if position == about else cards.inside
            draw = cards.marked if self.lit == ("project", position) else draw
            body.append(draw(text, wide, active, danger))
        return body + [cards.inside("", wide, active, danger)] * (fits - len(body))

    def _sizes(self, room):
        """(columns for the name, {what else fits at the end of the row: its columns})."""
        room -= self.digits + 6  # the number, the star and what separates them
        states = [s for _, p in self.shown if (s := home.known(p)) and s.exists]
        names = min(30, max([10, *(width(p["name"]) for _, p in self.shown)]))
        fits, wants = (
            {},
            (
                ("state", max([4, *(width(panel.brief(s)) for s in states)])),
                ("tech", max([0, *(width(s.stack.name) for s in states if s.stack)])),
                ("branch", min(18, max([0, *(width(s.branch) for s in states)]))),
                ("when", max([0, *(width(ago(s.commit_time)) for s in states if s.commit_time)])),
                ("activity", ACTIVITY_WEEKS if any(s.activity for s in states) else 0),
            ),
        )
        left = room - names - 3
        for key, size in wants:
            if size and (left >= size + 2 or key == "state"):
                fits[key] = size
                left -= size + 2
        return max(8, room - 3 - sum(fits.values()) - 2 * (len(fits) - 1)), fits

    def _row(self, number, project, sizes, line):
        """« 1  ★ name                    │ ● 5  ↑2   Python   main   2 h ago   ▂▄▆ »"""
        names, fits = sizes
        status = home.known(project)
        lost = status and not status.exists
        star = style.yellow("★") if project["favorite"] else " "
        lead = f" {style.yellow(str(number).rjust(self.digits))}  {star} "
        name = self._fitted(("name", number), project["name"], names, line, 2 + width(lead))
        name = style.red(name) if self.screen.removing or lost else name
        end = self.wide - 2
        after = f"{lead}{pad(name, names)} {cards.edge('│')} "
        if status is None:
            return after + style.gray("…")
        if lost:
            start = 2 + width(after)
            return after + style.red(self._fitted(("lost", number), t("list.missing"), end - start, line, start))
        return after + "  ".join(
            pad(self._fitted((key, number), text, size, line, 2), size)
            for key, size in fits.items()
            for text in [self._cell(key, status)]
        )

    @staticmethod
    def _cell(key, status):
        if key == "state":
            return panel.brief(status)
        if key == "tech":
            return style.color(status.stack.color, status.stack.name) if status.stack else ""
        if key == "branch":
            return style.gray(status.branch)
        if key == "when":
            return style.gray(ago(status.commit_time)) if status.commit_time else ""
        return panel.spark(status.activity) if status.has_git else ""

    def _fitted(self, key, text, room, line, start):
        """What does not fit slides while the mouse is on its row."""
        drawn, was_cut = self.screen.fitted(key, text, room)
        if was_cut:
            self.cuts[key] = (line, start, start + room)
        return drawn

    def _rows_of_properties(self):
        """As many for every project, so nothing jumps when going from one to the next."""
        room = self.wide - cards.EDGES - 1
        if self.mapped:
            return 8
        states = [s for p in self.screen.projects if (s := home.known(p))]
        kinds = {(s.exists, s.has_git, bool(s.start), bool(s.stack or s.version)): s for s in states}
        return max((panel.rows_of(panel.facts(s, ""), room) for s in kinds.values()), default=3)

    def _properties(self, room):
        """How the marked project is, under the list, in the rows there are."""
        rows, project, inside = self._rows_of_properties(), self.current, self.wide - cards.EDGES - 1
        status = home.known(project) if project is not None else None
        if room < 1:
            return panel.Drawn()
        if status is None:
            drawn = panel.Drawn([style.gray("…")] if project is not None else [])
        else:
            step_for, folder = self.screen.marquee.step_for, project["folder"]
            if self.mapped and status.has_git:
                drawn = panel.Drawn(*panel.with_map(status, folder, inside, step_for))
            else:
                drawn = panel.Drawn(*panel.grid(panel.facts(status, folder), inside, step_for))
        rows = min(rows, room)
        drawn[:] = [*drawn, *[""] * (rows - len(drawn))][:rows]
        return drawn

    def _welcome(self, room):
        lines = [style.bold(style.cyan(t("list.welcome"))) + (style.RESET if style.enabled() else ""), ""]
        for key in ("list.welcome_1", "list.welcome_2"):
            lines += [*wrap_words(t(key), room), ""]
        return lines + [style.gray(part) for part in wrap_words(t("list.welcome_knows"), room)]

    def _totals(self):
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
        while len(parts) > 1 and width(between.join(parts)) > self.wide - width(t("list.your_projects")) - 12:
            parts.pop()
        return between.join(parts)


def draw(screen, columns, rows):
    return Look(screen, columns, rows).frame()
