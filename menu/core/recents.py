"""The actions used last in each project. Kept in their own small file (recientes.json, next to
proyectos.json) so they never fill the backups of the projects file."""
import json

from menu import constants as C
from menu.core import store


def _path():
    return store.data_folder() / "recientes.json"


def _read():
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def get(project_key):
    items = _read().get(project_key, [])
    return [x for x in items if isinstance(x, str)][:C.RECENT_LIMIT]


def remember(project_key, action_id):
    data = _read()
    items = [a for a in data.get(project_key, []) if a != action_id]
    data[project_key] = [action_id, *items][:C.RECENT_LIMIT]
    try:
        _path().parent.mkdir(parents=True, exist_ok=True)
        _path().write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass  # forgetting a recent action is never worth an error message
