"""Opening the project with other programs: the editor, the file explorer, a terminal or the browser."""

import re
import webbrowser
from pathlib import Path

from orbit import ui
from orbit.core import project as P
from orbit.git.runner import run
from orbit.i18n import t
from orbit.project import runner
from orbit.system import edit, open_in_explorer
from orbit.ui import style
from orbit.ui.menu_screen import back, item


def open_menu():
    address = web_address()
    rows = [
        item("1", t("open.editor"), P.current.editor),
        item("2", t("open.folder"), str(P.folder())),
        item("3", t("open.terminal")),
    ]
    if address:
        rows.append(item("4", t("open.web"), address))
    if P.current.notes_file:
        rows.append(item("5", t("open.notes_file"), P.current.notes_file))
    choice = ui.menu([*rows, back()], header=[style.head(P.current.name, t("main.option_open"))])
    ui.clear()
    if choice != "0":
        {
            "1": open_editor,
            "2": open_folder,
            "3": open_terminal,
            "4": open_web,
            "5": lambda: open_in_editor(P.folder() / P.current.notes_file),
        }[choice]()


def open_in_editor(path, line=None):
    """Opens a file or folder in the editor of the settings and says how it went."""
    try:
        edit(path, line, P.current.editor, P.folder())
        ui.say(style.green(t("open.opened", name=Path(path).name)))
    except OSError as error:
        ui.say(style.red(t("open.failed", name=Path(path).name, error=error)))
        ui.say(style.gray(t("open.no_editor_hint")))


def open_editor():
    open_in_editor(P.folder())


def open_folder():
    open_in_explorer(P.folder())


def open_terminal():
    if not runner.open_terminal(P.folder()):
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
        webbrowser.open(address)
        ui.say(style.green(t("open.opened", name=address)))
    else:
        ui.say(style.yellow(t("sync.not_connected")))
