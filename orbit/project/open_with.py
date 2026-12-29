"""Opening the project with other programs: the editor, the file explorer, a terminal or the browser."""

import re
from pathlib import Path

from orbit import ui
from orbit.core import project as P
from orbit.git.runner import run
from orbit.i18n import t
from orbit.project import own_terminal, version
from orbit.system import edit, instead_of, open_in_explorer, open_page
from orbit.ui import style
from orbit.ui.menu_screen import back, numbered


def open_menu():
    """One can open several things: it stays until one goes back."""
    focus, address, notes = None, web_address(), P.current.notes_file
    options = [("open.editor", editor_beside(), open_editor), ("open.folder", str(P.folder()), open_folder)]
    options.append(("open.terminal", "", open_terminal))
    if address:
        options.append(("open.web", address, open_web))
    if notes:
        options.append(("open.notes_file", notes, lambda: open_in_editor(P.folder() / notes)))
    rows = [*numbered((t(name), extra) for name, extra, _ in options), back()]
    if other := instead_of(P.current.editor, folder=True):
        rows[0].about = t("open.not_there_about", other=other)
    header = [style.head(P.current.name, t("main.option_open"))]
    while True:
        focus = ui.menu(rows, header=header, focus=focus, numbers=True, values=True)
        ui.clear()
        if focus == "0":
            return
        options[int(focus) - 1][2]()
        ui.pause_if_unseen()
        ui.clear()


def editor_beside():
    """The editor of the project, or that it is not installed."""
    editor = P.current.editor
    return style.yellow(t("open.not_there", editor=editor)) if instead_of(editor) else editor


def open_in_editor(path, line=None):
    """Opens a file or folder in the editor of the settings and says how it went."""
    editor, name = P.current.editor, Path(path).name
    try:
        edit(path, line, editor, P.folder())
        if other := instead_of(editor, folder=Path(path).is_dir()):
            ui.tell(t("open.instead", editor=editor, name=name, other=other), warn=True)
        else:
            ui.tell(t("open.opened", name=name))
    except OSError as error:
        ui.say(style.red(t("open.failed", name=Path(path).name, error=error)))
        ui.say(style.gray(t("open.no_editor_hint")))


def version_and_notes():
    """The file with the version and the one with the notes, both in the editor."""
    place = version.find(P.current.data)
    if place:
        before = place[0].read_text(encoding="utf-8", errors="replace").partition(place[1])[0]
        open_in_editor(place[0], before.count("\n") + 1)
    notes = P.folder() / P.current.notes_file if P.current.notes_file else None
    if notes and notes.is_file():
        open_in_editor(notes)
    elif not place:
        ui.say(style.yellow(t("open.no_version_nor_notes")))
        ui.say(style.gray(t("open.no_version_nor_notes_hint")))


def open_editor():
    open_in_editor(P.folder())


def open_folder():
    if open_in_explorer(P.folder()):
        ui.tell(t("open.opened", name=P.folder().name))


def open_terminal():
    if own_terminal.open_terminal(P.folder()):
        ui.tell(t("open.opened_terminal"))
    else:
        ui.say(style.red(t("run.no_terminal")))


def web_address(remote=None):
    """The page of the project's repository: git@github.com:ana/app.git -> https://github.com/ana/app."""
    remote = run("remote", "get-url", "origin").out if remote is None else remote
    found = re.match(
        r"(?:https?://(?:[^@/]+@)?|ssh://(?:[^@/]+@)?|[\w.-]+@)([\w.-]+)(?::\d+)?[:/](.+?)(?:\.git)?/?$", remote
    )
    return f"https://{found.group(1)}/{found.group(2)}" if found else ""


def open_web():
    address = web_address()
    if address:
        open_page(address)
        ui.tell(t("open.opened", name=address))
    else:
        ui.say(style.yellow(t("sync.not_connected")))
