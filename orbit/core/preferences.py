"""The menu's own settings (not a project's): theme, language and what moves on the screen. They live in ajustes.json,
beside proyectos.json. A missing or broken file just means the defaults."""

from orbit.core import files, store

DEFAULTS = {"tema": "", "idioma": "", "inicio_animado": True, "transiciones": True, "logo_animado": True}

_values = None


def path():
    return store.data_folder() / "ajustes.json"


def load():
    global _values
    values = dict(DEFAULTS)
    data = files.read_json(path())
    for key, default in DEFAULTS.items():
        if isinstance(data.get(key), type(default)):
            values[key] = data[key]
    _values = values
    return values


def get(key):
    if _values is None:
        load()
    return _values[key]


def set(key, value):
    """Saves one setting at once (raises OSError if it cannot be written; then nothing changes)."""
    if _values is None:
        load()
    files.write_json(path(), {**_values, key: value})
    _values[key] = value
