"""Orbit's logo, in the colors of the theme and with its satellite going around.

It is pixel art: every letter of the terminal holds two square pixels, the upper and the lower half, so nothing is
stretched and any font can draw it. There is one drawing for each size, made for it, and not one made smaller."""

import math
from functools import lru_cache

from orbit.core import preferences
from orbit.ui import colors, style
from orbit.ui.text import width

TURN = 9.0  # seconds of a whole turn
STEPS = 32  # drawings in a turn: about a pixel of the ring in each one
TONES = 8  # colors of the tail; with more of them there is more to write in each drawing, and it looks the same
ZONE = "@logo"  # a click on it makes it spin
SPIN, SPIN_TURNS = 1.6, 2  # seconds that it takes, and the turns that it does besides its own
SPIN_FRAME = 1 / 30
ARRIVALS = 30  # drawings while the ring becomes the logo
TAIL = 1.35 * math.pi  # how far behind the satellite the ring is still lit

# The ring goes from `inside` to `outside` pixels away from the middle.
BIG = {
    "side": 16,
    "inside": 5.0,
    "outside": 7.05,
    "satellite": ("XXX", "XXX", "XXX"),
    "prompt": ("XX..", ".XX.", "..XX", "..XX", ".XX.", "XX.."),
    "letters": (
        "XXXXXXX...XXXXXXX...XX..XXXXXXXXXX",
        "XXXXXXXX..XXXXXXXX..XX..XXXXXXXXXX",
        "XX....XX..XX....XX..XX......XX....",
        "XX....XX..XX....XX..XX......XX....",
        "XXXXXXXX..XXXXXXX...XX......XX....",
        "XXXXXXX...XXXXXXXX..XX......XX....",
        "XX..XX....XX....XX..XX......XX....",
        "XX...XX...XX....XX..XX......XX....",
        "XX....XX..XXXXXXXX..XX......XX....",
        "XX....XX..XXXXXXX...XX......XX....",
    ),
}
SMALL = {
    "side": 10,
    "inside": 3.1,
    "outside": 5.0,
    "satellite": ("XX", "XX"),
    "prompt": ("X..", ".X.", "..X", ".X.", "X.."),
    "letters": (
        "XXXXX...XXXXX...XX..XXXXXX",
        "XX..XX..XX..XX..XX..XXXXXX",
        "XX..XX..XX..XX..XX....XX..",
        "XXXXX...XXXXX...XX....XX..",
        "XX.XX...XX..XX..XX....XX..",
        "XX..XX..XX..XX..XX....XX..",
        "XX..XX..XXXXX...XX....XX..",
    ),
}
SIZES = {"big": BIG, "small": SMALL}
GAP = 3  # pixels between the ring and the letters


def _stamp(pixels, drawing, x, y, what):
    for row, line in enumerate(drawing):
        for column, dot in enumerate(line):
            if dot == "X":
                pixels[x + column, y + row] = what


