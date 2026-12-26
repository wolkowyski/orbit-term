"""How a project is: its unsaved changes, the last runs of its tests, the last commit, GitHub, and a map of the commits
of the last weeks (like GitHub's). The first screen and the menu of the project say it with the same rows, folded into
one or two until everything is asked for."""

import datetime

from orbit.core import preferences
from orbit.i18n import t
from orbit.project.status import ACTIVITY_WEEKS, ago, first_day
from orbit.ui import cards, style
from orbit.ui.text import cut, pad, tail, width

MAP = 2 + 3 * ACTIVITY_WEEKS - 1  # width of the map: the initial of the day and a square per week
SMALL_MAP = 2 + 2 * ACTIVITY_WEEKS - 1  # and with less air
SPARK = "▁▂▃▄▅▆▇"  # without the full block: it would touch the row above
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


def about(status):
    """Beside the project's name: its technology and its version."""
    parts = [style.color(status.stack.color, status.stack.name)] if status.stack else []
    if status.version:
        parts.append(f"v{status.version.removeprefix('v')}")
    return style.gray(" · ").join(parts)


def _tests(status, with_history=True):
    if status.tests is None:
        return style.gray(t("panel.tests_never"))
    passed, when = status.tests
    text = t("panel.tests_passed" if passed else "panel.tests_failed", when=ago(when))
    if not with_history:
        return style.green("✓ " + text) if passed else style.red("✘ " + text)
    dots = " " + "".join(style.green("●") if ok else style.red("●") for ok in status.test_history)
    return (style.green("✓ " + text) if passed else style.red("✘ " + text)) + dots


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


def made_with(status):
    """Its technology and its branch, for the second row of a project in the list."""
    parts = [style.color(status.stack.color, status.stack.name)] if status.stack else []
    parts += [style.gray(status.branch)] if status.has_git else []
    return style.gray(" · ").join(parts) or style.gray(t("list.unknown_technology"))


def how(status, room):
    """What is left to save, to upload and to bring, and if its tests failed; in signs if the words do not fit."""
    failed = style.red("✘ " + t("panel.tests")) if status.tests and not status.tests[0] else ""
    said = "   ".join(part for part in (changes(status), to_sync(status), failed) if part)
    return said if width(said) <= room else cut(brief(status), room)


def brief(status):
    """How a project is, in the fewest signs, for a list: files to save, commits to upload and to bring, tests that
    failed."""
    if not status.has_git:
        return style.gray(t("main.no_git"))
    parts = [style.yellow(f"● {status.changes}")] if status.changes else []
    parts += [style.cyan(f"↑{status.ahead}")] if status.ahead else []
    parts += [style.red(f"↓{status.behind}")] if status.behind else []
    if status.tests and not status.tests[0]:
        parts.append(style.red("✘ " + t("panel.tests")))
    return "  ".join(parts) or style.green("✓")


def facts(status, room):
    """How a project is, in one row: its changes, GitHub and its tests, with as much of them as fits."""
    name = style.gray(t("panel.tests") + " ")
    for parts in (
        [changes(status), _github(status), name + _tests(status)],
        [changes(status), _github(status), name + _tests(status, with_history=False)],
        [changes(status), _github(status)],
    ):
        if width("   ".join(parts)) <= room:
            break
    else:
        parts = parts[:1]
    return cut("   ".join(parts), room)


def named(name, value):
    """«Tests  passed yesterday»: the name in gray and what is known in its color."""
    return f"{style.gray(_capital(t(name)))}  {value}"


def _capital(text):
    return text[:1].upper() + text[1:]


def usual(status, folder, room, rows=1):
    """What the row of a project does not say: how its tests went, how it starts and where it is. In one row or, if
    there is place for them, in `rows`."""
    if not status.exists:
        return [cut(style.red(t("list.missing_folder")), room)]
    parts = [("panel.tests", _tests(status))]
    parts += [("panel.starts_with", status.start)] if status.start else []
    parts += [("panel.folder", str(folder))]
    if rows >= len(parts):
        return _in_rows(parts, room)
    parts = [named(name, value) for name, value in parts]
    while len(parts) > 1 and width("     ".join(parts)) > room:
        parts.pop()
    return [cut("     ".join(parts), room)]


