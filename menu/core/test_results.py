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


HISTORY = 12   # how many runs the panel draws


def history(project_key):
    """The last runs, oldest first, as True (passed) / False (failed)."""
    item = _read().get(project_key)
    runs = item.get("historial") if isinstance(item, dict) else None
    if isinstance(runs, list) and all(isinstance(r, bool) for r in runs):
        return runs[-HISTORY:]
    last_run = last(project_key)
    return [last_run[0]] if last_run else []


def remember(project_key, passed, when=None):
    data = _read()
    runs = (history(project_key) + [bool(passed)])[-HISTORY:]
    data[project_key] = {"ok": bool(passed), "cuando": when if when is not None else time.time(), "historial": runs}
    try:
        _path().parent.mkdir(parents=True, exist_ok=True)
        _path().write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass  # the panel just shows nothing then
