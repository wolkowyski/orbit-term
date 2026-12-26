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
from orbit.ui import buttons, cards, panel, style
from orbit.ui.menu_look import block_of
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import cut, pad, width

READERS, BACK = 4, "back"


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
        self.keys_help = t("activity.help_bar")
        self.on_back = False  # the mouse is on the button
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
            if (Path(project["folder"]) / ".git").exists():
                found = [
                    (day, (time, project["name"], subject, short))
                    for day, time, subject, short in mine(project["folder"], self.since)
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
        self.on_back = target == BACK
        if mouse.kind == "press" and self.on_back:
            self.finish()
        elif mouse.kind == "press" and target:
            self._mark(target)

    def render(self, columns, rows):
        left, wide = block_of(columns)
        room = wide - cards.EDGES
        weeks = min(53, (room - 2) // 2)
        first = self.today - datetime.timedelta(days=self.today.weekday() + 7 * (weeks - 1))
        total = sum(map(len, self.commits.values()))
        right = style.gray(t("activity.reading", n=self.left) if self.left else t("git.commits", n=total))
        head = [style.head(t("list.activity"), right=right).line(wide), *([""] if rows > 22 else [])]
        year = cards.card(self._map(first, weeks, room), wide, t("activity.year"), foot=self._facts(room))
        today = sorted(self.commits.get(self.day, ()))
        height = max(3, min(rows - len(head) - len(year) - 2, max(len(today) + 2, 10)))
        shown = height - 2
        names = min(26, max((width(project) for _, project, _, _ in today), default=0))
        list_of_day = [
            f"{style.gray(time)}  {style.cyan(pad(cut(project, names), names))}  {subject}"
            for time, project, subject, _ in today[:shown]
        ] or [style.gray(t("activity.nothing"))]
        hidden = style.gray(t("menu.more_below", n=len(today) - shown)) if len(today) > shown else ""
        day = cards.card(
            [cut(line, room) for line in list_of_day],
            wide,
            self._name_of_day(),
            foot=hidden,
            height=height,
            active=True,
        )
        [back], [(_, start, end)] = buttons.draw([t("common.back")], 0 if self.on_back else -1, wide)
        lines = [*head, *year, *day, back, style.help_line()]
        top = max(0, (rows - len(lines)) // 2)
        zones = {BACK: (top + len(lines) - 2, left + start, left + end)}
        for weekday in range(7):
            for week in range(weeks):
                date = first + datetime.timedelta(days=7 * week + weekday)
                if date <= self.today:
                    start = left + 4 + week * 2
                    zones[date] = (top + len(head) + 2 + weekday, start, start + 2)
        return Frame([""] * top + [" " * left + line for line in lines], zones, footer=2)

    def _map(self, first, weeks, room):
        """The months, and a row for each day of the week."""
        rows = [self._months(first, weeks, room)]
        for weekday in range(7):
            cells = []
            for week in range(weeks):
                day = first + datetime.timedelta(days=7 * week + weekday)
                square = " " if day > self.today else panel.square(len(self.commits.get(day, ())))
                cells.append(style.yellow("◆") if day == self.day else square)
            rows.append(style.gray(t("panel.day_initials")[weekday]) + " " + " ".join(cells))
        return rows

    def _facts(self, room):
        """The days in a row, how many had commits and the best one, as many of these as fit."""
        days = set(self.commits)
        facts = [t("activity.streak", n=streak(days, self.today)), t("activity.days", n=len(days))]
        if days:
            best = max(self.commits, key=lambda day: len(self.commits[day]))
            facts.append(t("activity.best", day=best.strftime("%d/%m/%Y"), n=len(self.commits[best])))
        while len(facts) > 1 and width(" · ".join(facts)) > room - 4:
            facts.pop()
        return style.gray(" · ".join(facts))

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
        for day, time, subject, _ in mine(project["folder"], datetime.date.today() - datetime.timedelta(days=7)):
            ui.say(f"{day.strftime('%d/%m')} {time}  {project['name']}  {subject}")
