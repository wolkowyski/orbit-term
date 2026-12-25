"""Orbit's trash: what «Deshacer cambios» and «Borrar los últimos commits» remove is kept here for a while, so it
can come back. It lives in the data folder (papelera/), never inside a project. Each entry is a folder with a
papelera.json that says what it holds; files keep their place inside the project under archivos/."""

import re
import time
from pathlib import Path

from orbit.core import files, store

KEEP_DAYS = 14
MANIFEST = "papelera.json"
FILES_FOLDER = "archivos"
FILES, COMMITS = "archivos", "commits"


class Entry:
    def __init__(self, folder, project, kind, when, files=(), branch="", ref="", commits=()):
        self.folder = folder
        self.project = project  # the project's folder, as text (the same key proyectos.json uses)
        self.kind, self.when = kind, when  # FILES or COMMITS
        self.files = list(files)  # relative paths, with /
        self.branch = branch  # COMMITS: the branch the commits were removed from
        self.ref = ref  # COMMITS: the Git reference that keeps them
        self.commits = list(commits)  # COMMITS: «short hash  subject» of each removed commit

    @property
    def id(self):
        return self.folder.name

    def expires(self):
        return self.when + KEEP_DAYS * 86400


def folder():
    return store.data_folder() / "papelera"


def _new_folder(project_name, now):
    slug = re.sub(r"[^A-Za-z0-9]+", "-", project_name).strip("-").lower() or "proyecto"
    base = folder() / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}-{slug}"
    target, n = base, 2
    while target.exists():
        target, n = Path(f"{base}-{n}"), n + 1
    return target


def _write(entry):
    data = {
        "proyecto": entry.project,
        "tipo": entry.kind,
        "cuando": entry.when,
        "archivos": entry.files,
        "rama": entry.branch,
        "ref": entry.ref,
        "commits": entry.commits,
    }
    files.write_json(entry.folder / MANIFEST, data)


def _read(path):
    data = files.read_json(path / MANIFEST)
    try:
        return Entry(
            path,
            str(data["proyecto"]),
            str(data["tipo"]),
            float(data["cuando"]),
            list(data.get("archivos") or []),
            str(data.get("rama") or ""),
            str(data.get("ref") or ""),
            list(data.get("commits") or []),
        )
    except (ValueError, KeyError, TypeError):
        return None


def save_files(project_key, project_name, base, names, now=None):
    """Copies the files (or folders) `names`, relative to `base`, into a new entry. Returns the entry, or raises
    OSError if they could not be kept (then nothing should be removed)."""
    import shutil  # not needed to open Orbit, and slow to load

    now = time.time() if now is None else now
    entry = Entry(_new_folder(project_name, now), project_key, FILES, now)
    target_root = entry.folder / FILES_FOLDER
    try:
        target_root.mkdir(parents=True)
        for name in names:
            source = Path(base) / name
            target = target_root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, symlinks=True)
            elif source.exists() or source.is_symlink():
                shutil.copy2(source, target, follow_symlinks=False)
            else:
                continue
            entry.files.append(Path(name).as_posix())
        _write(entry)
    except OSError:
        shutil.rmtree(entry.folder, ignore_errors=True)
        raise
    return entry


def save_commits(project_key, project_name, branch, ref, commits, now=None):
    """Writes the entry of removed commits. The commits themselves stay in the project's repository, kept alive
    by `ref` (created by the caller)."""
    now = time.time() if now is None else now
    entry = Entry(
        _new_folder(project_name, now), project_key, COMMITS, now, branch=branch, ref=ref, commits=list(commits)
    )
    entry.folder.mkdir(parents=True)
    _write(entry)
    return entry


def update(entry):
    _write(entry)


def entries(project_key=None, now=None):
    """The entries still kept, newest first (only one project's with `project_key`)."""
    now = time.time() if now is None else now
    found = []
    if folder().is_dir():
        for path in folder().iterdir():
            entry = _read(path) if path.is_dir() else None
            if entry and entry.expires() > now and (project_key is None or entry.project == project_key):
                found.append(entry)
    return sorted(found, key=lambda e: e.when, reverse=True)


def expired(now=None):
    """Entries older than KEEP_DAYS. A folder without a readable papelera.json counts from its own date: it may
    be one that another window of Orbit is still writing, and what it keeps is somebody's work."""
    now = time.time() if now is None else now
    old = []
    if folder().is_dir():
        for path in folder().iterdir():
            if path.is_dir():
                entry = _read(path) or Entry(path, "", "", path.stat().st_mtime)
                if entry.expires() <= now:
                    old.append(entry)
    return old


def remove(entry):
    try:
        files.remove_tree(entry.folder)
    except OSError:
        pass  # something has it open: it is tried again the next time Orbit opens


def project_moved(old_key, new_key):
    """The entries of a project whose folder moved are still its own."""
    for entry in entries(old_key):
        entry.project = new_key
        _write(entry)


def stored_path(entry, name):
    return entry.folder / FILES_FOLDER / name


def restore_files(entry, base, overwrite=False):
    """Puts the entry's files back in `base`. Returns (restored, skipped because they already exist)."""
    import shutil  # not needed to open Orbit, and slow to load

    restored, skipped = [], []
    for name in entry.files:
        source, target = stored_path(entry, name), Path(base) / name
        if target.exists() and not overwrite:
            skipped.append(name)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target, follow_symlinks=False)
        restored.append(name)
    return restored, skipped
