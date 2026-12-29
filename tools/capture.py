"""Makes the pictures and animations of the README: the real Orbit, with the made-up projects of tools/demo.py.

    python tools/capture.py --font JetBrainsMono.ttf --symbols seguisym.ttf        (needs Pillow; Python 3.13 or newer)

--symbols is a second font for the signs the first one lacks. The animations are recorded with the clock, so they go
at the speed Orbit goes, and saved without loss at twice the size they are shown. Each picture is made twice: for a
wide screen and, in a narrow terminal, for a phone (-phone). They go to docs/img/en and docs/img/es."""

import argparse
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import demo  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from orbit.term.base import Terminal  # noqa: E402
from orbit.term.events import Key  # noqa: E402
from orbit.ui.text import char_width  # noqa: E402

CODE = re.compile(r"\033\[([0-9;?]*)([A-Za-z])")
INK, PAPER = "#D6D6D6", "#1B1B1D"
CELL = (10, 21)  # size of a letter, before enlarging
EDGE = 16
# The quarters of a letter that each of these signs fills: 1 and 2 above, 4 and 8 below
QUARTERS = dict(zip("▘▝▀▖▌▞▛▗▚▐▜▄▙▟█", range(1, 16), strict=True))


class Screen:
    """Enough of a terminal to know the letter and the colors of every cell."""

    def __init__(self, columns, rows):
        self.columns, self.rows = columns, rows
        self.cells = {}  # {(row, column): (letter, color, background, bold)}
        self.row = self.column = 0
        self.cursor = False
        self._plain()

    def _plain(self):
        self.ink = self.paper = None
        self.bold = self.inverse = False

    def feed(self, data):
        at = 0
        while at < len(data):
            found = CODE.match(data, at)
            if found:
                self._code(*found.groups())
                at = found.end()
                continue
            ink, paper = (self.paper or PAPER, self.ink or INK) if self.inverse else (self.ink, self.paper)
            self.cells[self.row, self.column] = (data[at], ink, paper, self.bold)
            self.column += max(1, char_width(data[at]))
            at += 1

    def _code(self, values, final):
        if values.startswith("?"):
            self.cursor = final == "h" if values == "?25" else self.cursor
            return
        numbers = [int(n or 0) for n in values.split(";")]
        if final == "H":
            self.row, self.column = numbers[0] - 1, numbers[1] - 1
        elif final == "K":
            for column in range(self.column, self.columns):
                self.cells[self.row, column] = (" ", None, self.paper, False)
        elif final == "m":
            self._style(numbers)

    def _style(self, codes):
        while codes:
            code = codes.pop(0)
            if code == 0:
                self._plain()
            elif code == 1:
                self.bold = True
            elif code == 7:
                self.inverse = True
            elif code in (38, 48):  # 38;2;red;green;blue: the themes used here have no other colors
                color = "#{:02X}{:02X}{:02X}".format(*codes[1:4])
                del codes[:4]
                self.ink, self.paper = (color, self.paper) if code == 38 else (self.ink, color)

    def copy(self):
        other = Screen(self.columns, self.rows)
        other.cells = dict(self.cells)
        other.row, other.column, other.cursor = self.row, self.column, self.cursor
        return other