@lru_cache(maxsize=128)
def _pixels(size, step):
    """{(x, y): "text", "satellite", or how far behind the satellite that part of the ring is, from 0 to 1}."""
    art = SIZES[size]
    side, half = art["side"], art["side"] / 2
    angle = 2 * math.pi * (step / STEPS - 1 / 8)
    satellite, away = art["satellite"], (art["inside"] + art["outside"]) / 2
    long = len(satellite)
    sx = round(half + away * math.cos(angle) - long / 2)
    sy = round(half + away * math.sin(angle) - long / 2)
    pixels = {}
    for y in range(side):
        for x in range(side):
            dx, dy = x + 0.5 - half, y + 0.5 - half
            beside = sx - 1 <= x <= sx + long and sy - 1 <= y <= sy + long  # it is a pixel away from the ring
            if art["inside"] <= math.hypot(dx, dy) <= art["outside"] and not beside:
                behind = (angle - math.atan2(dy, dx)) % (2 * math.pi) / TAIL
                pixels[x, y] = min(TONES, round(behind * TONES)) / TONES
    prompt, letters = art["prompt"], art["letters"]
    _stamp(pixels, prompt, math.ceil((side - len(prompt[0])) / 2), (side - len(prompt)) // 2, "text")
    _stamp(pixels, letters, side + GAP, (side - len(letters)) // 2, "text")
    _stamp(pixels, satellite, sx, sy, "satellite")
    return pixels


def _arriving(size, step, arrived):
    """The pixels while the logo is being made: at first only the ring, in the middle, that goes to its place while the
    letters come out one after the other. `arrived`: from 0 to ARRIVALS."""
    pixels, side = _pixels(size, step), SIZES[size]["side"]
    if arrived >= ARRIVALS:
        return pixels
    part = arrived / ARRIVALS
    letters = len(SIZES[size]["letters"][0]) + GAP
    away = round((1 - part) ** 3 * letters / 2)  # fast at first, and soft when it gets there
    placed = {}
    for (x, y), what in pixels.items():
        if what == "text":
            # Each column begins a bit later than the one at its left. The one inside the ring goes with it.
            seen = min(1.0, max(0.0, part * 2.2 - 0.3 - 0.9 * x / (side + letters)))
            inside = x < side
            if seen and (inside or x >= away + side):
                placed[x + away * inside, y] = ("text", round(seen * TONES) / TONES)
        else:
            placed[x + away, y] = what
    return placed


def _color(what):
    """The color of a pixel: «#RRGGBB», or the code of one of the 16 of the terminal."""
    if isinstance(what, tuple):  # letters that are coming out
        text, back = style.tone("text"), style.tone("back")
        return colors.mix(back, text, what[1]) if text.startswith("#") and back.startswith("#") else text
    if what == "text":
        return style.tone("text")
    if what == "satellite":
        return style.tone("yellow")
    lit, dim = style.tone("cyan"), style.tone("ring")
    if not (lit.startswith("#") and dim.startswith("#")):
        return lit if what < 0.6 else dim
    return colors.mix(lit, dim, what)


def _cell(above, below):
    """A letter of the terminal with the colors of its two halves."""
    if above == below:
        return ("█", above, None) if above else (" ", None, None)
    if not (above and below):
        return ("▀", above, None) if above else ("▄", below, None)
    if above.startswith("#") and below.startswith("#"):
        return "▀", above, below
    return "█", above, None  # with only 16 colors there are no two in one letter


@lru_cache(maxsize=256)
def _rows(size, step, _look, arrived):
    pixels, side = _arriving(size, step, arrived), SIZES[size]["side"]
    wide = side + GAP + len(SIZES[size]["letters"][0])
    rows = []
    for y in range(0, side, 2):
        row, before = "", None
        for x in range(wide):
            both = (_color(pixels[x, z]) if (x, z) in pixels else None for z in (y, y + 1))
            char, letters, back = _cell(*both)
            if style.enabled() and (letters, back) != before and char != " ":
                row += style.RESET + style.painted(letters, back)
                before = letters, back
            elif char == " " and before and before[1]:
                row, before = row + style.RESET, None
            row += char
        rows.append(row + (style.RESET if style.enabled() else ""))
    return rows


def rows(size, moment=0.0, arrived=1.0):
    """The logo as rows of text. `size`: "big" (8 rows) or "small" (5). `moment`: seconds since it began to turn.
    `arrived`: from 0, only the ring in the middle, to 1, the whole logo."""
    return _rows(size, int(moment / TURN * STEPS) % STEPS, style.look(), round(arrived * ARRIVALS))


def columns(size):
    return width(rows(size)[0])


def place(size, wide):
    """(first column, the one after the last) of the logo in the middle of `wide` columns."""
    start = max(0, (wide - columns(size)) // 2)
    return start, start + columns(size)


class Clock:
    """Whether a screen has the logo, how far it has turned, and when to draw it again."""

    def __init__(self, moves=True):
        self.wanted = preferences.get("logo")
        self.moves = moves and preferences.get("moving_logo")
        self.shown = False  # the screen says if there was room for it
        self._spun = None  # when it was made to spin
        self._step = None

    def spin(self, now):
        if self.moves:
            self._spun = now

    def _spinning(self, now):
        return self._spun is not None and now - self._spun < SPIN

    def moment(self, now):
        if not self.moves:
            return 0.0
        if self._spinning(now):  # fast at first, and it ends at its own pace
            left = 1 - (now - self._spun) / SPIN
            return now + SPIN_TURNS * TURN * (1 - left**3)
        return now

    def tick(self, now):
        """(draw again now, when to look again or None)."""
        if not (self.moves and self.shown):
            return False, None
        if self._spinning(now):
            self._step = None
            return True, now + SPIN_FRAME
        step = int(now / TURN * STEPS) + 1
        changed, self._step = step != self._step, step
        return changed, step * TURN / STEPS
