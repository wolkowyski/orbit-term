"""How a project is: its unsaved changes, the last runs of its tests, the last commit, GitHub, and a map of the commits
of the last weeks (like GitHub's). The first screen and the menu of the project say it with the same rows, folded into
one or two until everything is asked for."""

import datetime

from orbit.core import preferences
from orbit.i18n import t
from orbit.project.status import ACTIVITY_WEEKS, ago, first_day
from orbit.ui import buttons, cards, style
from orbit.ui.marquee import fit
from orbit.ui.text import cut, pad, tail, width

MAP = 2 + 3 * ACTIVITY_WEEKS - 1  # width of the map: the initial of the day and a square per week
SMALL_MAP = 2 + 2 * ACTIVITY_WEEKS - 1  # and with less air
SPARK = "▁▂▃▄▅▆▇"  # without the full block: it would touch the row above
TWO_COLUMNS, COLUMN_GAP = 84, 3  # width from which the facts go in two columns, and what is between them
LEVELS = (("·", "gray"), ("■", "level1"), ("■", "level2"), ("■", "level3"), ("■", "level4"))


def level(commits):
    """How strong a day is painted: none, 1, 2-3, 4-6, 7 or more."""
    return 0 if commits <= 0 else 1 if commits == 1 else 2 if commits <= 3 else 3 if commits <= 6 else 4


def square(commits):
    char, color = LEVELS[level(commits)]
    if not style.enabled():
        return "·░▒▓█"[level(commits)]
    return style.color(color, char)


def map_rows(activity, today=None, weeks=ACTIVITY_WEEKS, gap="  "):
    """Seven rows (Monday to Sunday), one column per week, the newest on the right. Days still to come are left
    blank."""
    today = today or datetime.date.today()
    start, initials = first_day(today, weeks), t("panel.day_initials")
    rows = []
    for weekday in range(7):
        days = [start + datetime.timedelta(days=7 * week + weekday) for week in range(weeks)]
        rows.append(
            style.gray(initials[weekday])
            + " "
            + gap.join(" " if day > today else square(activity.get(day, 0)) for day in days)
        )
    return rows


def spark(activity, today=None):
    """One bar per week, as tall as the week's commits compared with the busiest one."""
    start, totals = first_day(today or datetime.date.today()), [0] * ACTIVITY_WEEKS
    for day, commits in activity.items():
        week = (day - start).days // 7
        if 0 <= week < ACTIVITY_WEEKS:
            totals[week] += commits
    top = max(totals) or 1
    heights = [max(1, round(n / top * (len(SPARK) - 1))) if n else 0 for n in totals]
    return "".join(style.green(SPARK[h]) if h else style.gray(SPARK[0]) for h in heights)


def _tests(status):
    if status.tests is None:
        return style.gray(t("panel.tests_never"))
    passed, when = status.tests
    text = t("panel.tests_passed" if passed else "panel.tests_failed", when=ago(when))
    dots = "".join(style.green("●") if ok else style.red("●") for ok in status.test_history)
    return f"{style.green('✓ ' + text) if passed else style.red('✘ ' + text)} {dots}"


def changes(status):
    if status.changes:
        return style.yellow("● " + t("panel.changes", n=status.changes))
    return style.green("✓ " + t("panel.no_changes"))


def last_commit(status, room):
    """The last commit in one row: its message is what is cut if it does not fit."""
    if not status.commit:
        return style.gray(t("panel.no_commits"))
    when = f"  {ago(status.commit_time)}" if status.commit_time else ""
    subject = cut(status.subject, max(4, room - width(status.commit) - 1 - width(when)))
    return f"{style.yellow(status.commit)} {subject}{style.gray(when)}"


def to_sync(status):
    """What is left to upload and to bring, or ""."""
    parts = [style.cyan(t("panel.github_ahead", n=status.ahead))] if status.ahead else []
    parts += [style.yellow(t("panel.github_behind", n=status.behind))] if status.behind else []
    return "  ".join(parts)


def _github(status):
    if not status.upstream:
        return style.gray(t("panel.github_none"))
    return to_sync(status) or style.green("✓ " + t("panel.github_synced", name=status.upstream))


def brief(status):
    """How a project is, in the fewest signs, for a list: files to save, commits to upload and to bring, tests that
    failed."""
    if not status.has_git:
        return style.gray(t("main.no_git"))
    parts = [style.yellow(f"● {status.changes}")] if status.changes else []
    parts += [style.cyan(f"↑{status.ahead}")] if status.ahead else []
    parts += [style.red(f"↓{status.behind}")] if status.behind else []
    if status.tests and not status.tests[0]:
        parts.append(style.red("✘ " + t("panel.tests").lower()))
    return "  ".join(parts) or style.green("✓")


def facts(status, folder, bars=True):
    """[(what it is, how it is, what is seen of it if it does not fit)]: all that is known of a project. `bars`: with a
    bar for each week, when there is no map of activity."""
    if not status.exists:
        return [("panel.folder", style.red(t("list.missing_folder")), None)]
    found = []
    if status.has_git:
        found = [
            ("panel.changes_title", changes(status), None),
            ("panel.github", _github(status), None),
            ("panel.branch", style.cyan(status.branch), None),
            *([("panel.activity", spark(status.activity), None)] if bars else []),
        ]
    found.append(("panel.tests", _tests(status), None))
    if status.start:
        found.append(("panel.starts_with", status.start, None))
    made = [style.color(status.stack.color, status.stack.name)] if status.stack else []
    made += [f"v{status.version.removeprefix('v')}"] if status.version else []
    if made:
        found.append(("panel.made_with", "  ".join(made), None))
    if not status.has_git:
        found.append(("panel.git", style.gray(t("panel.no_git")), None))
    found.append(("panel.folder", str(folder), tail))
    if status.has_git:
        found.append(("panel.last_commit", last_commit(status, 10**6), lambda _, room: last_commit(status, room)))
    return found


