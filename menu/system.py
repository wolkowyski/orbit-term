"""Opening folders and files with the system's own programs."""
import os
import shutil
import subprocess
import sys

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


def open_in_explorer(folder):
    """Opens the folder in the file explorer. Returns True if it could."""
    try:
        open_with_default_program(folder)
        return True
    except OSError:
        ui.say(style.red(t("common.open_explorer_failed")))
        return False