class Pen:
    """Draws a Screen as a picture."""

    def __init__(self, font, symbols, scale):
        self.scale = scale
        self.letters = [ImageFont.truetype(font, round(16 * scale)), ImageFont.truetype(font, round(16 * scale))]
        self.letters[1].set_variation_by_axes([700])
        self.letters[0].set_variation_by_axes([400])
        self.symbols = ImageFont.truetype(symbols, round(14 * scale))
        self.missing = bytes(self.letters[0].getmask("\uffff"))

    def picture(self, screen, paper):
        width, height, edge = CELL[0] * self.scale, CELL[1] * self.scale, EDGE * self.scale
        size = round(screen.columns * width + 2 * edge), round(screen.rows * height + 2 * edge)
        image = Image.new("RGB", size, paper)
        draw = ImageDraw.Draw(image)
        for (row, column), (letter, ink, back, bold) in sorted(screen.cells.items()):
            if row >= screen.rows or column >= screen.columns:
                continue
            x, y = edge + column * width, edge + row * height
            box = [round(x), round(y), round(x + width) - 1, round(y + height) - 1]
            if back and back != paper:
                draw.rectangle(box, fill=back)
            if letter != " ":
                self._letter(draw, letter, ink or INK, bold, x, y, width, height)
        if screen.cursor:
            x, y = edge + screen.column * width, edge + screen.row * height
            draw.rectangle([x, y + height * 0.1, x + max(1, self.scale * 1.5), y + height * 0.9], fill=INK)
        return image

    def _letter(self, draw, letter, ink, bold, x, y, width, height):
        block = "▁▂▃▄▅▆▇█".find(letter) + 1
        if letter in QUARTERS:
            for part in range(4):
                if QUARTERS[letter] >> part & 1:
                    left, top = x + part % 2 * width / 2, y + part // 2 * height / 2
                    draw.rectangle(
                        [round(left), round(top), round(left + width / 2) - 1, round(top + height / 2) - 1], fill=ink
                    )
        elif block:
            draw.rectangle(
                [round(x), round(y + height * (8 - block) / 8), round(x + width) - 1, round(y + height) - 1], fill=ink
            )
        elif letter in "▏┃":
            left, thick = (x, self.scale * 1.5) if letter == "▏" else (x + width / 2 - self.scale, self.scale * 3)
            draw.rectangle([round(left), round(y), round(left + thick), round(y + height) - 1], fill=ink)
        elif letter in "─│╭╮╰╯├┤┬┴┼":
            middle, center, thick = x + width / 2, y + height / 2, max(1, round(self.scale))
            across, down = (round(center), round(center) + thick - 1), (round(middle), round(middle) + thick - 1)
            if letter in "╭╮╰╯":  # a quarter of a circle, and what is left of the lines up to the edges
                self._corner(draw, letter, ink, x, y, width, height, thick)
                return
            for sides, box in (
                ("─╮╯┤┬┴┼", (round(x), across[0], down[1], across[1])),
                ("─╭╰├┬┴┼", (down[0], across[0], round(x + width) - 1, across[1])),
                ("│╰╯├┤┴┼", (down[0], round(y), down[1], across[1])),
                ("│╭╮├┤┬┼", (down[0], across[0], down[1], round(y + height) - 1)),
            ):
                if letter in sides:
                    draw.rectangle(box, fill=ink)
        else:
            font = self.letters[bold]
            if bytes(font.getmask(letter)) == self.missing or letter in "★✘◆":
                font = self.symbols
            draw.text((x + width / 2, y + height * 0.5), letter, fill=ink, font=font, anchor="mm")

    def _corner(self, draw, letter, ink, x, y, width, height, thick):
        right, below = letter in "╭╰", letter in "╭╮"
        radius = width / 2
        middle, center = x + width / 2, y + height / 2
        around = middle + (radius if right else -radius), center + (radius if below else -radius)
        box = [around[0] - radius, around[1] - radius, around[0] + radius, around[1] + radius]
        start = {"╭": 180, "╮": 270, "╯": 0, "╰": 90}[letter]
        draw.arc(
            [round(box[0]), round(box[1]), round(box[2]) + thick - 1, round(box[3]) + thick - 1],
            start,
            start + 90,
            ink,
            thick,
        )
        line = (round(around[1]), round(y + height) - 1) if below else (round(y), round(around[1]))
        draw.rectangle([round(middle), line[0], round(middle) + thick - 1, line[1]], fill=ink)


