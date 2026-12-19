"""General values of the menu (not user texts: those live in menu/lang)."""
import os
from pathlib import Path

APP_NAME = "Orbit"              # the name shown on screen; texts write it as {app}
DATA_FOLDER = "Orbit"            # where its data lives inside the user's settings folder
OLD_DATA_FOLDER = "PykitoMenu"   # the folder used when the menu was called Pykito Menu
ENV_PREFIX, OLD_ENV_PREFIX = "ORBIT_", "PYKITO_"

MENU_ROOT = Path(__file__).resolve().parent.parent   # the folder with main.py
COMMIT_LIMIT = 30                 # how many commits the lists show
BACKUP_BRANCH_PREFIX = "respaldo-"   # branches created when renaming old commits (kept for compatibility)
# Loose copies left by old versions of this menu when it was a single menu.py: never part of a project.
AUXILIARY_FILES = ["menu.py.bak", "menu.py.tmp"]
RECOMMENDED_PYTHON = "3.13"
DEFAULT_TESTS_FOLDER = "tools/tests"
DEFAULT_VERSION_FILE = "app/core/constants.py"
DEFAULT_VERSION_VARIABLE = "APP_VERSION"
DEFAULT_NOTES_FILE = "docs/technical_notes.md"
DEFAULT_EDITOR = "code"
MAX_BACKUPS = 30                  # copies of proyectos.json that are kept
RECENT_LIMIT = 5                  # recent actions remembered per project
GIT_DATE = "--date=format:%d/%m/%Y %H:%M"
# The projects read it to know which PySide to use, so it keeps its old name.
GENERIC_QT_VARIABLE = "PYKITO_QT"
CONFIG_ENV = "MENU_CONFIG"
# PySide versions the menu knows: binding -> (name shown, recommended Python)
BINDINGS = {
    "pyside6": ("PySide6", RECOMMENDED_PYTHON),
    "pyside2": ("PySide2", "3.8"),  # PySide2 does not work with newer Pythons
    "": ("Python", RECOMMENDED_PYTHON),
}


def env(name):
    """An ORBIT_<name> environment variable (PYKITO_<name> still works, from before the new name)."""
    return os.environ.get(ENV_PREFIX + name) or os.environ.get(OLD_ENV_PREFIX + name) or ""
