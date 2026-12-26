"""The project's state at the top of its menu, drawn as a board: unsaved changes, the last tests runs, the last commit
and GitHub on the left, and a map of the commits of the last weeks on the right (like GitHub's). In a short window
(or as plain text) it folds into a few rows."""

import datetime

from orbit.i18n import t
from orbit.project.status import ACTIVITY_WEEKS, ago, first_day
from orbit.stacks import START
from orbit.ui import cards, style
from orbit.ui.text import cut, pad, width

MAP = 2 + 3 * ACTIVITY_WEEKS - 1  # width of the map: the initial of the day and a square per week
SMALL_MAP = 2 + 2 * ACTIVITY_WEEKS - 1  # and with less air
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


def _changes(status):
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


def _github(status):
    if not status.upstream:
        return style.gray(t("panel.github_none"))
    parts = [style.cyan(t("panel.github_ahead", n=status.ahead))] if status.ahead else []
    parts += [style.yellow(t("panel.github_behind", n=status.behind))] if status.behind else []
    return "  ".join(parts) or style.green("✓ " + t("panel.github_synced", name=status.upstream))


def brief(status):
    """How a project is, in the fewest signs, for a list: files to save, commits to upload and to bring, tests that
    failed."""
    if not status.has_git:
        return style.gray(t("main.no_git"))
    parts = [style.yellow(f"● {status.changes}")] if status.changes else []
    parts += [style.cyan(f"↑{status.ahead}")] if status.ahead else []
    parts += [style.red(f"↓{status.behind}")] if status.behind else []
    if status.tests and not status.tests[0]:
        parts.append(style.red("✘ tests"))
    return "  ".join(parts) or style.green("✓")


def facts(status, room):
    """How a project is, in one row: its changes, GitHub and its tests, with as much of them as fits."""
    name = style.gray(t("panel.tests") + " ")
    for parts in (
        [_changes(status), _github(status), name + _tests(status)],
        [_changes(status), _github(status), name + _tests(status, with_history=False)],
        [_changes(status), _github(status)],
    ):
        if width("   ".join(parts)) <= room:
            break
    else:
        parts = parts[:1]
    return cut("   ".join(parts), room)


def start_command(status):
    """The command that starts it, if Orbit found one."""
    task = next((task for task in status.tasks if task.kind == START), None)
    if task is None:
        return ""
    return task.command if isinstance(task.command, str) else " ".join(task.command)


def how_it_starts(status):
    command = start_command(status)
    return style.gray(t("panel.starts_with") + " ") + command if command else ""


class Board:
    """The state of a project, for the top of its menu. `variants` gives it from the tallest to the shortest, and the
    menu uses the first one that leaves room for the options."""

    def __init__(self, status, folder, today=None):
        self.status, self.folder, self.today = status, folder, today

    def __call__(self, columns):
        """For the menu as plain text."""
        return [*self._lines(columns), ""]

    def variants(self, columns):
        lines = self._lines(columns - cards.EDGES)
        found = [cards.card(lines, columns, t("panel.state")), self._lines(columns), []]
        if self._map_room(columns) or not self.status.has_git:
            found.insert(0, self.whole(columns, t("panel.state")))
        return found

    def _map_room(self, columns):
        """The width of the card with the map of activity: with air if there is room, 0 if it does not fit."""
        side = (MAP if columns >= 100 else SMALL_MAP) + cards.EDGES
        return side if self.status.has_git and columns - side - cards.GAP >= 44 else 0

    def _lines(self, room):
        status = self.status
        if not status.has_git:
            return [cut(f"{style.gray(t('panel.no_git'))}   {how_it_starts(status)}", room)]
        return [facts(status, room), last_commit(status, room)]

    def _facts(self, room):
        """[(name, what is known)] as rows, with the names in a column."""
        status = self.status
        rows = [("panel.folder", str(self.folder))]
        if status.has_git:
            rows = [
                ("panel.changes_title", _changes(status)),
                ("panel.tests", _tests(status)),
                ("panel.last_commit", None),
                ("panel.github", _github(status)),
                ("panel.branch", style.cyan(status.branch)),
                *rows,
            ]
        else:
            rows += [("panel.tests", _tests(status)), ("panel.git", style.gray(t("panel.no_git")))]
        if command := start_command(status):
            rows.append(("panel.starts_with", command))
        names = max(width(t(name)) for name, _ in rows) + 2
        said = ((t(name), last_commit(status, room - names) if text is None else text) for name, text in rows)
        return [style.gray(pad(name[:1].upper() + name[1:], names)) + cut(text, room - names) for name, text in said]

    def whole(self, columns, title, height=0):
        """Everything: a row for each fact and, beside them, the map of activity."""
        side = self._map_room(columns)
        if not side:
            return cards.card(self._facts(columns - cards.EDGES), columns, title, height=height)
        room = columns - side - cards.GAP
        gap = "  " if side > SMALL_MAP + cards.EDGES else " "
        name = t("panel.activity_title", n=ACTIVITY_WEEKS)
        left = cards.card(self._facts(room - cards.EDGES), room, title, height=9)
        right = cards.card(map_rows(self.status.activity, self.today, gap=gap), side, name, height=len(left))
        return cards.beside((left, room), (right, side))
