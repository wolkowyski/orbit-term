"""Branches (see, create, switch, merge, delete) and deleting the whole repository."""

import time

from orbit import ui
from orbit.core import files
from orbit.core import project as P
from orbit.git import history, repo
from orbit.git.pickers import choose_branch, new_branch_validator
from orbit.git.runner import file_names, run
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.text import pad, width


def show_branches():
    current = repo.current_branch()
    names = repo.list_branches()
    room = max((width(n) for n in names), default=20)  # the name column: the longest one decides
    tips = dict(
        line.split("\t", 1)
        for line in run(
            "for-each-ref", "--format=%(refname:short)%09%(objectname:short) %(contents:subject)", "refs/heads"
        ).lines
    )
    lines = []
    for name in names:
        if name == current:
            lines.append(style.green(f"* {pad(name, room)}") + f" {tips[name]}")
        else:
            lines.append(style.gray(f"  {pad(name, room)} {tips[name]}"))
    ui.view(lines, header=[t("git.branches_you_are_on", name=style.green(current)), ""])


def create_branch():
    if not repo.require_clean():
        return
    name = ui.ask(t("git.new_branch_question"), new_branch_validator(t("git.empty_back_to_menu")))
    if not name:
        return
    if run("switch", "-c", name).ok:
        # The creation time is saved to order the branches (it does not depend on Git's log of changes).
        run("config", f"branch.{name}.created", str(int(time.time())))
        ui.say(style.green(t("git.branch_created", name=name)))
        ui.say(t("git.branch_created_note"))
    else:
        ui.say(style.red(t("git.branch_create_failed")))


def switch_branch():
    if not repo.require_clean():
        return
    name = choose_branch(t("git.pick_branch_to_go"), exclude_current=True)
    if not name:
        return
    result = run("switch", name)
    if result.ok:
        ui.say(style.green(t("git.switched", name=name)) + t("git.switched_files"))
        ui.say(style.gray(t("git.switched_new_files")))
    else:
        ui.say(style.red(t("git.switch_failed")))
        ui.say(result.error)


def resolve_conflicts(target, source):
    """Asks, file by file, which version to keep. Returns True if everything got resolved. An empty Enter in
    any question returns False: the whole merge is cancelled."""
    conflicts = file_names("diff", "--name-only", "--diff-filter=U")
    ui.say("")
    ui.say(style.yellow(t("git.conflicts_intro", n=len(conflicts))))
    ui.say(style.gray(t("git.conflicts_one", name=target)))
    ui.say(style.gray(t("git.conflicts_two", name=source)))
    ui.say(style.gray(t("git.conflicts_empty_cancels")))
    ui.say("")

    def validate(answer):
        if answer in ("1", "2"):
            return answer
        raise ValueError(t("git.conflicts_bad_answer"))

    chosen = {}
    for name in conflicts:
        answer = ui.ask(t("git.conflicts_question", name=name), validate)
        if answer is None:
            return False
        chosen[name] = answer
    for name, answer in chosen.items():
        side, stage = ("--ours", "2") if answer == "1" else ("--theirs", "3")
        if run("cat-file", "-e", f":{stage}:{name}").ok:
            run("checkout", side, "--", name)
            run("add", "--", name)
        else:  # that version does not have the file (it was deleted on that branch): it is removed
            run("rm", "-q", "-f", "--", name)
        ui.say(t("git.conflicts_kept", name=name, branch=target if answer == "1" else source))
    return not run("diff", "--name-only", "--diff-filter=U").out


def merge_branch():
    if not repo.require_clean():
        return
    target = repo.current_branch()
    source = choose_branch(t("git.pick_branch_to_merge", name=target), exclude_current=True)
    if not source:
        return
    incoming = run("log", "--oneline", f"{target}..{source}").out
    if not incoming:
        ui.say(t("git.merge_nothing_new", source=source, target=target))
        return
    ui.say("")
    ui.say(t("git.merge_incoming", source=source, target=target))
    ui.say(incoming)
    if not ui.confirm("\n" + t("git.merge_question", source=source, target=target)):
        ui.say(t("common.cancelled"))
        return
    merge_into_current(source, target)


def merge_into_current(source, target):
    """Merges `source` (a branch, or one on GitHub such as origin/main) into the current branch, with the
    conflicts resolved step by step. True if it ended merged."""
    if not repo.ensure_identity():
        return False
    result = run("merge", "-m", t("git.merge_message", source=source), source)
    if result.ok:
        ui.say(result.out)
        ui.say("")
        ui.say(style.green(t("git.merge_done", source=source, target=target)))
        return True
    if not run("diff", "--name-only", "--diff-filter=U").out:
        run("merge", "--abort")
        ui.say(style.red(t("git.merge_failed")))
        ui.say(result.error)
        return False
    try:
        resolved = resolve_conflicts(target, source)
    except (KeyboardInterrupt, EOFError):
        run("merge", "--abort")
        raise
    if resolved:
        commit = run("commit", "-m", t("git.merge_message_resolved", source=source))
        if commit.ok:
            ui.say("")
            ui.say(style.green(t("git.merge_done", source=source, target=target)))
            return True
        ui.say(style.red(t("git.merge_commit_failed")))
        ui.say(commit.error)
    run("merge", "--abort")
    ui.say(style.red(t("git.merge_cancelled")))
    return False


def delete_branch():
    branch = choose_branch(t("git.pick_branch_to_delete"), exclude_current=True)
    if not branch:
        return
    others = [b for b in repo.list_branches() if b != branch]
    only_here = (branch, "--not", "HEAD", *others)
    unique = run("log", "--oneline", *only_here)
    if run("branch", "-d", branch).ok or (unique.ok and not unique.lines and run("branch", "-D", branch).ok):
        # «-d» only checks the current branch; if every commit is in some other branch, nothing is lost either.
        run("config", "--remove-section", f"branch.{branch}")
        ui.say(style.green(t("git.branch_deleted", name=branch)) + t("git.branch_deleted_safe"))
        return
    warnings = [(t("git.branch_unique_intro", name=branch), "yellow"), ""]
    warnings += unique.lines or [t("git.branch_unique_unknown")]
    warnings += ["", (t("git.branch_unique_trash"), "gray")]
    if not ui.confirm_typing(t("git.branch_delete_title", name=branch), warnings, t("git.word_delete")):
        ui.say(t("common.cancelled"))
        return
    kept = history.keep_in_trash(branch, *only_here)
    if kept is None:
        return
    if run("branch", "-D", branch, show=True).ok:
        run("config", "--remove-section", f"branch.{branch}")
    else:
        history.forget_trash_entry(kept)


def delete_repository():
    """Deletes the .git folder: the whole history, branches and tags. The files are not touched."""
    commits = int(run("rev-list", "--all", "--count").out or 0)
    branches = repo.list_branches()
    tags = run("tag", "--list").words
    warnings = [
        (t("git.repo_delete_intro"), "warning"),
        t("git.repo_delete_commits", n=commits),
        t("git.repo_delete_branches", n=len(branches), names=", ".join(branches) or t("git.none")),
        t("git.repo_delete_tags", n=len(tags)),
        (t("git.repo_delete_no_undo"), "warning"),
        "",
        t("git.repo_delete_files_stay"),
    ]
    if not ui.confirm_typing(t("git.repo_delete_title"), warnings, t("git.word_delete")):
        ui.say(t("common.cancelled"))
        return
    try:
        files.remove_tree(P.folder() / ".git")
    except OSError as error:
        ui.say(style.red(t("git.repo_delete_failed", error=error)))
        return
    ui.say(style.green(t("git.repo_deleted")))
