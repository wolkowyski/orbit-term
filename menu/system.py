"""Opening folders and files with the system's own programs."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from menu import ui
from menu.i18n import t
from menu.ui import style


def open_with_default_program(path):
    """Opens a file or folder with the program the system uses for it (Windows, macOS or Linux). Raises OSError
    if it cannot."""
    if os.name == "nt":
        os.startfile(path)
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if not shutil.which(opener):
        raise OSError(opener)
    subprocess.Popen([opener, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


LINE_EDITORS = ("code", "code-insiders", "codium", "cursor")   # editors that open a file at a line with -g


def open_at_line(path, line, editor=None):
    """Opens a file in the editor, at `line` when the editor knows how (VS Code and the like); without an
    editor, with the system's program. Raises OSError if nothing could open it."""
    found = shutil.which(editor) if editor else None
    if found and Path(editor).stem.lower() in LINE_EDITORS and line:
        subprocess.Popen([found, "-g", f"{path}:{line}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    elif found:
        subprocess.Popen([found, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    else:
        open_with_default_program(path)


def open_in_explorer(folder):
    """Opens the folder in the file explorer. Returns True if it could."""
    try:
        open_with_default_program(folder)
        return True
    except OSError:
        ui.say(style.red(t("common.open_explorer_failed")))
        return False
