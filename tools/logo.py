"""Draws the logo that Orbit shows in the terminal: a planet with a prompt inside, the satellite that goes around it
and the rest of the name. Writes orbit/assets/logo.json, in two sizes and with the satellite in every place of its turn.

    python tools/logo.py            (add --show to only see it)

The shapes are the ones of docs/img/logo-*.svg. Each letter of the terminal is 2 x 2 blocks, and a block is on if the
shapes cover enough of it. Some consoles lack the signs with quarters: «plain» is for them, with only upper and lower
halves."""

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = 24  # places of the satellite in a turn
BLOCKS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"  # by which of its four parts are on: 1, 2, 4 and 8
FINE = 6  # points looked at in each side of a block

# (rows, stroke, stroke of the ring, how much of a block has to be covered, blocks across a letter)
SIZES = {
    "big": (8, 10, 11, 0.42, 2),
    "small": (5, 11, 11, 0.44, 2),
    "big plain": (8, 10, 11, 0.4, 1),
    "small plain": (5, 11, 11, 0.5, 1),
}


def to_segment(x, y, ax, ay, bx, by):
    """Distance from a point to a line."""
    long = (bx - ax) ** 2 + (by - ay) ** 2
    part = max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / long)) if long else 0
    return math.hypot(x - ax - part * (bx - ax), y - ay - part * (by - ay))


def to_half_circle(x, y, cx, cy, radius):
    """Distance to the right half of a circle: the curves of R and B."""
    if x >= cx:
        return abs(math.hypot(x - cx, y - cy) - radius)
    return min(math.hypot(x - cx, y - cy - radius), math.hypot(x - cx, y - cy + radius))


def letters(stroke):
    """R, B, I and T, from x = 114."""
    lines = [(114, 22, 114, 78), (114, 22, 132, 22), (132, 50, 114, 50), (126, 50, 147, 78)]
    lines += [(164, 22, 164, 78), (164, 22, 180, 22), (180, 48, 164, 48), (164, 48, 182, 48), (182, 78, 164, 78)]
    lines += [(218, 22, 218, 78), (236, 22, 276, 22), (256, 22, 256, 78)]
    curves = [(132, 36, 14), (180, 35, 13), (182, 63, 15)]

    def look(x, y):
        near = min(*(to_segment(x, y, *line) for line in lines), *(to_half_circle(x, y, *curve) for curve in curves))
        return "text" if near <= stroke / 2 else None

    return look


def planet(turn, stroke):
    """The ring, bright behind the satellite and dim before it, with the prompt inside. `turn`: from 0 to 1."""
    angle = 2 * math.pi * (turn - 1 / 8)
    sx, sy = 50 + 40 * math.cos(angle), 50 + 40 * math.sin(angle)

    def look(x, y):
        if min(to_segment(x, y, 40, 32, 60, 50), to_segment(x, y, 60, 50, 40, 68)) <= stroke / 2:
            return "text"
        away = math.hypot(x - sx, y - sy)
        if away <= 10:
            return "yellow"
        if away <= 15 or abs(math.hypot(x - 50, y - 50) - 40) > stroke / 2:
            return None
        behind = (angle - math.atan2(y - 50, x - 50)) % (2 * math.pi)
        return "yellow" if behind < 0.75 else "cyan" if behind < math.pi else "gray"

    return look


def drawn(look, rows, left, right, enough, across):
    """[(characters, first letters of their colors)] of what `look` says, from one x to another. A letter of a terminal
    is twice as tall as it is wide."""
    tall = 100 / rows / 2
    columns, side = round((right - left) / tall), tall / across
    result = []
    for row in range(rows):
        characters, colors = "", ""
        for column in range(columns):
            on, seen = 0, {}
            for block in range(2 * across):
                x, y = left + (across * column + block % across) * side, (2 * row + block // across) * tall
                points = [
                    look(x + (i + 0.5) * side / FINE, y + (j + 0.5) * tall / FINE)
                    for i in range(FINE)
                    for j in range(FINE)
                ]
                covered = [color for color in points if color]
                if len(covered) / len(points) > enough:
                    on |= 1 << block if across == 2 else 3 << 2 * block
                    for color in covered:
                        seen[color] = seen.get(color, 0) + 1
            characters += BLOCKS[on]
            colors += max(seen, key=seen.get)[0] if seen else " "
        result.append([characters, colors])
    return result


def logo(rows, stroke, ring, enough, across):
    turns = [drawn(planet(step / STEPS, ring), rows, 0, 100, enough, across) for step in range(STEPS)]
    return {"name": drawn(letters(stroke), rows, 100 if rows < 8 else 104, 284, enough, across), "planet": turns}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--show", action="store_true")
    show = parser.parse_args().show
    sizes = {name: logo(*size) for name, size in SIZES.items()}
    if not show:
        text = json.dumps(sizes, ensure_ascii=False, separators=(",", ":"))
        (ROOT / "orbit" / "assets" / "logo.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    for size in sizes.values():
        for step in (0, 8, 16):
            print("\n".join(p[0] + n[0] for p, n in zip(size["planet"][step], size["name"], strict=True)), "\n")


if __name__ == "__main__":
    main()
