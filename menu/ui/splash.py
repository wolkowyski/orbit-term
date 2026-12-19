"""The short animation when the menu opens: the logo builds itself and the program's name appears. Any key
or click skips it. It is never shown without a full screen, and it can be switched off in the settings."""
import json
import random
from pathlib import Path

from menu.i18n import t
from menu.term.events import Key, Mouse
from menu.ui import style
from menu.ui.screen import Frame, Screen
from menu.ui.text import width

LOGO_FILE = Path(__file__).resolve().parent.parent / "assets" / "logo.json"
FRAME_SECONDS = 1 / 30
STYLES = ("armado", "decodificar", "arranque")
NOISE = "░▒▓█▀▄▌▐"


def read_logo(path=None):
    with open(path or LOGO_FILE, encoding="utf-8") as file:
        data = json.load(file)
    pixels = data["pixels"]
    if len(pixels) % 2:
        pixels = pixels + ["." * len(pixels[0])]
    return pixels, data["colors"]


def _role_code(role):
    if role == "text":
        return style.text_code()
    return style.PALETTE[role][0] if role in style.PALETTE else "39"


def logo_cells(pixels, roles, visible=lambda x, y: True):
    """The logo as rows of (character, code): two pixel rows make one text row, drawn with half blocks."""
    rows = []
    for y in range(0, len(pixels), 2):
        row = []
        for x in range(len(pixels[y])):
            top = pixels[y][x] if visible(x, y) else "."
            bottom = pixels[y + 1][x] if visible(x, y + 1) else "."
            if top == "." and bottom == ".":
                row.append((" ", ""))
            elif top != "." and bottom != "." and top != bottom:
                row.append(("▀", f"{_role_code(roles[top])};{style.as_background(_role_code(roles[bottom]))}"))
            elif top != ".":
                row.append(("█" if bottom == top else "▀", _role_code(roles[top])))
            else:
                row.append(("▄", _role_code(roles[bottom])))
        rows.append(row)
    return rows


def paint(cells):
    out = []
    for char, code in cells:
        out.append(f"\033[{code}m{char}{style.RESET}" if code and style.enabled() else char)
    return "".join(out)


class Splash(Screen):
    """Finishes by itself after `duration` seconds, or at the first key or click."""

    def __init__(self, kind="armado", duration=1.6, seed=7, logo=None):
        super().__init__()
        self.kind = kind if kind in STYLES else STYLES[0]
        self.duration = duration
        self.pixels, self.roles = read_logo(logo)
        self.started = None
        self.rest = 0.6
        self._next_frame = 0.0
        self.random = random.Random(seed)
        self.order = self._reveal_order()

    def _reveal_order(self):
        """For «decodificar»: the moment (0 to 1) each pixel settles."""
        return {(x, y): self.random.random() * 0.8 for y in range(len(self.pixels))
                for x in range(len(self.pixels[0]))}

    def progress(self):
        if self.started is None:
            self.started = self.now()
        return min(1.0, (self.now() - self.started) / self.duration)

    def on_key(self, key):
        super().on_key(key)
        self.finish(True)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "press":
            self.finish(True)

    def tick(self, now):
        """One new frame every FRAME_SECONDS; a short rest on the finished logo, then it closes by itself."""
        if self.started is not None and now - self.started >= self.duration + self.rest:
            self.finish(True)
            return True, None
        if now >= self._next_frame:
            self._next_frame = now + FRAME_SECONDS
            return True, self._next_frame
        return False, self._next_frame

    def _logo_rows(self, p):
        columns = len(self.pixels[0])
        if self.kind == "armado":
            edge = p / 0.7 * (columns + 4)
            cells = logo_cells(self.pixels, self.roles, lambda x, y: x < edge)
            return [paint(row) for row in cells]
        if self.kind == "decodificar":
            rows = []
            for y, row in enumerate(logo_cells(self.pixels, self.roles)):
                drawn = []
                for x, (char, code) in enumerate(row):
                    settle = max(self.order[(x, 2 * y)], self.order.get((x, 2 * y + 1), 0))
                    if char != " " and p < settle:
                        noise = NOISE[self.random.randrange(len(NOISE))]
                        drawn.append((noise, style.PALETTE["gray"][0]))
                    else:
                        drawn.append((char, code))
                rows.append(paint(drawn))
            return rows
        # «arranque»: a few check lines first, then the logo appears row by row
        cells = logo_cells(self.pixels, self.roles)
        shown = int(max(0.0, (p - 0.45) / 0.35) * len(cells) + 0.999) if p > 0.45 else 0
        return [paint(row) if i < shown else "" for i, row in enumerate(cells)]

    def _boot_lines(self, p):
        lines = []
        steps = [t("splash.boot_projects"), t("splash.boot_git"), t("splash.boot_theme")]
        for i, label in enumerate(steps):
            moment = 0.1 + i * 0.12
            if p >= moment:
                done = p >= moment + 0.1
                mark = style.green(t("splash.boot_ok")) if done else style.gray("...")
                lines.append(f"{style.gray('›')} {label} {mark}")
        return lines

    def render(self, columns, rows):
        p = self.progress()
        logo = self._logo_rows(p)
        tagline = t("splash.tagline")
        typed = int(max(0.0, (p - 0.65) / 0.3) * len(tagline))
        cursor = "▌" if p < 1 or int(self.now() * 2) % 2 == 0 else " "
        under = [style.gray(tagline[:typed]) + (style.cyan(cursor) if p > 0.6 else "")]
        hint = [style.gray(t("splash.skip"))]
        body = logo + [""] + under
        if self.kind == "arranque":
            body = self._boot_lines(p) + [""] + body
        logo_width = max(width(line) for line in logo + [tagline])
        left = max(0, (columns - 1 - logo_width) // 2)
        lines = [" " * left + line for line in body]
        top = max(0, (rows - len(lines) - 2) // 2)
        lines = [""] * top + lines
        lines += [""] * max(0, rows - len(lines) - 1)
        lines.append(" " * max(0, (columns - 1 - width(hint[0])) // 2) + hint[0])
        return Frame(lines)
