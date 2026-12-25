"""What is left to do in each project: a short list, kept in Orbit's data folder and never inside the project."""

from orbit.core import files, store


def _path():
    return store.data_folder() / "pendientes.json"


def all_of(project_key):
    """[{"texto", "hecho", "cuando"}] of a project, in the order they were written."""
    notes = files.read_json(_path()).get(project_key)
    return (
        [n for n in notes if isinstance(n, dict) and isinstance(n.get("texto"), str)] if isinstance(notes, list) else []
    )


def pending(project_key):
    return [n for n in all_of(project_key) if not n.get("hecho")]


def save(project_key, notes):
    """Raises OSError if they cannot be written."""
    files.write_json(_path(), {**files.read_json(_path()), project_key: notes})


def project_moved(old_key, new_key):
    files.move_key(_path(), old_key, new_key)