def _in_rows(facts, room):
    """[(name, what is known)] as rows, with the names in a column. A folder that does not fit loses its beginning."""
    names = max(width(t(name)) for name, _ in facts) + 3
    values = (tail(value, room - names) if name == "panel.folder" else value for name, value in facts)
    return [
        style.gray(pad(_capital(t(name)), names)) + cut(value, room - names)
        for (name, _), value in zip(facts, values, strict=True)
    ]


def map_room(columns):
    """The width of the map of activity in a card of this width: with air if there is room, 0 if it does not fit."""
    size = MAP if columns >= 112 else SMALL_MAP
    return size if columns - size >= 56 else 0


def everything(status, folder, room, today=None):
    """All that is known: a fact in each row and, beside them, the map of activity. If it does not fit, one more row has
    a bar for each week."""
    side = map_room(room) if status.has_git else 0
    rows = _facts(status, folder, room - side - 3 if side else room, bars=not side)
    if not side:
        return rows
    drawing = map_rows(status.activity, today, gap="  " if side == MAP else " ")
    return [pad(row, room - side) + line for row, line in zip([*rows, *[""] * (7 - len(rows))], drawing, strict=True)]


def _facts(status, folder, room, bars=False):
    rows = [("panel.tests", _tests(status))]
    rows += [("panel.starts_with", status.start)] if status.start else []
    rows.append(("panel.folder", str(folder)))
    if status.has_git:
        rows = [
            ("panel.changes_title", changes(status)),
            rows[0],
            ("panel.last_commit", None),
            *([("panel.activity", spark(status.activity))] if bars else []),
            ("panel.github", _github(status)),
            ("panel.branch", style.cyan(status.branch)),
            *rows[1:],
        ]
    else:
        rows.append(("panel.git", style.gray(t("panel.no_git"))))
    names = max(width(t(name)) for name, _ in rows) + 3
    return _in_rows([(n, last_commit(status, room - names) if value is None else value) for n, value in rows], room)


def toggle(opened, lit=False):
    """The button that unfolds the properties, for the edge of their card."""
    return style.box(t("menu.less") + " ▲" if opened else t("menu.more") + " ▼", lit)


class Board:
    """How the project is, for its menu. `variants` gives it from the tallest to the shortest, and the menu
    uses the first one that leaves room for the options."""

    def __init__(self, status, folder):
        self.status, self.folder = status, folder
        self.opened, self.lit = preferences.get("properties"), False  # `lit`: the mouse is on its button

    def unfold(self):
        self.opened = preferences.flip("properties")

    def folded(self, columns):
        return self._card(self._few(columns - cards.EDGES), columns)

    def tallest(self, columns):
        """Rows of all of it."""
        return len(everything(self.status, self.folder, columns - cards.EDGES)) + 2

    def button_place(self, columns):
        """(first column, the one after the last) of its button."""
        size = width(toggle(self.opened))
        return columns - 3 - size, columns - 3

    def __call__(self, columns):
        """For the menu as plain text."""
        return [*self._few(columns), ""]

    def variants(self, columns):
        room = columns - cards.EDGES
        found = [self.folded(columns), self._few(columns), []]
        if self.opened:
            found.insert(0, self._card(everything(self.status, self.folder, room), columns))
        return found

    def _card(self, lines, columns):
        return cards.card(lines, columns, t("panel.properties"), toggle(self.opened, self.lit))

    def _few(self, room):
        status = self.status
        if not status.has_git:
            start = f"   {named('panel.starts_with', status.start)}" if status.start else ""
            return [cut(style.gray(t("panel.no_git")) + start, room)]
        return [facts(status, room), last_commit(status, room)]
