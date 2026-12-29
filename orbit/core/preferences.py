"""The menu's own settings (not a project's): theme, language and what moves on the screen. They live in settings.json,
beside projects.json. A missing or broken file just means the defaults."""

from orbit.core import files, store

DEFAULTS = {
    "theme": "",
    "own_background": True,  # the background of the theme, and not the one of the terminal
    "language": "",
    "opening_animation": True,
    "opening_waits": True,  # and it does not go in until a key is pressed
    "transitions": True,
    "logo": True,  # on every screen with room for it, and when Orbit opens
    "moving_logo": True,
    "pointer_shapes": True,  # the pointer of the mouse says what is under it, where the terminal can change it
    "explanations": True,  # what the marked option is for, under the menus
    "hints": True,  # the gray texts that explain a screen
    "properties": False,  # everything about a project is in view, and not only the usual
}

_values = None


def path():
    return store.data_folder() / "settings.json"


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
    """Saves one setting at once (raises OSError if it cannot be written; then nothing changes). The rest stay as they
    are in the file: another Orbit may have changed them."""
    if _values is None:
        load()
    files.write_json(path(), {**_values, **files.read_json(path()), key: value})
    _values[key] = value


def flip(key):
    """Changes a yes / no that is seen at once. If it cannot be written it is only for now. Returns the new value."""
    value = not get(key)
    try:
        set(key, value)
    except OSError:
        _values[key] = value
    return value
