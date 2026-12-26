"""Undoing unsaved changes. Everything that is removed goes to Orbit's trash first."""

from orbit import ui
from orbit.core import project as P
from orbit.core import trash
from orbit.git import repo
from orbit.git.runner import colored_lines, file_names, run
from orbit.i18n import t
from orbit.ui import style


def read():
    """[(name, what happened to it: "conflict", "changed", "deleted" or "new")], what matters most first. A file only
    added (git add) is new too; the ones the settings leave out do not count."""
    new = set(repo.new_files())
    if repo.has_commits():
        spec = repo.pathspec()
        changed = file_names("diff", "--name-only", "--no-renames", "HEAD", *spec)
        new |= set(file_names("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=A", "HEAD", *spec))
    else:
        changed = []
        new |= set(file_names("diff", "--cached", "--name-only", *repo.pathspec()))
    unmerged = set(file_names("diff", "--name-only", "--diff-filter=U"))
    kinds = {
        name: "conflict"
        if name in unmerged
        else "new"
        if name in new
        else "changed"
        if (P.folder() / name).exists()
        else "deleted"
        for name in changed
    }
    kinds.update((name, "new") for name in new if name not in unmerged)
    return sorted(kinds.items(), key=lambda pair: (pair[1] != "conflict", pair[0].casefold()))


def show_summary():
    """How much each file changed since the last commit, with the new ones apart."""
    if not repo.has_commits():
        ui.say(style.yellow(t("git.nothing_to_compare")))
        return
    changed = colored_lines("diff", "--stat", "HEAD", *repo.pathspec())
    new = repo.new_files()
    if not changed and not new:
        ui.say(style.green("✓ " + t("git.same_as_last_commit")))
        return
    if new:
        changed += ["", style.yellow(t("git.new_files_not_above")), *(f"  + {name}" for name in new)]
    ui.view(changed)


def discard_changes():
    """Back to the last commit. New files are asked about separately."""
    files = read()
    if not files:
        ui.say(t("git.nothing_to_discard"))
        return
    changed = [name for name, kind in files if kind != "new"]
    new = [name for name, kind in files if kind == "new"]
    if changed:
        if _sure("git.discard_title", "git.discard_changed_intro", "git.discard_changed_lost", changed):
            undo(changed)
        else:
            ui.say(t("git.discard_none"))
    if new:
        if _sure("git.discard_new_title", "git.discard_new_intro", "git.discard_new_lost", new):
            delete(new)
        else:
            ui.say(t("git.discard_new_kept"))


def discard_files(names, kinds):
    """The same for some files only. `kinds`: what happened to each one, as `read` says it."""
    if _sure("git.discard_title", "git.discard_some_intro", "git.discard_changed_lost", names):
        changed = [name for name in names if kinds[name] != "new"]
        new = [name for name in names if kinds[name] == "new"]
        if changed:
            undo(changed)
        if new:
            delete(new)
    else:
        ui.say(t("git.discard_none"))


def _sure(title, intro, lost, names):
    return ui.confirm_typing(
        t(title),
        [(t(intro), "yellow"), "", *(f"   - {name}" for name in names), "", (t(lost), "warning")],
        t("git.word_yes"),
    )


def undo(names):
    """Files of the last commit, back to how they were in it."""
    if not _to_trash(names):
        return
    result = run("checkout", "HEAD", names=names)
    if not result.ok:
        ui.say(style.red(t("git.discard_partial")))
        ui.say(result.error)
        return
    if repo.merging() and not file_names("diff", "--name-only", "--diff-filter=U"):
        run("merge", "--quit")  # otherwise the next commit would say it merged what was just undone
    ui.say(style.green(t("git.discard_done")))


def delete(names):
    """Files Git did not have: they are deleted, with the folders that end up empty."""
    names = [name for name in names if not (P.folder() / name).is_dir()]  # another repository inside this one stays
    if not names or not _to_trash(names):
        return
    run("rm", "-q", "-r", "--cached", "--ignore-unmatch", names=names)
    for name in names:
        path = P.folder() / name
        try:
            path.unlink(missing_ok=True)
        except OSError as error:  # something has it open
            ui.say(style.red(t("git.delete_failed", name=name, error=error)))
            continue
        for parent in path.parents:
            if parent == P.folder() or any(parent.iterdir()):
                break
            parent.rmdir()
    ui.say(style.green(t("git.deleted_new", n=len(names))))


def _to_trash(names):
    """Keeps a copy of the files in Orbit's trash. False (and nothing removed) if that is not possible."""
    try:
        trash.save_files(P.current.folder_text, P.current.name, P.folder(), names)
    except OSError as error:
        ui.say(style.red(t("trash.save_failed", error=error)))
        return False
    ui.say(style.gray(t("trash.saved_files", days=trash.KEEP_DAYS)))
    return True
