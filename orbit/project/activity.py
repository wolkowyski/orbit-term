"""What you did in all your projects: a year of commits as a map, and the ones of the marked day. Good to remember what
to say in the morning meeting."""

import datetime
import queue
import threading
from pathlib import Path

from orbit import ui
from orbit.core import project as P
from orbit.git.runner import run
from orbit.i18n import t
from orbit.ui import panel, style
from orbit.ui.menu_screen import block_of
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import cut, pad, width

READERS = 4


def mine(folder, since):
    """[(date, time, subject, short hash)] of the user's own commits in a repository, in any branch."""
    who = [run("config", key, cwd=folder).out for key in ("user.email", "user.name")]
    authors = [f"--author={name}" for name in who if name]
    if not authors:
        return []
    found = []
    for line in run(
        "log",
        "--branches",
        "--no-merges",
        "--fixed-strings",
        *authors,
        f"--since={since.isoformat()} 00:00",
        "--format=%at%x1f%h%x1f%s",
        cwd=folder,
    ).lines:
        stamp, short, subject = (line.split("\x1f", 2) + ["", ""])[:3]
        if stamp.isdigit():
            when = datetime.datetime.fromtimestamp(int(stamp))
            if when.date() >= since:
                found.append((when.date(), when.strftime("%H:%M"), subject, short))
    return found


def streak(days, today):
    """Days in a row with commits, up to today (or yesterday, if today has none yet)."""
    day, total = today if today in days else today - datetime.timedelta(days=1), 0
    while day in days:
        total, day = total + 1, day - datetime.timedelta(days=1)
    return total


class ActivityScreen(Screen):
    """Closes with Esc. The arrows move the marked day."""

    def __init__(self, projects, today=None):
        super().__init__()
        self.today = self.day = today or datetime.date.today()
        self.commits = {}  # {date: [(time, project, subject, short hash)]}
        self.session = None
        self.waiting, self.ready = queue.SimpleQueue(), queue.SimpleQueue()
        self.left = len(projects)
        self.since = self.today - datetime.timedelta(days=self.today.weekday() + 7 * 52)
        for project in projects:
            self.waiting.put(project)
        for _ in range(min(READERS, self.left)):
            threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            try:
                project = self.waiting.get_nowait()
            except queue.Empty:
                return
            found = []
            if (Path(project["carpeta"]) / ".git").exists():
                found = [
                    (day, (time, project["nombre"], subject, short))
                    for day, time, subject, short in mine(project["carpeta"], self.since)
                ]
            self.ready.put(found)

    def tick(self, now):
        changed = False
        while not self.ready.empty():
            changed = True
            self.left -= 1
            for day, commit in self.ready.get():
                same_day = self.commits.setdefault(day, [])
                if all(commit[3] != other[3] for other in same_day):  # two copies of the same repository
                    same_day.append(commit)
        return changed, now + 0.05 if self.left else None

    def on_key(self, key):
        super().on_key(key)
        steps = {"left": -7, "right": 7, "up": -1, "down": 1, "pageup": -28, "pagedown": 28}
        if key.name in ("esc", "enter"):
            self.finish()
        elif key.name == "home":
            self.day = self.today
        elif key.name in steps:
            self._mark(self.day + datetime.timedelta(days=steps[key.name]))

    def _mark(self, day):
        self.day = max(self.since, min(self.today, day))

    def on_mouse(self, mouse, line, frame):
        target = hit(frame.zones, line, mouse.x)
        if mouse.kind == "press" and target:
            self._mark(target)

    def render(self, columns, rows):
        left, wide = block_of(columns)
        weeks = min(53, (wide - 2) // 2)
        gap = " " if weeks * 2 <= wide - 2 else ""
        first = self.today - datetime.timedelta(days=self.today.weekday() + 7 * (weeks - 1))
        total = sum(map(len, self.commits.values()))
        right = style.gray(t("activity.reading", n=self.left) if self.left else t("git.commits", n=total))
        lines = [*style.head(t("list.activity"), right=right)(wide), self._months(first, weeks, wide)]
        zones = {}
        for weekday in range(7):
            cells = style.gray(t("panel.day_initials")[weekday]) + " "
            for week in range(weeks):
                day = first + datetime.timedelta(days=7 * week + weekday)
                if day <= self.today:
                    start = left + 2 + week * (1 + len(gap))
                    zones[day] = (len(lines), start, start + 1 + len(gap))
                square = " " if day > self.today else panel.square(len(self.commits.get(day, ())))
                cells += (style.yellow("◆") if day == self.day else square) + gap
            lines.append(cells)
        days = set(self.commits)
        best = max(self.commits, key=lambda day: len(self.commits[day]), default=None)
        facts = [t("activity.streak", n=streak(days, self.today)), t("activity.days", n=len(days))]
        if best:
            facts.append(t("activity.best", day=best.strftime("%d/%m/%Y"), n=len(self.commits[best])))
        today = sorted(self.commits.get(self.day, ()))
        lines += ["", style.gray(cut(" · ".join(facts), wide)), "", style.section(self._name_of_day().upper(), wide)]
        room = max(1, rows - len(lines) - 3)
        names = min(26, max((width(project) for _, project, _, _ in today), default=0))
        lines += [
            cut(f"{style.gray(time)}  {style.cyan(pad(cut(project, names), names))}  {subject}", wide)
            for time, project, subject, _ in today[:room]
        ] or [style.gray(t("activity.nothing"))]
        if len(today) > room:
            lines[-1] = style.gray(t("menu.more_below", n=len(today) - room + 1))
        lines += ["", style.keys(t("activity.help_bar"))]
        return Frame([" " * left + line for line in lines], zones, footer=2)

    def _months(self, first, weeks, wide):
        names, line, last = t("activity.months").split(), "  ", None
        for week in range(weeks):
            month = (first + datetime.timedelta(days=7 * week)).month
            column = 2 + week * 2
            if month != last and column >= len(line):
                line = line.ljust(column) + names[month - 1] + " "
            last = month
        return style.gray(cut(line, wide, ""))

    def _name_of_day(self):
        name = t("history.weekdays").split()[self.day.weekday()]
        return f"{name} {self.day.strftime('%d/%m/%Y')} · " + t("git.commits", n=len(self.commits.get(self.day, ())))


def show():
    screen = ActivityScreen(P.projects)
    if ui.current().full_screen:
        ui.current().run(screen)
        return
    for project in P.projects:
        for day, time, subject, _ in mine(project["carpeta"], datetime.date.today() - datetime.timedelta(days=7)):
            ui.say(f"{day.strftime('%d/%m')} {time}  {project['nombre']}  {subject}")
