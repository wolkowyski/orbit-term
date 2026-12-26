"""Where the projects are kept: projects.json in the user's settings folder (on Windows %APPDATA%\\Orbit),
never inside a project, so Orbit does not touch the projects' Git."""

import copy
import json
import os
import re
import time
from pathlib import Path

from orbit import constants as C
from orbit.core import files, old_data
from orbit.i18n import t

_up_to_date = set()  # data folders already seen


def config_path():
    """Where projects.json is. The ORBIT_MENU_CONFIG variable can point somewhere else."""
    custom = C.env("MENU_CONFIG")
    path = Path(custom) if custom else _usual_path()
    if path.parent not in _up_to_date:
        _up_to_date.add(path.parent)
        old_data.bring_up_to_date(path.parent)
    return path


def _usual_path():
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    bring_old_data(root / C.OLD_DATA_FOLDER, root / C.DATA_FOLDER)
    return root / C.DATA_FOLDER / "projects.json"


def bring_old_data(old, new):
    """The first time after the change of name, the data of Pykito Menu is copied to Orbit's folder (the old
    folder stays as it was, just in case)."""
    if new.exists() or not old.is_dir():
        return
    import shutil

    try:
        shutil.copytree(old, new)
    except OSError:
        pass  # then Orbit starts with an empty list; the old folder is still there


def data_folder():
    return config_path().parent


def backups_folder():
    return data_folder() / "backups"


def qt_variable_for(name):
    """The environment variable that tells a project which PySide to use: SimpleWorship -> SIMPLEWORSHIP_QT."""
    base = re.sub(r"[^A-Za-z0-9]", "", name).upper()
    return f"{base}_QT" if base else C.GENERIC_QT_VARIABLE


def default_excluded(folder):
    """If the menu's own folder is inside the project, it does not go into zips nor counts as a change."""
    try:
        relative = C.PROGRAM_ROOT.resolve().relative_to(Path(folder).resolve())
    except (OSError, ValueError):
        return []
    return [relative.as_posix()] if str(relative) != "." else []


def new_project(name, folder, **values):
    """A project as projects.json keeps it. An empty value means that Orbit finds it out by itself."""
    return {
        "name": name,
        "folder": str(folder),
        "favorite": False,
        "start": "",  # the command that starts it
        "tests_command": "",  # the command that runs its tests
        "commands": [],  # the ones the user added: name, command, folder
        "tests": "",  # folder of the tests (Python)
        "environments": [],  # virtual environments (Python)
        "version_file": "",
        "version_variable": "",
        "notes_file": "",
        "releases": "",
        "excluded": default_excluded(folder),
        "editor": "code",
        "use_colors": True,
        "separate_terminal": False,
        "qt_variable": qt_variable_for(name),
        **values,
    }


def normalize_environment(data):
    if not isinstance(data, dict):
        return None
    name, folder = data.get("name"), data.get("folder")
    if not (isinstance(name, str) and name.strip() and isinstance(folder, str) and folder.strip()):
        return None
    binding = data.get("binding")
    return {"name": name.strip(), "folder": folder.strip(), "binding": binding if binding in C.QT_BINDINGS else ""}


def normalize_command(data):
    if not isinstance(data, dict):
        return None
    name, command, folder = (data.get(key) for key in ("name", "command", "folder"))
    if not (isinstance(name, str) and name.strip() and isinstance(command, str) and command.strip()):
        return None
    return {"name": name.strip(), "command": command.strip(), "folder": folder if isinstance(folder, str) else ""}


def normalize_project(data):
    """A project read from the file, with all its values. None if it is too broken to use."""
    if not isinstance(data, dict):
        return None
    name, folder = data.get("name"), data.get("folder")
    if not (isinstance(name, str) and name.strip() and isinstance(folder, str) and folder.strip()):
        return None
    project = new_project(name.strip(), folder.strip())
    lists = {
        "environments": normalize_environment,
        "commands": normalize_command,
        "excluded": lambda name: name if isinstance(name, str) and name.strip() else None,
    }
    for key, default in project.items():
        value = data.get(key)
        if key in lists and isinstance(value, list):
            project[key] = [item for item in map(lists[key], value) if item]
        elif key not in ("name", "folder", *lists) and isinstance(value, type(default)):
            project[key] = value
    return project


def make_backup(path):
    """Before rewriting projects.json, keeps a dated copy in the backups folder (the last MAX_BACKUPS stay).
    If the copy cannot be made nothing happens: it must never stop the saving. Returns the copy or None."""
    try:
        if not path.is_file():
            return None
        folder = backups_folder()
        folder.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes()
        copies = sorted(folder.glob("projects_*.json"))
        if copies and copies[-1].read_bytes() == data:
            return None
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        target, number = folder / f"projects_{stamp}.json", 2
        while target.exists():
            target = folder / f"projects_{stamp}_{number}.json"
            number += 1
        target.write_bytes(data)
        for old in sorted(folder.glob("projects_*.json"))[: -C.MAX_BACKUPS]:
            old.unlink()
        return target
    except OSError:
        return None


_last_seen = []  # the projects as this window last read or wrote them
_last_stamp = None  # and the date of the file then


def _stamp(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def _remember(projects):
    global _last_seen, _last_stamp
    _last_seen, _last_stamp = copy.deepcopy(projects), _stamp(config_path())


def _read(path):
    """The projects of the file. Raises OSError, or ValueError if it is damaged."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))  # Notepad and PowerShell add a mark at the start
    items = old_data.projects(data)
    if items is None:
        raise ValueError(t("projects.no_list"))
    return [p for p in map(normalize_project, items) if p]


def load():
    """Reads projects.json. Returns (projects, warning text or "")."""
    path = config_path()
    projects, warning = [], ""
    try:
        projects = _read(path)
    except FileNotFoundError:
        pass
    except OSError as error:
        warning = t("projects.read_failed", path=path, error=error)
    except ValueError as error:
        # The broken file is moved aside (to backups) instead of overwritten, so nothing is lost.
        try:
            backups_folder().mkdir(parents=True, exist_ok=True)
            aside = backups_folder() / f"damaged_{time.strftime('%Y-%m-%d_%H-%M-%S')}.json"
            os.replace(path, aside)
            warning = t("projects.damaged_moved", error=error, name=aside.name)
        except OSError:
            warning = t("projects.damaged", error=error)
    _remember(projects)
    return projects, warning


def changed_outside():
    """True if another window of Orbit (or an editor) wrote the file after this one read it."""
    return _stamp(config_path()) not in (None, _last_stamp)


def _join_other_window(projects):
    """With two windows of Orbit open, saving in one must not undo what the other saved: projects this window did
    not touch are taken as they are in the file, and the new ones are added."""
    try:
        there = {p["folder"]: p for p in _read(config_path())}
    except (OSError, ValueError):
        return
    before = {p["folder"]: p for p in _last_seen}
    kept = []
    for project in projects:
        key = project["folder"]
        if project == before.get(key):
            if key not in there:
                continue  # removed in the other window
            project.update(there[key])
        kept.append(project)
    here = {p["folder"] for p in projects}
    projects[:] = kept + [p for key, p in there.items() if key not in before and key not in here]


def save(projects):
    """Writes projects.json, keeping a copy of the previous one in backups."""
    path = config_path()
    if changed_outside():
        _join_other_window(projects)
    path.parent.mkdir(parents=True, exist_ok=True)
    make_backup(path)
    files.write_json(path, {"version": 2, "projects": projects})
    _remember(projects)
