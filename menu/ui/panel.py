"""The project's panel at the top of a project's menu, drawn as a board: unsaved changes, the last tests runs, the
last commit and GitHub on the left, and a map of the commits of the last weeks on the right (like GitHub's).
In a short window (or as plain text) it folds into four rows with a one-line activity graph."""
import datetime

from menu.i18n import t
from menu.project.status import ago, first_day, ACTIVITY_WEEKS
from menu.ui import style
from menu.ui.text import cut, width

WIDTH = 66
LEFT = 31          # width of the left column of the board
TALL_ENOUGH = 30   # rows the window needs for the full board; fewer, and the panel folds
LEVELS = "·░▒▓█"   # commits in a day: none, 1, 2-3, 4-6, 7 or more
SPARK = "▁▂▃▄▅▆▇█"


def _pad(text, size):
    text = cut(text, size) if width(text) > size else text
    return text + " " * (size - width(text))


def level(count):
    return 0 if count <= 0 else 1 if count == 1 else 2 if count <= 3 else 3 if count <= 6 else 4


def heat_cell(count):
    char = LEVELS[level(count)]
    return style.gray(char) if count <= 0 else style.green(char)


def heat_rows(activity, today=None, weeks=ACTIVITY_WEEKS):
    """Seven rows (Monday to Sunday), one column per week, the newest on the right. Days still to come are
    left blank."""
    today = today or datetime.date.today()
    start = first_day(today, weeks)
    initials = t("panel.day_initials")
    rows = []
    for weekday in range(7):
        cells = []
        for week in range(weeks):
            day = start + datetime.timedelta(days=7 * week + weekday)
            cells.append(" " if day > today else heat_cell(activity.get(day, 0)))
        rows.append(style.gray(initials[weekday] if weekday < len(initials) else " ") + " " + " ".join(cells))
    return rows


def spark(activity, today=None, weeks=ACTIVITY_WEEKS):
    """One character per week, as tall as the week's commits compared with the busiest week."""
    today = today or datetime.date.today()
    start = first_day(today, weeks)
    totals = [0] * weeks
    for day, count in activity.items():
        week = (day - start).days // 7
        if 0 <= week < weeks:
            totals[week] += count
    top = max(totals) or 1
    return "".join(style.gray(SPARK[0]) if n == 0 else style.green(SPARK[min(7, max(1, round(n / top * 7)))])
                   for n in totals)


def test_dots(history):
    return "".join(style.green("●") if ok else style.red("●") for ok in history)


def _tests_text(status):
    if status.tests is None:
        return style.gray("· " + t("panel.tests_never"))
    passed, when = status.tests
    text = t("panel.tests_passed" if passed else "panel.tests_failed", when=ago(when))
    return style.green("✔ " + text) if passed else style.red("✘ " + text)


def _changes_text(status):
    if status.changes:
        return style.yellow("● " + t("panel.changes", n=status.changes))
    return style.green("● " + t("panel.no_changes"))


def _when(status):
    return f" · {ago(status.commit_time)}" if status.commit and status.commit_time else ""


def _commit_text(status, room, with_time=True):
    if not status.commit:
        return style.gray(t("panel.no_commits"))
    when = _when(status) if with_time else ""
    rest = room - width(status.commit) - 1 - width(when)
    return style.yellow(status.commit) + " " + cut(status.subject, max(4, rest)) + style.gray(when)


def _github_text(status):
    if not status.upstream:
        return style.gray(t("panel.github_none"))
    parts = []
    if status.ahead:
        parts.append(style.cyan(t("panel.github_ahead", n=status.ahead)))
    if status.behind:
        parts.append(style.yellow(t("panel.github_behind", n=status.behind)))
    return "  ".join(parts) if parts else style.green(t("panel.github_synced", name=status.upstream))


def _title(status, name):
    right = []
    if status.has_git:
        right.append(style.cyan(status.branch))
    version = status.version or t("panel.no_version")
    right.append(version + (style.gray(" " + t("panel.from_tag")) if status.version_from_tag else ""))
    right_text = style.gray(" · ").join(right)
    room = WIDTH - width(right_text) - 2
    return " " + style.cyan(_pad(name, room)) + " " + right_text


def _label(key):
    return style.gray(t(key).upper())


def board(status, name, today=None):
    rule = style.gray("─" * WIDTH)
    dots = ("  " + test_dots(status.test_history)) if status.test_history else ""
    if not status.has_git:
        return [_title(status, name), rule, " " + style.gray(t("panel.no_git")), " " + _tests_text(status) + dots,
                rule]
    left = [_label("panel.changes_title"), _changes_text(status), _label("panel.tests") + dots, _tests_text(status),
            _label("panel.last_commit") + style.gray(_when(status)), _commit_text(status, LEFT, with_time=False),
            _label("panel.github"), _github_text(status)]
    right = [style.gray(t("panel.activity_title", n=ACTIVITY_WEEKS).upper()), *heat_rows(status.activity, today)]
    body = [" " + _pad(a, LEFT) + "  " + b for a, b in zip(left, right)]
    return [_title(status, name), rule, *body, rule]


def compact(status, name, today=None):
    if not status.has_git:
        return board(status, name, today)
    rule = style.gray("─" * WIDTH)
    dots = (" " + test_dots(status.test_history)) if status.test_history else ""
    first = "   ".join([_changes_text(status), _tests_text(status) + dots, _github_text(status)])
    activity = (style.gray(t("panel.activity_word") + " ") + spark(status.activity, today)
                + style.gray("  " + t("panel.weeks", n=ACTIVITY_WEEKS)))
    return [_title(status, name), rule, " " + first, " " + _commit_text(status, WIDTH - 2), " " + activity, rule]


def draw(status, name, rows=None, today=None):
    """The panel for a window of `rows` rows (None: plain text, which gets the folded panel)."""
    lines = board(status, name, today) if rows is not None and rows >= TALL_ENOUGH else compact(status, name, today)
    return [_pad(line, WIDTH) for line in lines]   # all as wide, so the menu centers them as one block
