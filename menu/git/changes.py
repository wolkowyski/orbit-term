"""Unsaved changes: which files changed, a summary per file, and undoing them."""
from menu import ui
from menu.core import project as P
from menu.core import trash
from menu.git import repo
from menu.git.runner import colored_lines, file_names, run
from menu.i18n import t
from menu.ui import style


def show_status():
    if not repo.has_changes():
        ui.say(style.green(t("git.same_as_last_commit")))
        return
    ui.view(repo.status_lines())


def show_diff():
    if not repo.has_commits():
        ui.say(style.red(t("git.nothing_to_compare")))
        return
    changed = file_names("diff", "--name-only", "--no-renames", "HEAD", *repo.pathspec())
    new = repo.new_files()
    if not changed and not new:
        ui.say(style.green(t("git.same_as_last_commit")))
        return
    lines = []
    if changed:
        lines += colored_lines("diff", "--stat", "HEAD", *repo.pathspec())
    if new:
        lines += ["", style.yellow(t("git.new_files_not_above"))]
        lines += [f"   - {name}" for name in new]
    ui.view(lines)


def discard_changes():
    """Back to the last commit. New files are shown and asked about separately; files only added (git add) are
    new files too. Excluded files are not touched. Everything removed goes to Orbit's trash first."""
    spec = repo.pathspec()
    committed = repo.has_commits()
    if committed:
        added = set(file_names("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=A", "HEAD", *spec))
        changed = [n for n in file_names("diff", "--name-only", "--no-renames", "HEAD", *spec) if n not in added]
    else:  # in a repository without commits every added file is new
        added = set(file_names("diff", "--cached", "--name-only", *spec))
        changed = []
    new = sorted(set(repo.new_files()) | added)
    if not changed and not new:
        ui.say(t("git.nothing_to_discard"))
        return
    if changed:
        warnings = [(t("git.discard_changed_intro"), "yellow"), ""]
        warnings += [f"   - {name}" for name in changed]
        warnings += ["", (t("git.discard_changed_lost"), "warning")]
        if ui.confirm_typing(t("git.discard_title"), warnings, t("git.word_yes")):
            if _to_trash(changed):
                result = run("checkout", "HEAD", names=changed)
                if result.ok:
                    if repo.merging():   # otherwise the next commit would say it merged what was just undone
                        run("merge", "--quit")
                    ui.say(style.green(t("git.discard_done")))
                else:
                    ui.say(style.red(t("git.discard_partial")))
                    ui.say(result.error)
        else:
            ui.say(t("git.discard_none"))
    if new:
        warnings = [(t("git.discard_new_intro"), "yellow"), ""]
        warnings += [f"   - {name}" for name in new]
        warnings += ["", (t("git.discard_new_lost"), "warning")]
        if ui.confirm_typing(t("git.discard_new_title"), warnings, t("git.word_yes")):
            if not _to_trash(new):
                return
            if added:
                run("rm", "-q", "-r", "--cached", "--ignore-unmatch", names=sorted(added))
            run("clean", "-fd", *spec, show=True)
            for name in added:  # an added file that is ignored is not removed by «clean»
                path = P.folder() / name
                if path.is_file():
                    path.unlink()
        else:
            ui.say(t("git.discard_new_kept"))


def _to_trash(names):
    """Keeps a copy of the files in Orbit's trash. False (and nothing removed) if that is not possible."""
    try:
        trash.save_files(P.current.folder_text, P.current.name, P.folder(), names)
    except OSError as error:
        ui.say(style.red(t("trash.save_failed", error=error)))
        return False
    ui.say(style.gray(t("trash.saved_files", days=trash.KEEP_DAYS)))
    return True
