"""The history: seeing it, going back to an old commit, removing the latest commits and recovering them."""
from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.core import trash
from menu.git import repo
from menu.git.pickers import choose_commit, new_branch_validator
from menu.git.runner import run, colored_lines
from menu.i18n import t
from menu.ui import style
from menu.ui.menu_screen import item


def show_history():
    """The history as a picture (rails and a timeline) on a full screen; as a list of lines otherwise."""
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    if not ui.current().full_screen:
        _plain_history()
        return
    from menu.git import history_screen
    selected = 0
    while True:
        commits = history_screen.load()
        screen = history_screen.HistoryScreen(commits, repo.current_branch(), selected)
        result = ui.current().run(screen)
        if result is None:
            return
        action, commit = result
        selected = screen.selected
        ui.clear()
        if action == "show":
            ui.view(colored_lines("show", "--stat", "--patch", "--format=Commit %h - %ad%n%an%n%n%s%n%n%b",
                                  C.GIT_DATE, commit))
        elif action == "revert":
            revert_to_commit(commit)
            ui.pause_if_unseen()
        ui.clear()


def _plain_history():
    raw = run("log", *repo.EVERY_BRANCH, "--format=%H%x09%h%x09%D%x09%s", f"-{C.COMMIT_LIMIT}").lines
    outside = repo.commits_outside()
    current = repo.current_branch()
    lines = []
    for line in raw:
        full, short, refs, subject = (line.split("\t", 3) + [""] * 4)[:4]
        if repo.is_other_branch(full, refs, outside, current):
            lines.append(style.gray(f"{short}{' (' + refs + ')' if refs else ''} {subject}"))
        else:
            lines.append(f"{style.green(short)}{repo.color_refs(refs, current)} {subject}")
    ui.view(lines)


def show_commit():
    """Which files an old commit changed."""
    commit = choose_commit(t("git.pick_commit_to_see"))
    if commit:
        ui.view(colored_lines("show", "--stat", "--format=Commit %h - %ad%n%s%n", C.GIT_DATE, commit))


def revert_to_commit(target=None):
    """Leaves the project as it was in an older commit, WITHOUT deleting the history. Without `target`, the
    commit is chosen from a list."""
    if not repo.require_clean():
        return
    if target is not None and target not in repo.branch_own_commits():
        ui.say(style.yellow(t("history.not_this_branch")))
        return
    target = target or choose_commit(t("git.pick_commit_to_return"), branch_only=True)
    if not target:
        return
    summary = run("log", "-1", "--format=%h %s", target).out
    before = run("rev-parse", "--short", "HEAD").out
    ui.view(colored_lines("diff", "--stat", "HEAD", target, *repo.pathspec()),
            header=["", t("git.revert_will_be", summary=style.yellow(summary)), t("git.revert_changes"), ""],
            last=False)
    ui.say("")
    ui.say(t("git.revert_history_kept"))
    ui.say(t("git.revert_can_return", commit=style.green(before)))
    if not ui.confirm(t("git.continue_question")):
        ui.say(t("common.cancelled"))
        return
    if not repo.ensure_identity():
        return
    with repo.keep_excluded():
        result = run("read-tree", "-u", "--reset", target, show=True)
    if not result.ok:
        return
    excluded = P.current.excluded
    if excluded:  # the excluded files stay as they were: the new commit does not change them
        run("reset", "-q", "HEAD", "--", *excluded)
    if not repo.has_changes():
        ui.say(t("git.revert_already"))
        return
    if not run("commit", "-m", t("git.revert_commit_message", summary=summary), show=True).ok:
        with repo.keep_excluded():   # nothing was unsaved before, so this leaves everything as it was
            run("reset", "--hard", "HEAD")
        ui.say(style.red(t("git.revert_failed")))
        return
    ui.say("")
    ui.say(style.green(t("git.revert_done", commit=before)))


def delete_last_commits():
    """Removes the newest commits of the current branch (and their version tags)."""
    if not repo.on_a_branch() or not repo.require_clean():
        return
    target = choose_commit(t("git.pick_commit_to_stay"), branch_only=True, note=t("git.pick_commit_to_stay_note"))
    if not target:
        return
    doomed = run("log", "--format=%H", f"{target}..HEAD").lines
    if not doomed:
        ui.say(t("git.already_there"))
        return
    simple, annotated = repo.tags_on(set(doomed))
    tags = [name for name, _ in simple] + annotated
    ui.view(colored_lines("log", "--oneline", "--decorate", f"{target}..HEAD"),
            header=["", style.red(t("git.delete_commits_count", count=len(doomed))), ""], last=False)
    warnings = []
    if tags:
        warnings += [(t("git.delete_commits_tags", tags=", ".join(tags)), "yellow"), ""]
    warnings += [(t("git.delete_commits_files"), "warning"), "", (t("git.delete_commits_reflog"), "gray")]
    if not ui.confirm_typing(t("git.delete_commits_title"), warnings, t("git.word_delete")):
        ui.say(t("common.cancelled"))
        return
    kept = keep_in_trash(doomed)
    with repo.keep_excluded():
        ok = run("reset", "--hard", target).ok
    if not ok:
        if kept:
            forget_trash_entry(kept)
        ui.say("")
        ui.say(style.red(t("git.delete_commits_failed")))
        return
    for tag in tags:
        run("tag", "-d", tag)
    ui.say("")
    ui.say(style.green(t("git.done")))


