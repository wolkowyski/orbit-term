"""The actions used last in each project. Kept in their own small file (recientes.json, next to
proyectos.json) so they never fill the backups of the projects file."""
from menu import constants as C
from menu.core import files, store


def _path():
    return store.data_folder() / "recientes.json"


def get(project_key):
    items = files.read_json(_path()).get(project_key, [])
    return [x for x in items if isinstance(x, str)][:C.RECENT_LIMIT]


def remember(project_key, action_id):
    data = files.read_json(_path())
    items = [a for a in data.get(project_key, []) if a != action_id]
    data[project_key] = [action_id, *items][:C.RECENT_LIMIT]
    try:
        files.write_json(_path(), data)
    except OSError:
        pass  # forgetting a recent action is never worth an error message


def project_moved(old_key, new_key):
    files.move_key(_path(), old_key, new_key)
