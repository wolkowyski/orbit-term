"""What the project's panel shows: branch, unsaved changes, last commit, version and the last tests run.
Everything is read in one go when the project's menu opens, and nothing here can fail loudly."""
import datetime
import shutil
import time
from dataclasses import dataclass, field

from menu.core import project as P
from menu.core import test_results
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
    status.branch = run("branch", "--show-current").out or t("git.no_branch")
    status.changes = len(run("status", "--porcelain").lines)
    last = run("log", "-1", "--format=%h%x1f%ct%x1f%s")
    if last.ok and last.out:
        commit, stamp, subject = (last.out.split("\x1f") + ["", ""])[:3]
        status.commit, status.subject = commit, subject
        status.commit_time = float(stamp) if stamp.isdigit() else None
    if not status.version:
        tag = run("describe", "--tags", "--abbrev=0")
        if tag.ok and tag.out:
            status.version, status.version_from_tag = tag.out, True
    status.activity = activity(today)
    upstream = run("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.ok and upstream.out:
        status.upstream = upstream.out
        counts = run("rev-list", "--left-right", "--count", "@{u}...HEAD").words
        if len(counts) == 2 and all(c.isdigit() for c in counts):
            status.behind, status.ahead = int(counts[0]), int(counts[1])
    return status


def first_day(today=None, weeks=ACTIVITY_WEEKS):
    """The Monday that starts the activity map: `weeks` weeks ending with the current one."""
    today = today or datetime.date.today()
    return today - datetime.timedelta(days=today.weekday() + 7 * (weeks - 1))


def activity(today=None, weeks=ACTIVITY_WEEKS):
    """{date: number of commits} of the current branch since first_day, in the computer's own time."""
    start = first_day(today, weeks)
    counts = {}
    for stamp in run("log", f"--since={start.isoformat()} 00:00", "--format=%ct").words:
        if stamp.isdigit():
            day = datetime.date.fromtimestamp(int(stamp))
            if day >= start:
                counts[day] = counts.get(day, 0) + 1
    return counts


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
