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
from orbit.ui.screen import MOVES, Frame, Screen
from orbit.ui.scrollbar import Bar
from orbit.ui.text import cut, pad, sanitize, width, window

READERS, BACK, TILT_STEP = 4, "back", 4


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
        self.top = self.left_out = 0  # the first commit of the day in view, and the columns of them out of view
        self.unread, self.ready = queue.SimpleQueue(), queue.SimpleQueue()
        self.left = len(projects)
        self.since = self.today - datetime.timedelta(days=self.today.weekday() + 7 * 52)
        for project in projects:
            self.unread.put(project)
        for _ in range(min(READERS, self.left)):
            threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            try:
                project = self.unread.get_nowait()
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
        moved, wake = self.marquee.tick(now)
        return changed or moved, now + 0.05 if self.left else wake

    def moves(self, key):
        return key.name in MOVES and key.name not in ("tab", "end")

    def lets_go(self):
        return True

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
        self.day, self.top, self.left_out = max(self.since, min(self.today, day)), 0, 0

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            self.scroll_to(self.top - mouse.wheel)
            return
        target = frame.zone_at(line, mouse.x)
        self.on_back = target == BACK
        if mouse.kind == "press" and self.on_back:
            self.finish()
        elif mouse.kind == "press" and isinstance(target, datetime.date):
            self._mark(target)

    def scroll_to(self, top):
        self.top = top  # the drawing keeps it inside the list

    def slide_to(self, column):
        self.left_out = column
        self.marquee.stop()

    def on_tilt(self, step, mouse):
        self.slide_to(self.left_out + TILT_STEP * step)

    def render(self, columns, rows):
        left, wide = block_of(columns)
        room = wide - cards.EDGES
        weeks = min(53, (room - 2) // 2)
        first = self.today - datetime.timedelta(days=self.today.weekday() + 7 * (weeks - 1))
        total = sum(map(len, self.commits.values()))
        right = style.gray(t("activity.reading", n=self.left) if self.left else t("git.commits", n=total))
        head, air = style.head(t("list.activity"), right=right), [""] if rows > 22 else []
        [back], [place], zones = buttons.footer([t("common.back")], 0 if self.on_back else -1, wide)
        above = [
            head.line(wide),
            *air,
            *cards.card(self._map(first, weeks, room), wide, t("activity.year"), foot=self._facts(room)),
            *air,
        ]
        today = sorted(self.commits.get(self.day, ()))
        most = max(1, rows - len(above) - len(air) - 3)
        listed, cuts = self._commits_of(today, min(most, len(today)), room)
        day = cards.card(listed, wide, self._name_of_day(), active=True)
        lines = [*above, *day, *air, back]
        # The room for a busy day is always kept, so nothing moves when going from one to the next.
        top = max(0, (rows - max(len(lines), len(above) + min(most, 10) + 3 + len(air))) // 2)
        zones = {BACK: place, **zones}
        zones = {key: (top + len(lines) - 1, left + a, left + b) for key, (_, a, b) in zones.items()}
        for weekday in range(7):
            for week in range(weeks):
                date = first + datetime.timedelta(days=7 * week + weekday)
                if date <= self.today:
                    start = left + 4 + week * 2
                    zones[date] = (top + 1 + len(air) + 2 + weekday, start, start + 2)
        row = top + len(above) + 1
        aside = Bar(row + len(listed), left + 2, room, self.widest, room, self.left_out, self.slide_to, lying=True)
        return Frame(
            [""] * top + [" " * left + line for line in lines],
            zones,
            footer=1,
            cuts={key: (row + line, left + a, left + b) for key, (line, a, b) in cuts.items()},
            bars=[Bar(left + wide - 1, row, len(listed), len(today), len(listed), self.top, self.scroll_to), aside],
            still={self.day},
        ).with_way(head, top, left, wide)

    def _commits_of(self, today, shown, room):
        """(the rows in view of the commits of the marked day, the places of the ones that do not fit)."""
        self.widest = 0
        if not today:
            return [style.gray(t("activity.nothing"))], {}
        self.top = max(0, min(self.top, len(today) - shown))
        names = min(26, max(width(project) for _, project, _, _ in today))
        start = 10 + names
        self.widest = start + max(width(sanitize(subject)) for _, _, subject, _ in today)
        self.left_out = max(0, min(self.left_out, self.widest - room))
        rows, cuts = [], {}
        for number, (time, project, subject, _) in enumerate(today[self.top : self.top + shown]):
            begins = f"{style.gray(time)}  {style.cyan(pad(cut(project, names), names))}   "
            if self.left_out:
                rows.append(window(begins + sanitize(subject), self.left_out, room))
                continue
            subject, was_cut = self.fitted(self.top + number, subject, room - start)
            if was_cut:
                cuts[self.top + number] = (number, 0, room + cards.EDGES)
            rows.append(begins + subject)
        return rows, cuts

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
