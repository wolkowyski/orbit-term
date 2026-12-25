"""Orbit's trash for the open project: what undoing changes and deleting commits removed, kept for a while so it can
come back. Also the cleanup of old entries when Orbit opens."""

import math
import time

from orbit import ui
from orbit.core import project as P
from orbit.core import trash
from orbit.git.pickers import new_branch_validator
from orbit.git.runner import run
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import item


def describe(entry):
    if entry.kind == trash.COMMITS:
        return t("trash.entry_commits", n=len(entry.commits), branch=entry.branch)
    return t("trash.entry_files", n=len(entry.files))


def when(entry):
    return time.strftime("%d/%m %H:%M", time.localtime(entry.when))


def days_left(entry, now=None):
    now = time.time() if now is None else now
    return max(0, math.ceil((entry.expires() - now) / 86400))


def contents(entry):
    return entry.commits if entry.kind == trash.COMMITS else entry.files


def trash_menu():
    """Option 19: the project's trash."""
    while True:
        found = trash.entries(P.current.folder_text)
        if not found:
            ui.say(t("trash.empty", days=trash.KEEP_DAYS))
            return
        rows = [
            item(str(i), describe(e), style.gray(f"{when(e)} · " + t("trash.days_left", n=days_left(e))))
            for i, e in enumerate(found, 1)
        ]
        rows.append(item("0", t("common.back"), keep=True))
        header = [style.head(P.current.name, t("trash.title")), style.gray(t("trash.intro", days=trash.KEEP_DAYS)), ""]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        ui.clear()
        open_entry(found[int(choice) - 1])
        ui.pause_if_unseen()
        ui.clear()


def open_entry(entry):
    lines = [f"   - {name}" for name in contents(entry)]
    header = [style.head(P.current.name, describe(entry), right=style.gray(when(entry)))]
    action = ui.menu(
        [
            item("1", t("trash.restore")),
            item("2", t("trash.delete_forever"), danger=True),
            item("0", t("common.back"), keep=True),
        ],
        header=header + lines + [""],
    )
    if action == "1":
        restore(entry)
    elif action == "2":
        delete_forever(entry)


def restore(entry):
    if entry.kind == trash.COMMITS:
        _restore_commits(entry)
    else:
        _restore_files(entry)


def _restore_files(entry):
    existing = [name for name in entry.files if (P.folder() / name).exists()]
    overwrite = False
    if existing:
        warnings = [(t("trash.overwrite_intro"), "yellow"), ""] + [f"   - {name}" for name in existing]
        overwrite = ui.yes_no(t("trash.overwrite_title"), warnings)
    try:
        restored, skipped = trash.restore_files(entry, P.folder(), overwrite=overwrite)
    except OSError as error:
        ui.say(style.red(t("trash.restore_failed", error=error)))
        return
    if restored:
        ui.say(style.green(t("trash.restored_files", n=len(restored))))
    if skipped:
        ui.say(style.yellow(t("trash.skipped_files", names=", ".join(skipped))))
    if not skipped:
        trash.remove(entry)


def _restore_commits(entry):
    if not run("rev-parse", "--verify", "--quiet", entry.ref).ok:
        ui.say(style.red(t("trash.commits_gone")))
        trash.remove(entry)
        return
    suggestion = entry.branch
    if not suggestion or run("show-ref", "--verify", "--quiet", f"refs/heads/{suggestion}").ok:
        suggestion = "recuperado-" + time.strftime("%Y%m%d-%H%M", time.localtime(entry.when))
    ui.say(t("trash.branch_hint", name=suggestion))
    name = ui.ask(t("trash.branch_question"), new_branch_validator(t("git.empty_cancels")), value=suggestion)
    if not name:
        ui.say(t("common.cancelled"))
        return
    result = run("branch", name, entry.ref)
    if not result.ok:
        ui.say(style.red(t("git.branch_create_failed")))
        ui.say(result.error)
        return
    run("update-ref", "-d", entry.ref)
    trash.remove(entry)
    ui.say(style.green(t("trash.restored_commits", name=name)))
    ui.say(t("trash.restored_commits_where"))


def delete_forever(entry):
    warnings = [(t("trash.forever_intro"), "warning"), ""] + [f"   - {name}" for name in contents(entry)]
    if not ui.confirm_typing(t("trash.forever_title"), warnings, t("git.word_delete")):
        ui.say(t("common.cancelled"))
        return
    if entry.ref:
        run("update-ref", "-d", entry.ref)
    trash.remove(entry)
    ui.say(style.green(t("trash.forever_done")))


def clean_up(now=None):
    """Removes the entries older than trash.KEEP_DAYS (and the references that kept their commits). Runs when
    Orbit opens; it never fails loudly."""
    for entry in trash.expired(now):
        if entry.ref:
            run("update-ref", "-d", entry.ref, cwd=entry.project)
        trash.remove(entry)