class Recorder(Terminal):
    """A terminal that is played by a script and keeps every frame with its moment."""

    def __init__(self, script, columns, rows, folder):
        super().__init__()
        # The paths start with the folder of whoever makes the pictures. What takes their place is as long, so the
        # frames do not move; in a narrow terminal they are cut, and only the beginning is left.
        self.path = re.compile(re.escape(str(folder)) + r"([^\033 ]*)")
        self.path_end = re.compile(r"…[^\033…]*?([\\/]code[\\/][^\033 ]*)")
        self.cut_path = re.compile(re.escape(str(Path(folder).parents[-2])) + r"[^\033…]*…?")
        self.script, self.screen = list(script), Screen(columns, rows)
        self.frames, self.shots, self.keeping = [], {}, False
        self.next = 0.0

    def start(self):
        pass

    def stop(self):
        pass

    def size(self):
        return self.screen.columns, self.screen.rows

    def write(self, data):
        data = self.path.sub(lambda m: f"~{m[1]}".ljust(len(m[0])), data)
        data = self.path_end.sub(lambda m: f"…{m[1]}".ljust(len(m[0])), data)
        self.screen.feed(self.cut_path.sub(lambda m: r"~\code\solar-dashboard".ljust(len(m[0]))[: len(m[0])], data))

    def flush(self):
        if self.keeping:
            self.frames.append((time.monotonic(), self.screen.copy()))

    def read(self, timeout=None):
        """The next step when its moment comes. A step is a key, a pause in seconds, ("shot", name) or a text to
        wait for."""
        if timeout == 0:
            return None
        while time.monotonic() >= self.next:
            if not self.script:
                raise EOFError
            step = self.script.pop(0)
            if isinstance(step, (int, float)):
                self.next = time.monotonic() + step
            elif isinstance(step, str):
                if step not in self.text():
                    self.script.insert(0, step)
                    self.next = time.monotonic() + 0.05
            elif step[0] == "shot":
                self.shots[step[1]] = self.screen.copy()
            elif step[0] == "keep":
                self.keeping = step[1]
                self.flush() if step[1] else None
            else:
                return step
        time.sleep(min(0.02, timeout or 0.02))
        return None

    def text(self):
        cells = self.screen.cells
        return "\n".join(
            "".join(cells.get((r, c), " ")[0] for c in range(self.screen.columns)) for r in range(self.screen.rows)
        )


KEYS = {name.upper(): Key(name) for name in ("enter", "esc", "down", "tab", "right")} | {"CTRL+K": Key("k", ctrl=True)}


def steps(script, pace=0.09):
    """«2.5» waits, «ENTER» is a key, «[home]» a picture, «KEEP» and «STOP» an animation, «Run all» between angle
    quotes waits for that text, and anything else is typed."""
    found = []
    for word in re.findall(r"«[^»]+»|\S+", script):
        if word in KEYS:
            found.append(KEYS[word])
        elif word in ("KEEP", "STOP"):
            found.append(("keep", word == "KEEP"))
        elif word[0] == "«":
            found.append(word[1:-1])
        elif word[0] == "[":
            found.append(("shot", word[1:-1]))
        elif "." in word:
            found.append(float(word))
        else:
            found += [step for letter in word for step in (Key("char", letter), pace)]
    return found


def play(folder, script, language, size, theme="graphite", splash=False):
    from orbit import app
    from orbit.core import preferences

    os.environ.update(ORBIT_MENU_CONFIG=str(folder / "data" / "projects.json"), ORBIT_LANG=language)
    os.environ.pop("ORBIT_NO_SPLASH", None) if splash else os.environ.update(ORBIT_NO_SPLASH="1")
    preferences.load()
    preferences.set("theme", theme)
    recorder = Recorder(script, *size, folder)
    app.main(terminal_factory=lambda: recorder)
    return recorder


def paper_of(theme):
    from orbit.ui import style

    return style.read_theme(theme)["base"]["bg"]


