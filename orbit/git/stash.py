"""Putting unsaved changes aside, to go on with something else, and bringing them back (Git calls it «stash»)."""

import time

from orbit import ui
from orbit.core import project as P
from orbit.git import changes, repo
from orbit.git.runner import run, text_lines
from orbit.i18n import t
from orbit.project.status import ago
from orbit.ui import style
from orbit.ui.menu_screen import back, item, section
from orbit.ui.split import paint_diff


def kept():
    """[(reference, when, name)] of what is put aside, the newest first."""
    found = []
    for line in run("stash", "list", "--format=%gd%x1f%ct%x1f%gs").lines:
        reference, stamp, name = (line.split("\x1f", 2) + ["", ""])[:3]
        name = name.partition(": ")[2] or name  # «On main: what the user wrote»
        found.append((reference, int(stamp) if stamp.isdigit() else 0, name))
    return found


def stash_menu():
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    while True:
        ui.clear()
        found, pending = kept(), len(changes.read())
        about = t("changes.files", n=pending) if pending else t("stash.nothing")
        rows = [section(t("stash.title"))] if found else []
        rows += [item(str(n), name, ago(when)) for n, (_, when, name) in enumerate(found, 1)]
        rows += [item("+", t("stash.put_aside"), about=about, gray=not pending, foot=True), back()]
        header = [style.head(P.current.name, t("git.option_stash"))]
        header += [] if found else [style.gray(t("stash.empty"))]
        choice = ui.menu(rows, header=header, numbers=True)
        if choice == "0":
            return
        ui.clear()
        if choice == "+":
            put_aside(pending)
        else:
            _open(*found[int(choice) - 1])
        ui.pause_if_unseen()


def put_aside(pending):
    if not pending:
        ui.say(t("git.nothing_to_save"))
        return
    if not repo.ensure_identity():
        return
    name = ui.ask_text(t("stash.put_aside"), t("stash.name"), [t("stash.about")], value=time.strftime("%d/%m %H:%M"))
    if name is None:
        return
    result = run("stash", "push", "--include-untracked", "-m", name, *repo.pathspec())
    ui.say(style.green("✓ " + t("stash.done")) if result.ok else style.red(result.error))


def _open(reference, when, name):
    choice = ui.choose(
        f"{name}  ({ago(when)})", [t("stash.bring_back"), t("history.see_changes"), t("stash.delete"), t("common.back")]
    )
    if choice == 0:
        if not repo.require_clean():
            return
        result = run("stash", "pop", reference)
        if result.ok:
            ui.say(style.green("✓ " + t("stash.brought_back")))
        else:  # it does not fit in what the project is now: nothing is lost, Git keeps it
            with repo.keep_excluded():
                run("reset", "--hard", "HEAD")
            ui.say(style.red(t("stash.does_not_fit")))
    elif choice == 1:
        ui.view([paint_diff(line) for line in text_lines("stash", "show", "--include-untracked", "--patch", reference)])
    elif choice == 2 and ui.yes_no(t("stash.delete"), [t("stash.delete_sure", name=name)]):
        run("stash", "drop", reference)
        ui.say(style.green(t("git.done")))
