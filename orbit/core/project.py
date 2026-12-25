"""The projects and the one that is open. Every part of the menu asks here for the current project's values."""

import copy
from pathlib import Path

from orbit import constants as C
from orbit.core import notes, recents, store, test_results, trash

projects = []  # the list as it is in proyectos.json (dictionaries)
current = None  # the open Project, or None


class Project:
    """An open project. Its values are read from the stored dictionary, so a change in Settings applies at
    once; `set` saves it in proyectos.json (and leaves it as it was if saving fails)."""

    FIELDS = {
        "name": "nombre",
        "folder_text": "carpeta",
        "favorite": "favorito",
        "start": "inicio",
        "tests_command": "comando_tests",
        "commands": "comandos",
        "tests": "tests",
        "environments": "entornos",
        "version_file": "version_archivo",
        "version_variable": "version_variable",
        "notes_file": "notas_archivo",
        "releases": "releases",
        "excluded": "excluidos",
        "editor": "editor",
        "use_colors": "colores",
        "separate_terminal": "terminal_aparte",
        "qt_variable": "variable_qt",
    }

    def __init__(self, data):
        self.data = data

    def __getattr__(self, name):
        fields = type(self).FIELDS
        if name in fields:
            return self.data[fields[name]]
        raise AttributeError(name)

    @property
    def folder(self):
        return Path(self.data["carpeta"])

    def set(self, field, value):
        key = self.FIELDS[field]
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
