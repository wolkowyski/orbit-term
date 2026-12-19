"""Unsaved changes: which files changed, a summary per file, and undoing them."""
from menu import ui
from menu.git import repo
from menu.git.runner import run, colored_lines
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
    changed = run("diff", "--name-only", "--no-renames", "HEAD", *repo.pathspec()).out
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
    """Back to the last commit. New files are shown and asked about separately. Excluded files are not
    touched. In a repository without commits only new files can be removed."""
    spec = repo.pathspec()
    committed = repo.has_commits()
    if committed:
        changed = run("diff", "--name-only", "--no-renames", "HEAD", *spec).lines
    else:
        changed = []
    new = repo.new_files()
    if not committed:  # files added (git add) to a repository without commits are new too
        new = sorted(set(new) | set(run("diff", "--cached", "--name-only", *spec).lines))
    if not changed and not new:
        ui.say(t("git.nothing_to_discard"))
        return
    if changed:
        warnings = [(t("git.discard_changed_intro"), "yellow"), ""]
        warnings += [f"   - {name}" for name in changed]
        warnings += ["", (t("git.discard_changed_lost"), "warning")]
        if ui.confirm_typing(t("git.discard_title"), warnings, t("git.word_yes")):
            # Files Git already had are restored; those only added (git add) are removed from the index.
            added = set(run("diff", "--name-only", "--no-renames", "--diff-filter=A", "HEAD", *spec).lines)
            existing = [n for n in changed if n not in added]
            errors = []
            if existing:
                result = run("checkout", "HEAD", "--", *existing)
                if not result.ok:
                    errors.append(result.error)
            if added:
                result = run("rm", "-q", "-f", "--", *sorted(added))
                if not result.ok:
                    errors.append(result.error)
            if errors:
                ui.say(style.red(t("git.discard_partial")))
                ui.say("\n".join(errors))
            else:
                ui.say(style.green(t("git.discard_done")))
        else:
            ui.say(t("git.discard_none"))
    if new:
        warnings = [(t("git.discard_new_intro"), "yellow"), ""]
        warnings += [f"   - {name}" for name in new]
        warnings += ["", (t("git.discard_new_lost"), "warning")]
        if ui.confirm_typing(t("git.discard_new_title"), warnings, t("git.word_yes")):
            if not committed:
                run("rm", "-q", "-r", "--cached", "--ignore-unmatch", "--", *new)
            run("clean", "-fd", *spec, show=True)
        else:
            ui.say(t("git.discard_new_kept"))
