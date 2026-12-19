"""The texts the user sees live in menu/lang/<language>/*.json, never in the code.

Each file is a group: the key "help" in git.json is read as t("git.help"). Nested objects add more dots.
To add a language, copy the es folder with another name (for example en) and translate the values; choose it
in the menu's settings or with the ORBIT_LANG environment variable. A text missing in that language falls back to Spanish."""
import json
import os
from pathlib import Path

from menu.constants import APP_NAME, env

LANG_DIR = Path(__file__).resolve().parent / "lang"
DEFAULT_LANGUAGE = "es"
APP_TOKEN = "{app}"

_texts = {}
_language = None


def available_languages():
    return sorted(p.name for p in LANG_DIR.iterdir() if p.is_dir())


def _flatten(prefix, data, out):
    for key, value in data.items():
        full = f"{prefix}.{key}"
        if isinstance(value, dict):
            _flatten(full, value, out)
        else:
            out[full] = value


def read_language(language):
    """All the texts of one language as {"group.key": value}."""
    texts = {}
    folder = LANG_DIR / language
    for path in sorted(folder.glob("*.json")):
        with open(path, encoding="utf-8") as file:
            _flatten(path.stem, json.load(file), texts)
    return texts


def load(language=None):
    """Loads a language (by default the one in ORBIT_LANG, or Spanish)."""
    global _texts, _language
    language = language or env("LANG") or DEFAULT_LANGUAGE
    if not (LANG_DIR / language).is_dir():
        language = DEFAULT_LANGUAGE
    texts = read_language(DEFAULT_LANGUAGE)
    if language != DEFAULT_LANGUAGE:
        texts.update(read_language(language))
    _texts, _language = texts, language
    return language


def language():
    if _language is None:
        load()
    return _language


def has(key):
    if _language is None:
        load()
    return key in _texts


def raw(key):
    """The value as stored (a text, a list...). Raises KeyError if it does not exist."""
    if _language is None:
        load()
    return _texts[key]


def t(key, **values):
    """The text for `key`, with {placeholders} filled from `values`. {app} is always the program's name."""
    if _language is None:
        load()
    text = _texts.get(key)
    if text is None:
        return f"<{key}>"
    text = text.replace(APP_TOKEN, APP_NAME)
    return text.format(**values) if values else text
