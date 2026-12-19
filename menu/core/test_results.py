"""How the last run of each project's tests ended, for the project's panel. Kept in pruebas.json, next to
proyectos.json, so it never touches the project nor fills the backups."""
import json
import time

from menu.core import store


def _path():
    return store.data_folder() / "pruebas.json"


def _read():
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def last(project_key):
    """(passed, when as a timestamp) of the last run, or None if they were never run from the menu."""
    item = _read().get(project_key)
    if isinstance(item, dict) and isinstance(item.get("ok"), bool) and isinstance(item.get("cuando"), (int, float)):
        return item["ok"], item["cuando"]
    return None


def remember(project_key, passed, when=None):
    data = _read()
    data[project_key] = {"ok": bool(passed), "cuando": when if when is not None else time.time()}
    try:
        _path().parent.mkdir(parents=True, exist_ok=True)
        _path().write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass  # the panel just shows nothing then
