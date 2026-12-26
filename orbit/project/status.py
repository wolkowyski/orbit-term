"""The state of a project: what it is made with, its branch, unsaved changes, last commits, version and tests. The
list of projects reads several at the same time, so nothing here looks at which project is open or can fail loudly."""

import datetime
import shutil
import time
from pathlib import Path

from orbit import stacks
from orbit.core import test_results
from orbit.git.repo import pathspec
from orbit.git.runner import run
from orbit.i18n import t
from orbit.project import version

ACTIVITY_WEEKS = 12


class Status:
    def __init__(self):
        self.exists = self.has_git = False
        self.stack = None  # the main technology (stacks.Stack), if Orbit knows it
        self.tasks = []
        self.start = (
            ""  # the command that starts it: the one of its settings, one of the user's or the one that was found
        )
        self.branch = ""
        self.changes = 0
        self.commit = self.subject = ""
        self.commit_time = None
        self.version, self.version_from_tag = None, False
        self.tests = None  # (passed, when) of the last run
        self.test_history = []  # the last runs, oldest first (True = passed)
        self.activity = {}  # {date: commits that day} of the last weeks
        self.upstream = ""  # the branch on GitHub this one follows, if any
        self.ahead = self.behind = 0  # commits to upload and to bring


def read(data, today=None):
    folder, status = Path(data["carpeta"]), Status()
    status.exists = folder.is_dir()
    if not status.exists:
        return status
    look = stacks.look(folder)
    status.stack, status.tasks = look.main(), look.tasks
    own = (c["comando"] for c in data["comandos"] if stacks.kind_of(c["nombre"]) == stacks.START)
    status.start = data["inicio"] or next(own, "") or _written(look.first(stacks.START))
    status.tests, status.test_history = test_results.last(data["carpeta"]), test_results.history(data["carpeta"])
    status.version = version.read(data)
    if (folder / ".git").exists() and shutil.which("git"):
        status.has_git = True
        _read_branch_and_changes(status, data)
        _read_commits(status, folder, today)
        if not status.version:
            status.version = run("describe", "--tags", "--abbrev=0", cwd=folder).out or None
            status.version_from_tag = status.version is not None
    return status


def _written(task):
    if task is None:
        return ""
    command = task.command if isinstance(task.command, str) else " ".join(task.command)
    return f"{task.folder}/ {command}" if task.folder else command


def _read_branch_and_changes(status, data):
    """One question to Git answers the branch, the branch it follows, what is left to upload or bring, and how many
    files changed."""
    status.branch = t("git.no_branch")
    for line in run("status", "--porcelain=v2", "--branch", *pathspec(data), cwd=data["carpeta"]).lines:
        if not line.startswith("# "):
            status.changes += 1
        elif line.startswith("# branch.head ") and line != "# branch.head (detached)":
            status.branch = line[len("# branch.head ") :]
        elif line.startswith("# branch.upstream "):
            status.upstream = line[len("# branch.upstream ") :]
        elif line.startswith("# branch.ab "):
            ahead, behind = line.split()[-2:]
            status.ahead, status.behind = int(ahead), -int(behind)


def _read_commits(status, folder, today):
    """The commits of the last weeks (for the activity map) and the last one, however old it is."""
    start = first_day(today)
    fields = "--format=%h%x1f%ct%x1f%s"
    recent = (
        run("log", f"--since={start.isoformat()} 00:00", fields, cwd=folder).lines
        or run("log", "-1", fields, cwd=folder).lines
    )
    for number, line in enumerate(recent):
        commit, stamp, subject = (line.split("\x1f", 2) + ["", ""])[:3]
        when = float(stamp) if stamp.isdigit() else None
        if number == 0:
            status.commit, status.commit_time, status.subject = commit, when, subject
        day = datetime.date.fromtimestamp(when) if when is not None else None
        if day and day >= start:
            status.activity[day] = status.activity.get(day, 0) + 1


def first_day(today=None, weeks=ACTIVITY_WEEKS):
    """The Monday that starts the activity map: `weeks` weeks ending with the current one."""
    today = today or datetime.date.today()
    return today - datetime.timedelta(days=today.weekday() + 7 * (weeks - 1))


def ago(stamp, now=None):
    """«hace 5 min», «hace 3 h», «ayer», «hace 4 días»... in the user's language."""
    seconds = max(0, (now if now is not None else time.time()) - stamp)
    if seconds < 60:
        return t("panel.just_now")
    if seconds < 3600:
        return t("panel.minutes_ago", n=int(seconds // 60))
    if seconds < 86400:
        return t("panel.hours_ago", n=int(seconds // 3600))
    days = int(seconds // 86400)
    if days == 1:
        return t("panel.yesterday")
    if days < 60:
        return t("panel.days_ago", n=days)
    return t("panel.months_ago", n=days // 30) if days < 365 else t("panel.years_ago")
