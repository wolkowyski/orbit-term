"""How the last run of each project's tests ended, for the project's panel. Kept in test_results.json, next to
projects.json, so it never touches the project nor fills the backups."""

import time

from orbit.core import files, store


def _path():
    return store.data_folder() / "test_results.json"


def _read():
    return files.read_json(_path())


def last(project_key):
    """(passed, when as a timestamp) of the last run, or None if they were never run from the menu."""
    item = _read().get(project_key)
    if isinstance(item, dict) and isinstance(item.get("ok"), bool) and isinstance(item.get("when"), (int, float)):
        return item["ok"], item["when"]
    return None


HISTORY = 12  # how many runs the panel draws


def history(project_key):
    """The last runs, oldest first, as True (passed) / False (failed)."""
    item = _read().get(project_key)
    runs = item.get("history") if isinstance(item, dict) else None
    if isinstance(runs, list) and all(isinstance(r, bool) for r in runs):
        return runs[-HISTORY:]
    last_run = last(project_key)
    return [last_run[0]] if last_run else []


def failed(project_key):
    """The names of the tests that failed the last time they were run."""
    item = _read().get(project_key)
    names = item.get("failed") if isinstance(item, dict) else None
    return [name for name in names if isinstance(name, str)] if isinstance(names, list) else []


def remember(project_key, passed, when=None, failures=()):
    data = _read()
    runs = (history(project_key) + [bool(passed)])[-HISTORY:]
    data[project_key] = {
        "ok": bool(passed),
        "when": when if when is not None else time.time(),
        "history": runs,
        "failed": list(failures),
    }
    _write(data)


def remember_repeated(project_key, repeated, failures):
    """After running again only some tests: the ones that pass now are not among the failed any more."""
    data = _read()
    if isinstance(data.get(project_key), dict):
        still = [name for name in failed(project_key) if name not in repeated]
        data[project_key]["failed"] = [*still, *failures]
        _write(data)


def forget(project_key):
    """How the last run ended is not said any more. The ones before it are still known."""
    data = _read()
    if isinstance(data.get(project_key), dict):
        data[project_key] = {"history": history(project_key)[:-1]}
        _write(data)


def _write(data):
    try:
        files.write_json(_path(), data)
    except OSError:
        pass  # the panel just shows nothing then


def project_moved(old_key, new_key):
    files.move_key(_path(), old_key, new_key)
