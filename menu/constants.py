"""General values of the menu (not user texts: those live in menu/lang)."""
from pathlib import Path

APP_NAME = "Pykito Menu"        # the name shown on screen; texts write it as {app}

MENU_ROOT = Path(__file__).resolve().parent.parent   # the "Pykito Menu" folder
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
GENERIC_QT_VARIABLE = "PYKITO_QT"
CONFIG_ENV = "PYKITO_MENU_CONFIG"
# PySide versions the menu knows: binding -> (name shown, recommended Python)
BINDINGS = {
    "pyside6": ("PySide6", RECOMMENDED_PYTHON),
    "pyside2": ("PySide2", "3.8"),  # PySide2 does not work with newer Pythons
    "": ("Python", RECOMMENDED_PYTHON),
}
