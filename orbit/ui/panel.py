"""The project's state at the top of its menu, drawn as a board: unsaved changes, the last tests runs, the last commit
and GitHub on the left, and a map of the commits of the last weeks on the right (like GitHub's). In a short window
(or as plain text) it folds into two rows."""

import datetime

from orbit.i18n import t
from orbit.project.status import ACTIVITY_WEEKS, ago, first_day
from orbit.ui import style
from orbit.ui.text import cut, pad, width

TALL_ENOUGH = 34  # rows the window needs for the full board; fewer, and it folds
MAP = 2 + 3 * ACTIVITY_WEEKS - 1  # width of the map: the initial of the day and a square per week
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


def _tests(status):
    if status.tests is None:
        return style.gray(t("panel.tests_never"))
    passed, when = status.tests
    text = t("panel.tests_passed" if passed else "panel.tests_failed", when=ago(when))
    dots = " " + "".join(style.green("●") if ok else style.red("●") for ok in status.test_history)
    return (style.green("✔ " + text) if passed else style.red("✘ " + text)) + dots


def _changes(status):
    if status.changes:
        return style.yellow("● " + t("panel.changes", n=status.changes))
    return style.green("✔ " + t("panel.no_changes"))


def _commit(status, room):
    if not status.commit:
        return style.gray(t("panel.no_commits"))
    return style.yellow(status.commit) + " " + cut(status.subject, max(4, room - width(status.commit) - 1))


def _github(status):
    if not status.upstream:
        return style.gray(t("panel.github_none"))
    parts = [style.cyan(t("panel.github_ahead", n=status.ahead))] if status.ahead else []
    parts += [style.yellow(t("panel.github_behind", n=status.behind))] if status.behind else []
    return "  ".join(parts) or style.green("✔ " + t("panel.github_synced", name=status.upstream))


def board(status, rows, today=None):
    """The state of a project for a window of `rows` rows, as a part of a menu's header (a function of its width)."""

    def lines(columns):
        if not status.has_git:
            return [style.gray(t("panel.no_git")) + "   " + _tests(status), ""]
        if rows < TALL_ENOUGH or columns < 2 * MAP:
            first = "   ".join([_changes(status), _github(status), _tests(status)])
            when = f"  {ago(status.commit_time)}" if status.commit_time else ""
            return [cut(first, columns), _commit(status, columns - width(when)) + style.gray(when), ""]
        room = columns - MAP - 4
        when = f" · {ago(status.commit_time)}" if status.commit_time else ""
        left = [
            style.section(t("panel.changes_title").upper()),
            _changes(status),
            "",
            style.section(t("panel.tests").upper()),
            _tests(status),
            "",
            style.section((t("panel.last_commit") + when).upper()),
            _commit(status, room),
            "",
            style.section(t("panel.github").upper()),
            _github(status),
        ]
        right = [
            style.section(t("panel.activity_title", n=ACTIVITY_WEEKS).upper()),
            "",
            *map_rows(status.activity, today),
        ]
        right += [""] * (len(left) - len(right))
        return [*(pad(cut(a, room), room) + "    " + b for a, b in zip(left, right, strict=True)), ""]

    return lines
