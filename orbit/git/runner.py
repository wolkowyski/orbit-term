"""Running Git in the open project's folder, and putting its common messages into the user's language."""

import os
import re
import subprocess
from typing import NamedTuple

from orbit import ui
from orbit.core import project as P
from orbit.i18n import t
from orbit.ui import style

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
            line = re.sub(pattern, lambda m, key=key: t(key, n=m.group(1) if m.re.groups else ""), line)
        lines.append(line)
    return "\n".join(lines)


def translate_error(text):
    for english, key in _ERRORS:
        if english.lower() in text.lower():
            return t(key)
    return text


def command(args, colors=False):
    """The full Git command. core.quotepath=off: names with accents come out as they are. With `colors`, Git
    paints with the menu's palette."""
    prefix = ["-c", "core.quotepath=off", "-c", "advice.addIgnoredFile=false"]
    if colors and style.enabled():
        prefix += style.git_color_args()
    return ["git", *prefix, *args]


def environment(**more):
    """Git speaks in English: Orbit recognizes its messages and says them in the user's language."""
    return {**os.environ, "LC_ALL": "C.UTF-8", "LANGUAGE": "en", **more}


class Result(NamedTuple):
    """What a Git command gave. `out` is its normal output, only when it worked ("" if it failed), so an
    error message can never be taken for data. `error` is the message when it failed."""

    ok: bool
    out: str
    error: str

    @property
    def lines(self):
        return self.out.split("\n") if self.out else []

    @property
    def words(self):
        return self.out.split()


def _execute(args, colors=False, cwd=None, given=None):
    return subprocess.run(
        command(args, colors),
        cwd=cwd or P.folder(),
        env=environment(),
        capture_output=True,
        input=given,
        stdin=None if given is not None else subprocess.DEVNULL,
    )


def text_of(raw):
    return raw.decode("utf-8", "replace").replace("\r\n", "\n")


def result_of(code, output, errors, show=False):
    """A Result from what a finished Git command left."""
    ok, output = code == 0, text_of(output)
    full = (output + text_of(errors)).strip()
    if show and ok:
        ui.say(translate_output(full) if full else style.gray(t("git.no_output")))
    elif show and full:
        ui.say(style.red(translate_error(full)))
    return Result(ok, output.strip() if ok else "", "" if ok else translate_error(full))


def run(*args, show=False, cwd=None, names=None):
    """Runs Git in the project folder. With `show`, what Git says goes to the screen (translated). `names`: files
    the command works on; they go through its input, because Windows limits how long a command can be."""
    given = None
    if names is not None:
        args = (*args, "--pathspec-from-file=-", "--pathspec-file-nul")
        given = "\0".join(f":(literal){name}" for name in names).encode("utf-8", "surrogateescape")
    try:
        done = _execute(args, colors=show, cwd=cwd, given=given)
    except OSError as error:
        message = t("git.cannot_run", error=error)
        if show:
            ui.say(style.red(message))
        return Result(False, "", message)
    return result_of(done.returncode, done.stdout, done.stderr, show)


def file_names(*args, cwd=None):
    """The files a command lists (with -z, the only way in which Git gives every name exactly as it is: otherwise
    one with quotes or a backslash comes disguised and cannot be found on the disk)."""
    try:
        done = _execute([*args[:1], "-z", *args[1:]], cwd=cwd)
    except OSError:
        return []
    return [n for n in done.stdout.decode("utf-8", "surrogateescape").split("\0") if n] if done.returncode == 0 else []


def ignored(names, cwd=None):
    """Which of those files or folders Git ignores."""
    if not names:
        return set()
    try:
        done = _execute(
            ["check-ignore", "-z", "--stdin"], cwd=cwd, given="\0".join(names).encode("utf-8", "surrogateescape")
        )
    except OSError:
        return set()
    return set(done.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""}


def text_lines(*args, colors=False):
    """Git's output as lines, for showing it."""
    try:
        done = _execute(args, colors)
    except OSError as error:
        return [t("git.cannot_run", error=error)]
    return text_of(done.stdout + done.stderr).rstrip("\n").split("\n")


def colored_lines(*args):
    return text_lines(*args, colors=True)
