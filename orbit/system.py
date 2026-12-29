"""Opening folders and files with the system's own programs."""

import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import PurePath

from orbit import ui
from orbit.i18n import t
from orbit.ui import style

CODE = ("code", "codium", "vscodium", "code-oss", "code-insiders")  # the names that the same editor has
LINE_EDITORS = (*CODE, "cursor", "windsurf")  # they open a file at a line with -g
TERMINAL_EDITORS = ("vim", "nvim", "vi", "nano", "micro", "hx", "emacs", "kak")


def start_quietly(command, folder=None, variables=None):
    """Starts a program that has nothing to do with Orbit's screen and goes on when Orbit closes. It must not get
    the console: it could take the keys pressed in Orbit."""
    own = (
        {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    subprocess.Popen(
        command,
        cwd=folder,
        env=variables,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **own,
    )


def open_with_default_program(path):
    """Opens a file or folder with the program the system uses for it. Raises OSError if it cannot."""
    if os.name == "nt":
        os.startfile(path)
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if not shutil.which(opener):
        raise OSError(opener)
    start_quietly([opener, str(path)])


def open_page(address):
    """Opens a page in the browser. On Linux Python would let it write its warnings on Orbit's screen."""
    if sys.platform.startswith("linux") and shutil.which("xdg-open"):
        start_quietly(["xdg-open", address])
    else:
        webbrowser.open(address)


def find_editor(wanted):
    """The editor of the settings or, if it is not installed, the same one with another name or the one of the system
    (VISUAL, EDITOR). None if there is none."""
    same = CODE if wanted in CODE else ()
    for name in (wanted, *same, os.environ.get("VISUAL"), os.environ.get("EDITOR")):
        found = name and (shutil.which(name) or (name if os.path.isfile(name) else None))
        if found:
            return found
    return None


def instead_of(editor, folder=False):
    """What opens the files (or a folder) because the editor of the settings is not installed, or "" if it is."""
    if not editor or shutil.which(editor) or os.path.isfile(editor):
        return ""
    found = find_editor(editor)
    return PurePath(found).stem if found else t("open.the_explorer" if folder else "open.the_system")


def edit(path, line=None, editor=None, folder=None):
    """Opens a file (at a line, if the editor knows how) or a folder in the editor; without one, with the program of
    the system. An editor that lives in the terminal borrows Orbit's until it is closed. Raises OSError."""
    found = find_editor(editor)
    if found is None:
        open_with_default_program(path)
        return
    kind = PurePath(found).stem.lower()
    if kind in LINE_EDITORS:
        start_quietly([found, "-g", f"{path}:{line}"] if line else [found, str(path)], folder)
    elif kind in TERMINAL_EDITORS:
        ui.current().lend_terminal([found, *([f"+{line}"] if line and kind != "hx" else []), str(path)], folder)
    else:
        start_quietly([found, str(path)], folder)


def open_in_explorer(folder):
    """Opens the folder in the file explorer. Returns True if it could."""
    try:
        open_with_default_program(folder)
        return True
    except OSError:
        ui.say(style.red(t("common.open_explorer_failed")))
        return False
