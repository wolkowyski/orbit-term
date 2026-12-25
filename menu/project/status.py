"""What the project's panel shows: branch, unsaved changes, last commit, version and the last tests run.
Everything is read in one go when the project's menu opens, and nothing here can fail loudly."""
import datetime
import shutil
import time
from dataclasses import dataclass, field

from menu.core import project as P
from menu.core import test_results
from menu.git.repo import pathspec
from menu.git.runner import run
from menu.i18n import t
from menu.project.version_notes import read_version


@dataclass
class Status:
    has_git: bool = False
    branch: str = ""
    changes: int = 0
    commit: str = ""          # short hash
    subject: str = ""
    commit_time: float = None
    version: str = None
    version_from_tag: bool = False
    tests: tuple = None       # (passed, when) or None
    test_history: list = field(default_factory=list)   # the last runs, oldest first (True = passed)
    activity: dict = field(default_factory=dict)       # {date: commits that day} for the last weeks
    upstream: str = ""        # the branch on GitHub this one follows, if any
    ahead: int = 0            # commits to upload
    behind: int = 0           # commits to bring


ACTIVITY_WEEKS = 12


def read(today=None):
    key = P.current.folder_text
    status = Status(version=read_version(), tests=test_results.last(key), test_history=test_results.history(key))
    if not (P.folder() / ".git").exists() or not shutil.which("git"):
        return status
    status.has_git = True
    _read_branch_and_changes(status)
    _read_commits(status, today)
    if not status.version:
        status.version = run("describe", "--tags", "--abbrev=0").out or None
        status.version_from_tag = status.version is not None
    return status


def _read_branch_and_changes(status):
    """One question to Git answers the branch, the branch it follows, what is left to upload or bring, and how many
    files changed."""
    status.branch = t("git.no_branch")
    for line in run("status", "--porcelain=v2", "--branch", *pathspec()).lines:
        if not line.startswith("# "):
            status.changes += 1
        elif line.startswith("# branch.head ") and line != "# branch.head (detached)":
            status.branch = line[len("# branch.head "):]
        elif line.startswith("# branch.upstream "):
            status.upstream = line[len("# branch.upstream "):]
        elif line.startswith("# branch.ab "):
            ahead, behind = line.split()[-2:]
            status.ahead, status.behind = int(ahead), -int(behind)


def _read_commits(status, today):
    """The commits of the last weeks (for the activity map) and the last one, however old it is."""
    start = first_day(today)
    fields = "--format=%h%x1f%ct%x1f%s"
    recent = run("log", f"--since={start.isoformat()} 00:00", fields).lines or run("log", "-1", fields).lines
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
    return t("panel.yesterday") if days == 1 else t("panel.days_ago", n=days)
