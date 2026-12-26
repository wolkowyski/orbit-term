"""Orbit's logo in letters of the terminal, in the colors of the theme, with its satellite going around. It is drawn by
tools/logo.py."""

import json
from functools import lru_cache
from pathlib import Path

from orbit.ui import style
from orbit.ui.text import width

FILE = Path(__file__).resolve().parent.parent / "assets" / "logo.json"
TURN = 9.0  # seconds of a whole turn
COLORS = {"c": "cyan", "y": "yellow", "g": "gray"}

plain = False  # the console lacks the signs with quarters of a letter: the drawing has only halves


@lru_cache(maxsize=1)
def _drawings():
    return json.loads(FILE.read_text(encoding="utf-8"))


def _painted(characters, colors):
    if not style.enabled():
        return characters
    out, before = "", " "
    for char, color in zip(characters, colors, strict=True):
        if color != before and char != " ":
            out += style.RESET + (f"\033[{style.PALETTE[COLORS[color]][0]}m" if color in COLORS else style.BOLD)
            before = color
        out += char
    return out + style.RESET


@lru_cache(maxsize=256)
def _rows(size, step, _look):
    drawing = _drawings()[size]
    return [
        _painted(*planet) + _painted(*name)
        for planet, name in zip(drawing["planet"][step], drawing["name"], strict=True)
    ]


def rows(size, moment=0.0):
    """The logo as rows of text. `size`: "big" (8 rows) or "small" (5). `moment`: seconds since it began to turn."""
    size += " plain" if plain else ""
    steps = len(_drawings()[size]["planet"])
    return _rows(size, int(moment / TURN * steps) % steps, (style.theme(), style.PALETTE["cyan"][0], style.enabled()))


def next_step(moment):
    """The moment of the next drawing, to know when to look again."""
    one = TURN / len(_drawings()["big"]["planet"])
    return (int(moment / one) + 1) * one


def columns(size):
    return width(rows(size)[0])
