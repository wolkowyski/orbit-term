"""Opening folders and files with the system's own programs."""
import os
import subprocess
import sys

from menu import ui
from menu.i18n import t
from menu.ui import clip, style


def open_in_explorer(folder):
    """Opens the folder in the file explorer (Windows, macOS or Linux). Returns True if it could."""
    try:
        if os.name == "nt":
            subprocess.Popen(["explorer", str(folder)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        ui.say(style.red(t("common.open_explorer_failed")))
        return False


def copy_path_message(text):
    """Copies a path and returns the message to show."""
    return clip.copy(text)
