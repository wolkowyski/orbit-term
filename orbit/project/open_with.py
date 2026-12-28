"""Opening the project with other programs: the editor, the file explorer, a terminal or the browser."""

import re
from pathlib import Path

from orbit import ui
from orbit.core import project as P
from orbit.git.runner import run
from orbit.i18n import t
from orbit.project import own_terminal, version
from orbit.system import edit, open_in_explorer, open_page
from orbit.ui import style
from orbit.ui.menu_screen import back, numbered


def open_menu():
    address, notes = web_address(), P.current.notes_file
    options = [("open.editor", P.current.editor, open_editor), ("open.folder", str(P.folder()), open_folder)]
    options.append(("open.terminal", "", open_terminal))
    if address:
        options.append(("open.web", address, open_web))
    if notes:
        options.append(("open.notes_file", notes, lambda: open_in_editor(P.folder() / notes)))
    rows = [*numbered((t(name), extra) for name, extra, _ in options), back()]
    choice = ui.menu(rows, header=[style.head(P.current.name, t("main.option_open"))], numbers=True, values=True)
    ui.clear()
    if choice != "0":
        options[int(choice) - 1][2]()


def open_in_editor(path, line=None):
    """Opens a file or folder in the editor of the settings and says how it went."""
    try:
        edit(path, line, P.current.editor, P.folder())
        ui.say(style.green(t("open.opened", name=Path(path).name)))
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
    open_in_explorer(P.folder())


def open_terminal():
    if not own_terminal.open_terminal(P.folder()):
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
        ui.say(style.green(t("open.opened", name=address)))
    else:
        ui.say(style.yellow(t("sync.not_connected")))
