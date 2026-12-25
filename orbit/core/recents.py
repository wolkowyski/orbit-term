"""The actions used last in each project, and when each project was opened. Kept in their own small files
(recientes.json and abiertos.json, next to proyectos.json) so they never fill the backups of the projects file."""

import time

from orbit import constants as C
from orbit.core import files, store


def _path():
    return store.data_folder() / "recientes.json"


def get(project_key):
    items = files.read_json(_path()).get(project_key, [])
    return [x for x in items if isinstance(x, str)][: C.RECENT_LIMIT]


def remember(project_key, action_id):
    data = files.read_json(_path())
    items = [a for a in data.get(project_key, []) if a != action_id]
    data[project_key] = [action_id, *items][: C.RECENT_LIMIT]
    try:
        files.write_json(_path(), data)
    except OSError:
        pass  # forgetting a recent action is never worth an error message


def _opened_path():
    return store.data_folder() / "abiertos.json"


def opened(project_key):
    try:
        files.write_json(_opened_path(), {**files.read_json(_opened_path()), project_key: time.time()})
    except OSError:
        pass  # the list just keeps the order it had


def last_opened():
    """{project: when it was opened for the last time}."""
    return {key: when for key, when in files.read_json(_opened_path()).items() if isinstance(when, (int, float))}


def project_moved(old_key, new_key):
    files.move_key(_path(), old_key, new_key)
    files.move_key(_opened_path(), old_key, new_key)
