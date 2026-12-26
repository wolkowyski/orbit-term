"""How the first screen is laid out: what goes where in a window of any size.

A wide window has the projects at the left, the options at the right and, under them, how the marked project is; a
narrow one, the options under the projects. The logo is as big as the window allows. Everything is centered, and nothing
is ever drawn outside of the window: the list has its own scroll, so with forty projects the options are in sight."""

from orbit import __version__, home
from orbit.i18n import t
from orbit.project.status import ago
from orbit.ui import cards, logo, panel, style
from orbit.ui.marquee import fit
from orbit.ui.menu_screen import PROMPT
from orbit.ui.screen import Frame
from orbit.ui.text import clip, cut, pad, width, wrap_words

WIDEST = 132
SIDE_BY_SIDE = 84  # width from which the options go beside the projects
OPTIONS_ROOM = 33
ABOUT = (9, 6)  # rows of the card about the marked project: with its map of activity, or only the facts
FEW = 6  # projects that are always in view, at least, before giving the room to the logo


class Look:
    """One drawing. `lines` grows from top to bottom and `zones` says what can be clicked."""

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
        foot = self._foot()
        room = self.rows - len(foot) - 1  # for the logo and the cards
        beside = self.wide >= SIDE_BY_SIDE
        self.screen.grid = 1 if beside else self._grid()
        body_needs = self._needs(beside)
        brand = self._brand(max(room - body_needs, 2 if room > 12 else 0))
        room -= len(brand)
        body = self._beside(room) if beside else self._stacked(room)
        said = self._said()
        lines = [*brand, *body, said, *foot]
        top = max(0, (self.rows - len(lines)) // 2)
        margin, down = " " * self.left, top + len(brand)
        zones = {k: (r + down, a + self.left, b + self.left) for k, (r, a, b) in self.zones.items()}
        return Frame(
            [""] * top + [margin + line if line else "" for line in lines],
            zones,
            focus=zones.get(self.lit, (None,))[0],
            footer=len(foot),
        )

    def _needs(self, beside):
        """Rows that the cards need so that everything important is in view."""
        some = min(max(self.count, 1), FEW) + 2
        if beside:
            return max(len(home.OPTIONS) + 2, some) + (ABOUT[-1] if self.count else 0)
        return some + 1 + self._option_rows() + 2

    def _brand(self, spare):
        """The biggest logo for which there is room."""
        tagline = t("splash.tagline")
        for size, needs, words in (("big", 10, True), ("small", 7, True), ("small", 6, False)):
            if spare >= needs and self.wide > logo.columns(size):
                moment = self.screen.now() if self.screen.logo_moves else 0.0
                rows = [cards.centered(row, self.wide) for row in logo.rows(size, moment)]
                about = style.gray(tagline) + "  " + style.gray(__version__)
                return [*rows, *([cards.centered(about, self.wide)] if words else []), ""]
        name = (
            f"{style.cyan(style.MARK_SIGN)} {style.bold(style.cyan('Orbit'))}{style.RESET if style.enabled() else ''}"
        )
        full = f"{name}  {style.gray(tagline)}"
        line = cards.centered(full if width(full) <= self.wide else name, self.wide)
        return [line, ""] if spare >= 2 else [line] if spare >= 1 else []

    def _foot(self):
        """What is typed, and the keys."""
        field = self.screen.field
        room = max(4, self.wide - len(PROMPT) - 1)
        drawn, _ = field.render(room, boxed=False)
        caret = style.cyan("▏")
        hint = style.gray(cut(t("menu.type_here"), room)) if not field.text else ""
        typed = field.text and field.cursor < len(field.text)
        line = style.cyan(PROMPT) + (drawn + ("" if typed else caret) if field.text else caret + hint)
        help_bar = t("list.help_bar_removing" if self.screen.removing else "list.help_bar")
        return [clip(line, self.wide), *style.key_rows(help_bar, self.wide)]

    def _said(self):
        """The row over what is typed: a mistake, or what choosing a project does now."""
        screen = self.screen
        if screen.message:
            return style.red(cut(screen.message, self.wide))
        if self.count and self.current is None:
            return style.red(cut(t("menu.no_matches", query=screen.field.text), self.wide))
        if screen.removing:
            return style.yellow(cut(t("list.remove_mode"), self.wide))
        if self.lit[0] == "option":
            return " " + style.gray(cut(t(f"about.home:{home.OPTIONS[self.lit[1]]}"), self.wide - 1))
        return ""

    # --- projects and options, side by side ---

    def _beside(self, room):
        least = len(home.OPTIONS) + 2
        wants = max(least, min(self.count + 2, least + 4))
        about = next((tall for tall in ABOUT if self.count and room - tall >= wants), 0)
        about = about or (ABOUT[-1] if self.count and room - ABOUT[-1] >= least else 0)
        list_room = self.wide - OPTIONS_ROOM - cards.GAP
        rows = self.count or len(self._welcome(list_room - cards.EDGES))
        tall = max(least, min(room - about, rows + 2))
        listed = self._list_card(list_room, tall, with_folder=not about)
        start = list_room + cards.GAP
        for position in range(len(home.OPTIONS)):
            self.zones["option", position] = (1 + position, start, start + OPTIONS_ROOM)
        lines = cards.beside((listed, list_room), (self._options_card(OPTIONS_ROOM, 1, tall), OPTIONS_ROOM))
        return lines + (self._about_card(about) if about else [])

    def _about_card(self, tall):
        """How the marked project is. As tall for all of them, so nothing jumps when going from one to the next."""
        project = self.current
        if project is None:
            return cards.card([], self.wide, height=tall)
        status, room = home.known(project), self.wide - cards.EDGES
        if tall == ABOUT[0] and status and status.exists:
            return panel.Board(status, project["carpeta"]).whole(self.wide, project["nombre"], tall)
        return cards.card(self._facts(project, status, room), self.wide, project["nombre"], height=tall)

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
        rows = self.count + 1 if self.count else len(self._welcome(self.wide - cards.EDGES))
        tall = max(3, min(room - len(options), rows + 2))
        listed = self._list_card(self.wide, tall, with_folder=True)
        cell = (self.wide - cards.EDGES + 1) // across
        for position in range(len(home.OPTIONS)):
            start = 1 + position % across * cell
            self.zones["option", position] = (len(listed) + 1 + position // across, start, start + cell)
        if across == 1:
            self.screen.grid = 2  # one column, but under the list: up and down go from one to the other
            for position in range(len(home.OPTIONS)):
                self.zones["option", position] = (len(listed) + 1 + position, 1, self.wide - 1)
        return listed + options

    # --- cards ---

    def _options_card(self, columns, across, height=0):
        rows = [""] * -(-len(home.OPTIONS) // across)
        cell = (columns - cards.EDGES + 1) // across if across > 1 else columns - cards.EDGES
        extra = {"search": "Ctrl+K"} if across == 1 else {}
        lines = [[] for _ in rows]
        for position, name in enumerate(home.OPTIONS):
            chosen = self.lit == ("option", position)
            on = name == "take_out" and self.screen.removing
            label = t("list.stop_removing" if on else f"list.{name}")
            number = str(self.count + position + 1).rjust(self.digits)
            text = f" {style.yellow(number)}  {style.red(label) if on else label}"
            text += " " * max(1, cell - width(text) - width(extra.get(name, "")) - 1) + style.gray(extra.get(name, ""))
            lines[position // across].append((text, chosen))
        body = []
        for row in lines:
            if across == 1:
                text, chosen = row[0]
                body.append(cards.marked(text, columns, True) if chosen else self._inside(text, columns, "option"))
                continue
            room, line = cell - 1, ""
            for text, chosen in row:
                line += (" " if line else "") + (
                    style.mark(clip(text, room - 1), room) if chosen else pad(" " + text, room)
                )
            edge = cards.edge("│", self._active("option"))
            body.append(edge + pad(clip(line, columns - 2), columns - 2) + edge)
        active = self._active("option")
        body += [cards.inside("", columns, active)] * (height - 2 - len(body))
        return [cards.top(columns, t("list.options"), active=active), *body, cards.bottom(columns, active=active)]

    def _active(self, kind):
        return self.lit[0] == kind

    def _inside(self, text, columns, kind, thumb=False):
        return cards.inside(text, columns, self._active(kind), self.screen.removing and kind == "project", thumb)

    def _facts(self, project, status, room):
        """What is known of a project in four rows: where it is, what it is made with, and how it is."""
        step = self.screen.marquee.step_for(self.screen.focus) if self.screen.mouse_mode else None
        folder, self.screen.sliding = fit(project["carpeta"], room, step)
        lines = [style.gray(folder)]
        if status is None:
            return [*lines, style.gray("…")]
        if not status.exists:
            return [*lines, style.red(cut(t("list.missing_folder"), room))]
        made = [panel.about(status), style.cyan(status.branch) if status.has_git else ""]
        made = [part for part in made if part] or [style.gray(t("list.unknown_technology"))]
        lines.append(style.gray("  ·  ").join(made))
        if status.has_git:
            return [*lines, panel.facts(status, room), panel.last_commit(status, room)]
        return [*lines, style.gray(t("panel.no_git")), panel.how_it_starts(status)]

    # --- the list ---

    def _list_card(self, columns, height, with_folder=False):
        screen = self.screen
        height = max(3, height)
        inner = height - 2
        if not self.count:
            lines = self._welcome(columns - cards.EDGES)
            return cards.card(lines[:inner], columns, t("list.welcome_title"), height=height)
        title = t("list.take_out" if screen.removing else "list.your_projects")
        folder = with_folder and inner >= 3
        inner -= folder
        airy = 2 * self.count - 1 <= inner and self.count <= 6
        step = 2 if airy else 1
        fits = inner if not airy else self.count
        screen.page = max(1, fits - 1)
        if screen.follow:
            screen.top = max(screen.focus - fits + 1, min(screen.top, screen.focus))
        screen.top = max(0, min(screen.top, len(self.shown) - fits))
        bar = cards.thumb(len(self.shown), fits, screen.top)
        sizes = self._columns(columns - cards.EDGES)
        danger, active = screen.removing, self._active("project")
        body = []
        for row in range(inner):
            position = screen.top + row // step
            blank = row % step or position >= len(self.shown)
            on_bar = bar is not None and bar[0] <= row <= bar[1]
            if blank:
                body.append(cards.inside("", columns, active, danger, on_bar))
                continue
            text = self._row(*self.shown[position], sizes)
            self.zones["project", position] = (1 + len(body), 0, columns)
            chosen = self.lit == ("project", position)
            draw = cards.marked if chosen else cards.inside
            body.append(draw(text, columns, active, danger, on_bar))
        self._hint(body, columns, active, danger)
        if folder:
            body.append(cards.inside(self._folder(columns - cards.EDGES), columns, active, danger))
        return [
            cards.top(columns, title, self._totals(columns), active, danger),
            *body,
            cards.bottom(columns, active=active, danger=danger),
        ]

    def _hint(self, body, columns, active, danger):
        """With a few projects, at the end of the list, how to bring more."""
        text = t("list.few", add=self.count + 1, scan=self.count + 2)
        rows = wrap_words(text, columns - cards.EDGES - 2)
        used = 2 * self.count  # they have a blank row between them
        if self.count < 4 and not self.screen.removing and len(body) - used >= len(rows) + 1:
            body[-len(rows) :] = [cards.inside(" " + style.gray(row), columns, active, danger) for row in rows]

    def _folder(self, room):
        if self.current is None:
            return ""
        step = self.screen.marquee.step_for(self.screen.focus) if self.screen.mouse_mode else None
        text, self.screen.sliding = fit(self.current["carpeta"], room - 1, step)
        return " " + style.gray(text)

    def _welcome(self, room):
        lines = [style.bold(style.cyan(t("list.welcome"))) + (style.RESET if style.enabled() else ""), ""]
        for key in ("list.welcome_1", "list.welcome_2"):
            lines += [*wrap_words(t(key), room), ""]
        return lines + [style.gray(part) for part in wrap_words(t("list.welcome_knows"), room)]

    def _columns(self, room):
        """Width of what fits in a row: the name, the state, and then what is worth less and less."""
        names = max([10, *(width(p["nombre"]) for _, p in self.shown)]) if self.shown else 10
        states = [s for _, p in self.shown if (s := home.known(p))]
        state = max([8, *(width(panel.brief(s)) for s in states)])
        branch = min(18, max([4, *(width(s.branch) for s in states)]))
        room -= self.digits + 5  # the number, the star and what separates them
        name = min(names, 30, max(8, room - state - 2))
        room -= name + 2 + state
        fits = {}
        for key, size in (("tech", 10), ("when", 12), ("branch", branch), ("activity", 12)):
            if room >= size + 2:
                fits[key] = size
                room -= size + 2
        return name + min(room, max(0, names - name)), state, fits

    def _row(self, number, project, sizes):
        name_room, state_room, fits = sizes
        status = home.known(project)
        star = style.yellow("★") if project["favorito"] else " "
        name = cut(project["nombre"], name_room)
        if self.screen.removing or (status and not status.exists):
            name = style.red(name)
        text = f" {style.yellow(str(number).rjust(self.digits))}  {star} {pad(name, name_room)}  "
        if status is None:
            return text + style.gray("…")
        if not status.exists:
            return text + style.red(t("list.missing"))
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
        return text + "  ".join(cells)

    def _totals(self, columns):
        """Beside the title: how many projects there are and how many need something, as much as fits."""
        states = [s for p in self.screen.projects if (s := home.known(p)) and s.exists]
        parts = [t("list.projects", n=self.count)]
        for key, n in (
            ("list.with_changes", sum(1 for s in states if s.changes)),
            ("list.to_upload", sum(1 for s in states if s.ahead)),
        ):
            if n:
                parts.append(t(key, n=n))
        while len(parts) > 1 and width(" · ".join(parts)) > columns // 2:
            parts.pop()
        return style.gray(" · ".join(parts))


def draw(screen, columns, rows):
    return Look(screen, columns, rows).frame()
