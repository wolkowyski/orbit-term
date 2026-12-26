"""General values of Orbit (not user texts: those live in orbit/lang)."""

import os
from pathlib import Path

APP_NAME = "Orbit"  # the name shown on screen; texts write it as {app}
DATA_FOLDER = "Orbit"  # where its data lives inside the user's settings folder
OLD_DATA_FOLDER = "PykitoMenu"  # the folder used when it was called Pykito Menu
ENV_PREFIX, OLD_ENV_PREFIX = "ORBIT_", "PYKITO_"

PROGRAM_ROOT = Path(__file__).resolve().parent.parent  # the folder Orbit runs from
COMMIT_LIMIT = 30  # how many commits the lists show
BACKUP_BRANCH = "backup-"  # how the branches that keep the history before a rename begin
BACKUP_BRANCHES = (BACKUP_BRANCH, "respaldo-")  # and the name that they had before 2.3
MAX_BACKUPS = 30  # copies of projects.json that are kept
RECENT_LIMIT = 5  # recent actions remembered per project
GIT_DATE = "--date=format:%d/%m/%Y %H:%M"
# Some projects read it to know which PySide to use, so it keeps its old name.
GENERIC_QT_VARIABLE = "PYKITO_QT"
QT_BINDINGS = {"pyside6": "PySide6", "pyside2": "PySide2"}


def env(name):
    """An ORBIT_<name> environment variable (PYKITO_<name> still works, from before the new name)."""
    return os.environ.get(ENV_PREFIX + name) or os.environ.get(OLD_ENV_PREFIX + name) or ""