def save_animation(recorder, pen, path, last=1.6):
    """The frames, each one for the time it was on screen (two that look the same are one)."""
    frames = [
        (moment, screen)
        for n, (moment, screen) in enumerate(recorder.frames)
        if n == 0 or screen.cells != recorder.frames[n - 1][1].cells or n == len(recorder.frames) - 1
    ]
    times = [round((b[0] - a[0]) * 1000) for a, b in zip(frames, frames[1:], strict=False)] + [round(last * 1000)]
    images = [pen.picture(screen, PAPER) for _, screen in frames]
    images[0].save(
        path,
        save_all=True,
        append_images=images[1:],
        duration=[max(20, t) for t in times],
        loop=0,
        lossless=True,
        quality=60,
        method=4,
    )
    print(path, images[0].size, len(images), "frames", sum(times) / 1000, "s", path.stat().st_size // 1024, "KB")


# The size of the terminal for each picture: (wide, phone)
SIZES = {"stills": ((100, 35), (52, 34)), "release": ((88, 26), (50, 28)), "tour": ((100, 35), (52, 34))}
SIZES |= {"tests": ((88, 22), (50, 22)), "home": ((108, 37), (52, 34))}


def pictures(folder, language, out, pen, phone):
    def record(script, name, **options):
        return play(folder, steps(script), language, SIZES[name][phone], **options)

    end = "-phone.webp" if phone else ".webp"
    # The list needs a moment to read every project.
    shots = record("2.5 [home]", "home").shots
    shots |= record(
        "2.5 solar ENTER 0.6 [project] 8 ENTER 0.3 [git] 2 ENTER 0.5 [changes] ESC 0.1 RIGHT 0.1 1 ENTER 0.6 DOWN 0.4 "
        "[history] ESC 0.1 ESC 0.1 ESC 0.1 9 ENTER 0.3 1 ENTER 0.4 chart 0.5 [files]",
        "stills",
    ).shots
    # The first project was left with changes; publishing asks for a clean one.
    shots |= record(
        "1.0 recipe ENTER 0.4 8 ENTER 0.3 RIGHT RIGHT RIGHT RIGHT 0.1 1 ENTER 0.4 ENTER 0.5 [release]", "release"
    ).shots
    for name, screen in shots.items():
        pen.picture(screen, PAPER).save(out / (name + end), lossless=True, quality=80, method=6)
    tour = record(
        "KEEP 4.4 ENTER 1.4 DOWN 0.4 DOWN 0.4 DOWN 0.7 solar 0.6 ENTER 2.4 8 0.3 ENTER 1.5 2 0.3 ENTER 1.6 DOWN 1.4 "
        "ESC ESC 0.7 RIGHT 0.9 1 0.3 ENTER 1.2 DOWN 0.5 DOWN 1.6 STOP",
        "tour",
        splash=True,
    )
    save_animation(tour, pen, out / ("tour" + end))
    tests = record("0.8 recipe ENTER 0.4 2 0.1 ENTER 0.2 KEEP 8.5 STOP", "tests")
    save_animation(tests, pen, out / ("tests" + end), last=2.5)


def themes(folder, out, pen):
    """The first screen in six themes, in one picture."""
    names = ("graphite", "night", "light", "ember", "forest", "sakura")
    tiles = []
    for name in names:
        screen = play(folder, steps("2.0 [p]"), "en", (98, 30), theme=name).shots["p"]
        tiles.append(pen.picture(screen, paper_of(name)))
    width, height, gap = *tiles[0].size, 24
    sheet = Image.new("RGBA", (3 * width + 2 * gap, 2 * height + gap), (0, 0, 0, 0))
    for n, tile in enumerate(tiles):
        sheet.paste(tile, ((n % 3) * (width + gap), (n // 3) * (height + gap)))
    sheet.save(out / "themes.webp", quality=86, method=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--font", required=True)
    parser.add_argument("--symbols", required=True)
    parts = [f"{language}{size}" for language in ("en", "es") for size in ("", "-phone")] + ["themes"]
    parser.add_argument("--only", choices=parts, help="one part; several can be made at the same time")
    options = parser.parse_args()
    images = ROOT / "docs" / "img"
    for part in [options.only] if options.only else parts:
        with tempfile.TemporaryDirectory(prefix="orbit ", ignore_cleanup_errors=True) as folder:
            folder, language = Path(folder), part[:2] if part != "themes" else "en"
            demo.build(folder, language)
            (images / language).mkdir(parents=True, exist_ok=True)
            if part == "themes":
                themes(folder, images, Pen(options.font, options.symbols, 1))
            else:
                pictures(folder, language, images / language, Pen(options.font, options.symbols, 2), "phone" in part)


if __name__ == "__main__":
    main()
