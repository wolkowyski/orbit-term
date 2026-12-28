"""Choosing a commit or a branch from a list."""

from orbit import constants as C
from orbit import ui
from orbit.core import project as P
from orbit.git import repo
from orbit.git.runner import run
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import Entry, back, item

SUBJECT_ROOM = 48  # longest subject shown whole, so the label does not cover the date


def choose_commit(title, branch_only=False, note=None, marked=None):
    """The latest commits as buttons. Returns the full hash of the chosen one, or None.

    branch_only: only this branch's commits can be chosen (see repo.branch_own_commits); the others are gray
    and without a number. Otherwise every branch is listed; other branches' commits are gray but can be chosen
    (to look at them). marked: the one that is marked at first."""
    scope = ["HEAD"] if branch_only else repo.EVERY_BRANCH
    result = run("log", *scope, f"-{C.COMMIT_LIMIT}", "--format=%H\t%h\t%ad\t%s\t%D", C.GIT_DATE)
    if not result.lines:
        ui.say(t("git.no_commits_yet"))
        return None
    outside = set() if branch_only else repo.commits_outside()
    of_branch = repo.branch_own_commits() if branch_only else set()
    current = repo.current_branch()
    entries, choosable = [], []
    for line in result.lines:
        full, short, date, subject, refs = (line.split("\t", 4) + [""] * 5)[:5]
        shown = subject if len(subject) <= SUBJECT_ROOM else subject[: SUBJECT_ROOM - 3] + "..."
        label, whole = f"{short}  {shown}", f"{short}  {subject}"
        other = (full not in of_branch) if branch_only else repo.is_other_branch(full, refs, outside, current)
        if other and branch_only:
            entries.append(
                Entry(label=label, full=whole, extra=style.gray(t("git.other_branch_date", date=date)), gray=True)
            )
            continue
        choosable.append(full)
        number = str(len(choosable))
        if other:
            entries.append(
                Entry(
                    key=number,
                    label=label,
                    full=whole,
                    gray=True,
                    extra=style.gray(t("git.other_branch_date", date=date)),
                )
            )
        else:
            entries.append(item(number, label, style.gray(date) + repo.color_refs(refs, current), full=whole))
    entries.append(back(t("common.cancel")))
    header = [style.head(P.current.name, title)]
    if note:
        header += ui.hint(note)
    focus = str(choosable.index(marked) + 1) if marked in choosable else None
    choice = ui.menu(entries, header=header, focus=focus, numbers=True, asks=True)
    return None if choice == "0" else choosable[int(choice) - 1]


def choose_branch(title, exclude_current=False, keep=None, empty_message=None):
    current = repo.current_branch()
    branches = [b for b in repo.list_branches() if not (exclude_current and b == current) and (keep is None or keep(b))]
    if not branches:
        ui.say(empty_message or t("git.no_other_branches"))
        return None
    entries = [
        item(str(i), name, style.green(t("git.you_are_here")) if name == current else "")
        for i, name in enumerate(branches, 1)
    ]
    entries.append(back(t("common.cancel")))
    choice = ui.menu(entries, header=[style.head(P.current.name, title)], numbers=True, asks=True)
    return None if choice == "0" else branches[int(choice) - 1]


def new_branch_validator(empty_does):
    """Checks a new branch name. `empty_does` says what an empty Enter does (in the warning)."""

    def validate(value):
        if value.startswith("-") or not run("check-ref-format", "--branch", value).ok:
            raise ValueError(t("git.branch_name_invalid", empty_does=empty_does))
        if run("show-ref", "--verify", "--quiet", f"refs/heads/{value}").ok:
            raise ValueError(t("git.branch_exists", name=value, empty_does=empty_does))
        return value

    return validate