def rows_of(facts, room):
    """How many rows `grid` takes."""
    return -(-len(facts) // 2) if room >= TWO_COLUMNS else len(facts)


def grid(facts, room, step_for, columns=2):
    """(rows, {what: its place} of what does not fit): «Tests: passed yesterday» one after the other, in two columns if
    there is room. If they are odd the last one, that is the longest, takes a whole row."""
    two = columns == 2 and room >= TWO_COLUMNS
    paired = facts[:-1] if two and len(facts) % 2 else facts
    tall, half = -(-len(paired) // 2) if two else len(paired), (room - COLUMN_GAP) // 2
    first, second = [*paired[:tall], *facts[len(paired) :]], paired[tall:]
    names, names_beside = (max((width(t(name)) for name, *_ in part), default=0) + 3 for part in (first, second))
    rows, cuts = [], {}
    for row, fact in enumerate(first):
        if row >= len(second):
            rows.append(_fact(fact, names, room, step_for, (row, 0), cuts))
            continue
        left = _fact(fact, names, half, step_for, (row, 0), cuts)
        start = half + COLUMN_GAP
        rows.append(pad(left, start) + _fact(second[row], names_beside, half, step_for, (row, start), cuts))
    return rows, cuts


def _fact(fact, names, room, step_for, corner, cuts):
    """«Tests:   passed yesterday». What does not fit is cut (a folder loses its beginning) and slides."""
    name, value, shorter = fact
    row, column = corner
    left = max(4, room - names)
    shown = shorter(value, left) if shorter and width(value) > left else None
    drawn, was_cut = fit(value, left, step_for(("fact", name)), shown)
    if was_cut:
        cuts["fact", name] = (row, column, column + room)
    return style.gray(pad(f"{t(name)}:", names)) + drawn


def map_room(columns):
    """The width of the map of activity in a card of this width: with air if there is room, 0 if it does not fit."""
    size = MAP if columns >= 112 else SMALL_MAP
    return size if columns - size >= 56 else 0


def with_map(status, folder, room, step_for, today=None):
    """All that is known, a fact in each row, and beside them the map of activity: (rows, cuts)."""
    side = map_room(room)
    rows, cuts = grid(facts(status, folder, bars=False), room - side - 3, step_for, columns=1)
    drawing = map_rows(status.activity, today, gap="  " if side == MAP else " ")
    drawing += [""] * (len(rows) - len(drawing))
    rows += [""] * (len(drawing) - len(rows))
    return [pad(row, room - side) + line for row, line in zip(rows, drawing, strict=True)], cuts


def toggle(opened, lit=False):
    """The button that unfolds the properties, for the edge of their card."""
    more, less = t("menu.more") + " ▼", t("menu.less") + " ▲"
    return style.box(buttons.steady(less if opened else more, more, less), lit)


class Drawn(list):
    """Rows, and {what: its place in them} of the texts that do not fit."""

    def __init__(self, rows=(), cuts=None):
        super().__init__(rows)
        self.cuts = cuts or {}


class Board:
    """How the project is, for its menu. `variants` gives it from the tallest to the shortest, and the menu
    uses the first one that leaves room for the options."""

    def __init__(self, status, folder):
        self.status, self.folder = status, folder
        self.opened, self.lit = preferences.get("properties"), False  # `lit`: the mouse is on its button
        self.step_for = lambda key: None  # how much each text has slid

    def unfold(self):
        self.opened = preferences.flip("properties")

    def _usual(self, room):
        """What one wants to know at a glance."""
        usual = ("panel.changes_title", "panel.github", "panel.tests", "panel.last_commit")
        usual = usual if self.status.has_git else ("panel.tests", "panel.made_with")
        some = [fact for fact in facts(self.status, self.folder) if fact[0] in usual]
        return grid(some, room, self.step_for)

    def folded(self, columns):
        return self._card(columns, *self._usual(columns - cards.EDGES))

    def unfolded(self, columns):
        room = columns - cards.EDGES
        if self.status.has_git and map_room(room):
            return self._card(columns, *with_map(self.status, self.folder, room, self.step_for))
        return self._card(columns, *grid(facts(self.status, self.folder), room, self.step_for))

    def button_place(self, columns):
        """(first column, the one after the last) of its button."""
        size = width(toggle(self.opened))
        return columns - 3 - size, columns - 3

    def __call__(self, columns):
        """For the menu as plain text."""
        return [*self._usual(columns)[0], ""]

    def variants(self, columns):
        return [*([self.unfolded(columns)] if self.opened else []), self.folded(columns), Drawn()]

    def _card(self, columns, rows, cuts):
        card = cards.card(rows, columns, t("panel.properties"), toggle(self.opened, self.lit))
        return Drawn(card, {key: (row + 1, a + 2, b + 2) for key, (row, a, b) in cuts.items()})