TRASH_REF_PREFIX = "refs/orbit/papelera/"


def keep_in_trash(doomed):
    """Before removing commits, a reference keeps them and Orbit's trash remembers them, so they can come back
    long after Git would have cleaned them up. Returns the entry, or None if it could not be kept."""
    listing = run("log", "--no-walk=unsorted", "--format=%h  %s", *doomed).lines
    try:
        entry = trash.save_commits(P.current.folder_text, P.current.name, repo.current_branch(), "", listing)
    except OSError as error:
        ui.say(style.yellow(t("trash.save_failed", error=error)))
        return None
    entry.ref = TRASH_REF_PREFIX + entry.id
    if not run("update-ref", entry.ref, doomed[0]).ok:
        trash.remove(entry)
        return None
    trash.update(entry)
    ui.say(style.gray(t("trash.saved_commits", days=trash.KEEP_DAYS)))
    return entry


def forget_trash_entry(entry):
    run("update-ref", "-d", entry.ref)
    trash.remove(entry)


def deleted_commits(limit=20):
    """Commits still kept in Git's log but no longer in the current branch, newest first:
    [(full hash, date, subject)]."""
    candidates, seen = [], set()
    outside = set(run("rev-list", "--reflog", "--all", "--not", "HEAD").words)
    for line in run("reflog", "--format=%H\t%ad\t%s", C.GIT_DATE, "-n", "200").lines:
        parts = line.split("\t", 2)
        if len(parts) != 3 or parts[0] in seen:
            continue
        seen.add(parts[0])
        if parts[0] not in outside:
            continue
        candidates.append(tuple(parts))
        if len(candidates) == limit:
            break
    return candidates


def unreachable_commits():
    """Every commit no branch, tag or reference uses: the ones lost when Git cleans up."""
    return [line.split()[2] for line in run("fsck", "--unreachable", "--no-reflogs").lines
            if line.startswith("unreachable commit ")]


def delete_forever(commit):
    """Really deletes a removed commit. Git cannot delete just one: cleaning up also removes every other commit
    nobody uses, so ALL of them are listed before confirming."""
    used_by = run("branch", "--contains", commit, "--format=%(refname:short)").words
    used_by += run("tag", "--contains", commit).words
    if used_by:
        ui.say(style.red(t("git.forever_in_use", names=", ".join(used_by))))
        return
    if run("for-each-ref", "--contains", commit, TRASH_REF_PREFIX).out:
        ui.say(style.yellow(t("git.forever_in_trash")))
        return
    lost = unreachable_commits()
    if commit not in lost:
        ui.say(style.yellow(t("git.forever_gone")))
        return
    warnings = [(t("git.forever_count", count=len(lost)), "warning"), ""]
    listing = run("log", "--no-walk", "--format=%h  %s", *lost[:50]).lines
    warnings += [(f"   - {line}", "warning") for line in listing]
    if len(lost) > 50:
        warnings.append((t("git.forever_more", count=len(lost) - 50), "warning"))
    warnings += ["", (t("git.forever_no_undo"), "warning")]
    if not ui.confirm_typing(t("git.forever_title"), warnings, t("git.word_delete")):
        ui.say(t("common.cancelled"))
        return
    run("reflog", "expire", "--expire-unreachable=now", "--all")
    run("gc", "--prune=now", "-q")
    if not run("cat-file", "-e", commit).ok:
        ui.say(style.green(t("git.forever_done")))
    else:
        ui.say(style.red(t("git.forever_failed")))


def recover_commits():
    """Commits that left the current branch (for example, removed with option 12). One can come back on a new
    branch, or be deleted forever."""
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    candidates = deleted_commits()
    if not candidates:
        ui.say(t("git.recover_none"))
        return
    entries = [item(str(i), f"{full[:7]}  {subject}", style.gray(date))
               for i, (full, date, subject) in enumerate(candidates, 1)]
    entries.append(item("0", t("common.cancel"), keep=True))
    choice = ui.menu(entries, header=[style.gray(t("git.recover_header")), ""])
    if choice == "0":
        return
    commit, _, subject = candidates[int(choice) - 1]
    action = ui.menu([item("1", t("git.recover_branch")), item("2", t("git.recover_delete"), danger=True),
                      item("0", t("common.cancel"), keep=True)], header=[style.gray(f"{commit[:7]}  {subject}"), ""])
    if action == "2":
        delete_forever(commit)
        return
    if action != "1":
        return
    name = ui.ask(t("git.recover_branch_question"), new_branch_validator(t("git.empty_cancels")))
    if not name:
        return
    result = run("branch", name, commit)
    if result.ok:
        ui.say(style.green(t("git.recover_done", name=name)))
        ui.say(t("git.recover_where"))
    else:
        ui.say(style.red(t("git.branch_create_failed")))
        ui.say(result.error)
