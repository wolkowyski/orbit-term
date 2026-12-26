"""The projects and the one that is open. Every part of the menu asks here for the current project's values."""

import copy
from pathlib import Path

from orbit import constants as C
from orbit.core import notes, recents, store, test_results, trash

projects = []  # the list as it is in projects.json (dictionaries)
current = None  # the open Project, or None


class Project:
    """An open project. Its values are read from the stored dictionary, so a change in Settings applies at
    once; `set` saves it in projects.json (and leaves it as it was if saving fails)."""

    def __init__(self, data):
        self.data = data

    def __getattr__(self, name):
        try:
            return self.data[name]
        except KeyError:
            raise AttributeError(name) from None

    @property
    def folder_text(self):
        return self.data["folder"]

    @property
    def folder(self):
        return Path(self.data["folder"])

    def set(self, field, value):
        key = "folder" if field == "folder_text" else field
        previous = self.data.get(key)
        self.data[key] = copy.deepcopy(value)
        try:
            store.save(projects)
        except OSError:
            self.data[key] = previous
            raise
        if field == "folder_text" and previous != value:
            for kept in (notes, recents, test_results, trash):  # what Orbit remembers of a project goes by its folder
                try:
                    kept.project_moved(previous, value)
                except OSError:
                    pass


def activate(data):
    global current
    current = Project(data)
    return current


def deactivate():
    global current
    current = None


def load():
    """Reads the projects. Returns a warning text or ""."""
    global projects
    projects, warning = store.load()
    return warning


def reload_if_changed():
    """Another window of Orbit may have added or changed projects."""
    if store.changed_outside():
        load()


def save():
    store.save(projects)


def folder():
    """The open project's folder (or the menu's own folder when no project is open)."""
    return current.folder if current is not None else C.PROGRAM_ROOT
