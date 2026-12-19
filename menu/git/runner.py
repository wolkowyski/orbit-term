"""Running Git in the open project's folder, and putting its common messages into the user's language."""
import re
import subprocess
from typing import NamedTuple

from menu import ui
from menu.core import project as P
from menu.i18n import t
from menu.ui import style

# Phrases Git shows when an action goes well. They change only on screen; Git itself does not change.
_OUTPUT = [
    (r"Initialized empty Git repository in .*", "git_output.initialized"),
    (r"\(root-commit\)", "git_output.root_commit"),
    (r"(\d+) files? changed", "git_output.files_changed"),
    (r"(\d+) insertions?\(\+\)", "git_output.insertions"),
    (r"(\d+) deletions?\(-\)", "git_output.deletions"),
    (r"create mode \d+ (.+)", "git_output.create_mode"),
    (r"delete mode \d+ (.+)", "git_output.delete_mode"),
    (r"On branch (.+)", "git_output.on_branch"),
    (r"No commits yet", "git_output.no_commits_yet"),
    (r"Untracked files:", "git_output.untracked"),
    (r"nothing added to commit but untracked files present.*", "git_output.only_untracked"),
    (r"nothing to commit, working tree clean", "git_output.nothing_to_commit"),
    (r"Switched to a new branch '(.+)'", "git_output.switched_new"),
    (r"Switched to branch '(.+)'", "git_output.switched"),
    (r"Deleted branch (\S+) \(was", "git_output.deleted_branch"),
    (r"Already up to date\.", "git_output.up_to_date"),
]
_ERRORS = [
    ("does not have any commits yet", "git_error.no_commits_branch"),
    ("bad revision", "git_error.no_commit"),
    ("unknown revision", "git_error.no_commit"),
    ("ambiguous argument", "git_error.no_commit"),
    ("not a git repository", "git_error.not_repository"),
    ("nothing to commit", "git_error.nothing_to_commit"),
    ("already exists", "git_error.already_exists"),
    ("not a valid branch name", "git_error.bad_branch_name"),
    ("is not a valid", "git_error.bad_name"),
    ("Permission denied", "git_error.permission"),
]


def translate_output(text):
    """Git's usual phrases in the user's language, line by line."""
    lines = []
    for line in text.splitlines():
        for pattern, key in _OUTPUT:
            line = re.sub(pattern, t(key).replace("{n}", r"\1"), line)
        lines.append(line)
    return "\n".join(lines)


def translate_error(text):
    for english, key in _ERRORS:
        if english.lower() in text.lower():
            return t(key)
    return text


def command(args, colors):
    """The full Git command. core.quotepath=off: names with accents come out as they are. With `colors`, Git
    paints with the menu's palette."""
    prefix = ["-c", "core.quotepath=off", "-c", "advice.addIgnoredFile=false"]
    if colors and style.enabled():
        prefix += style.git_color_args()
    return ["git", *prefix, *args]


class Result(NamedTuple):
    """What a Git command gave. `out` is its normal output, only when it worked ("" if it failed), so an
    error message can never be taken for data. `error` is the message when it failed."""
    ok: bool
    out: str
    error: str

    @property
    def lines(self):
        return self.out.splitlines() if self.ok and self.out else []

    @property
    def words(self):
        return self.out.split() if self.ok else []


def run(*args, show=False, colors=None, cwd=None, env=None):
    """Runs Git in the project folder. With `show`, what Git says goes to the screen (translated)."""
    colors = show if colors is None else colors
    try:
        result = subprocess.run(command(args, colors), cwd=cwd or P.folder(), capture_output=True, text=True,
                                encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL)
    except OSError as error:
        message = t("git.cannot_run", error=error)
        if show:
            ui.say(style.red(message))
        return Result(False, "", message)
    full = (result.stdout + result.stderr).strip()
    ok = result.returncode == 0
    if show:
        if ok:
            ui.say(translate_output(full) if full else style.gray(t("git.no_output")))
        elif full:
            ui.say(style.red(translate_error(full)))
    return Result(ok, result.stdout.strip() if ok else "", "" if ok else translate_error(full))


def colored_lines(*args):
    """Git's output (with colors) as lines, for showing it."""
    try:
        result = subprocess.run(command(args, True), cwd=P.folder(), capture_output=True, text=True,
                                encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    except OSError as error:
        return [t("git.cannot_run", error=error)]
    return (result.stdout + result.stderr).splitlines()
