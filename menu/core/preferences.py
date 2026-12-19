"""The menu's own settings (not a project's): theme, language, the opening animation and the transitions. They live in
ajustes.json, beside proyectos.json. A missing or broken file just means the defaults."""
import json
import os

from menu.core import store

DEFAULTS = {"tema": "clasico", "idioma": "", "inicio_animado": True, "transiciones": True}

_values = None


def path():
    return store.data_folder() / "ajustes.json"


def load():
    global _values
    values = dict(DEFAULTS)
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if isinstance(data, dict):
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
    values = {**_values, key: value}
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    try:
        temporary.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    _values[key] = value
