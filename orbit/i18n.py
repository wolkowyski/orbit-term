"""The texts the user sees live in orbit/lang/<language>/*.json, never in the code.

Each file is a group: the key "help" in git.json is read as t("git.help"). A group is read the first time one of its
texts is needed. To add a language, copy the en folder with another name and translate the values: it appears by
itself in Orbit's settings. A text missing in that language is shown in English."""

import json
import os
import re
from pathlib import Path

from orbit.constants import APP_NAME, env

LANG_DIR = Path(__file__).resolve().parent / "lang"
DEFAULT_LANGUAGE = "en"

_PLURAL = re.compile(r"\{(\w+):((?:[^{}|]|\{\w+\})*)\|((?:[^{}|]|\{\w+\})*)\}")

_groups = {}
_language = None


def available_languages():
    return sorted(p.name for p in LANG_DIR.iterdir() if p.is_dir())


def _read(language, group):
    try:
        return json.loads((LANG_DIR / language / f"{group}.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _texts(group):
    if group not in _groups:
        texts = _read(DEFAULT_LANGUAGE, group)
        if language() != DEFAULT_LANGUAGE:
            texts.update(_read(language(), group))
        _groups[group] = texts
    return _groups[group]


def system_language():
    """The language of the computer, if Orbit speaks it."""
    if os.name == "nt":
        import ctypes

        code = {0x0A: "es"}.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "")
    else:
        code = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "")[:2]
    return code if code and (LANG_DIR / code).is_dir() else DEFAULT_LANGUAGE


def load(language=None):
    """Chooses a language: the given one, the one in ORBIT_LANG or the computer's. Returns it."""
    global _language
    language = language or env("LANG")
    if not language or not (LANG_DIR / language).is_dir():
        language = system_language()
    _groups.clear()
    _language = language
    return language


def language():
    return _language or load()


def language_name(code):
    return _read(code, "common").get("language_name", code)


def raw(key):
    """The value as stored (a text, a list...). Raises KeyError if it does not exist."""
    group, _, name = key.partition(".")
    return _texts(group)[name]


def has(key):
    group, _, name = key.partition(".")
    return name in _texts(group)


def about(what):
    """What something is for, or "" if its name already says it."""
    return t(f"about.{what}") if has(f"about.{what}") else ""


def t(key, **values):
    """The text for `key`, with {placeholders} filled from `values`. {app} is always the program's name, and
    {n:file|files} is one word or the other depending on whether `n` is one."""
    group, _, name = key.partition(".")
    text = _texts(group).get(name)
    if text is None:
        return f"<{key}>"
    text = text.replace("{app}", APP_NAME)
    if values:
        text = _PLURAL.sub(lambda m: m.group(2 if str(values[m.group(1)]) == "1" else 3), text).format(**values)
    return text
