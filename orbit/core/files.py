"""Reading, writing and deleting Orbit's own files. Every small JSON of the data folder goes through here."""

import json
import os
import stat
import sys


def read_json(path):
    """The dictionary kept in `path`, or {} if there is none or it cannot be read."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    """Writes the file in one go: to a temporary one that then takes its place, so it is never left half written.
    Raises OSError if it cannot (and the old file stays as it was)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _clear_read_only(function, path, _):
    os.chmod(path, stat.S_IWRITE)
    function(path)


def remove_tree(folder):
    """Deletes a folder. Git marks some of its files as read-only, and Windows does not delete those without
    clearing the mark first. Raises OSError if something could not be deleted."""
    import shutil  # not needed to open Orbit, and slow to load

    if sys.version_info >= (3, 12):
        shutil.rmtree(folder, onexc=_clear_read_only)
    else:
        shutil.rmtree(folder, onerror=_clear_read_only)


def move_key(path, old, new):
    """Renames a key of a JSON file (what was kept under a project's old folder)."""
    data = read_json(path)
    if old in data:
        data[new] = data.pop(old)
        write_json(path, data)
