"""What the project's panel shows: branch, unsaved changes, last commit, version and the last tests run.
Everything is read in one go when the project's menu opens, and nothing here can fail loudly."""
import shutil
import time
from dataclasses import dataclass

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
    tests: tuple = None       # (passed, when) or None


def read():
    status = Status(version=read_version(), tests=test_results.last(P.current.folder_text))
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
    return status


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
