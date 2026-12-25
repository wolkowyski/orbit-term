"""A small color terminal emulator that turns what the menu draws into pictures (SVG with only Python;
PNG and GIF with Pillow, if it is installed). Used to make the README's screenshots."""
import html
import re

# Windows Terminal's «Campbell» colors: what the menu looks like on a usual Windows console.
ANSI = ["#0C0C0C", "#C50F1F", "#13A10E", "#C19C00", "#0037DA", "#881798", "#3A96DD", "#CCCCCC",
        "#767676", "#E74856", "#16C60C", "#F9F1A5", "#3B78FF", "#B4009E", "#61D6D6", "#F2F2F2"]
DEFAULT_FG, DEFAULT_BG = "#CCCCCC", "#0C0C0C"
_CSI = re.compile(r"\033\[([0-9;?]*)([A-Za-z])")


class Cell:
    __slots__ = ("char", "fg", "bg", "bold")

    def __init__(self, char=" ", fg=None, bg=None, bold=False):
        self.char, self.fg, self.bg, self.bold = char, fg, bg, bold


class ColorScreen:
    def __init__(self, columns, rows):
        self.columns, self.rows = columns, rows
        self.clear()
        self.row = self.col = 0
        self._reset_attrs()

    def clone(self):
        copy = ColorScreen.__new__(ColorScreen)
        copy.columns, copy.rows = self.columns, self.rows
        copy.grid = [[Cell(c.char, c.fg, c.bg, c.bold) for c in row] for row in self.grid]
        return copy

    def clear(self):
        self.grid = [[Cell() for _ in range(self.columns)] for _ in range(self.rows)]

    def _reset_attrs(self):
        self.fg = self.bg = None
        self.bold = self.inverse = False

    def feed(self, data):
        i = 0
        while i < len(data):
            char = data[i]
            if char == "\033":
                match = _CSI.match(data, i)
                if match:
                    self._csi(match.group(1), match.group(2))
                    i = match.end()
                else:
                    i += 2
                continue
            if char == "\r":
                self.col = 0
            elif char == "\n":
                self.row = min(self.rows - 1, self.row + 1)
            elif char >= " " and self.col < self.columns and self.row < self.rows:
                fg, bg = (self.bg, self.fg) if self.inverse else (self.fg, self.bg)
                if self.inverse:
                    fg, bg = fg or DEFAULT_BG, bg or DEFAULT_FG
                self.grid[self.row][self.col] = Cell(char, fg, bg, self.bold)
                self.col += 1
            i += 1

    def _csi(self, params, final):
        if params.startswith("?"):
            return
        numbers = [int(p) if p else 0 for p in params.split(";")] if params else []
        if final == "H":
            self.row = max(0, min((numbers[0] if numbers else 1), self.rows) - 1)
            self.col = max(0, min((numbers[1] if len(numbers) > 1 else 1), self.columns) - 1)
        elif final == "K":
            for c in range(self.col, self.columns):
                self.grid[self.row][c] = Cell(" ", None, self.bg)
        elif final == "J":
            self.clear()
        elif final == "m":
            self._sgr(numbers or [0])

    def _sgr(self, codes):
        i = 0
        while i < len(codes):
            c = codes[i]
            if c == 0:
                self._reset_attrs()
            elif c == 1:
                self.bold = True
            elif c == 22:
                self.bold = False
            elif c == 7:
                self.inverse = True
            elif c == 27:
                self.inverse = False
            elif 30 <= c <= 37:
                self.fg = ANSI[c - 30 + (8 if self.bold else 0)]
            elif 90 <= c <= 97:
                self.fg = ANSI[c - 90 + 8]
            elif 40 <= c <= 47:
                self.bg = ANSI[c - 40]
            elif 100 <= c <= 107:
                self.bg = ANSI[c - 100 + 8]
            elif c == 39:
                self.fg = None
            elif c == 49:
                self.bg = None
            elif c in (38, 48) and i + 4 < len(codes) + 0 and codes[i + 1] == 2:
                value = "#%02X%02X%02X" % tuple(codes[i + 2:i + 5])
                if c == 38:
                    self.fg = value
                else:
                    self.bg = value
                i += 4
            i += 1


import os

FONT_FILE = os.environ.get("ORBIT_CAPTURE_FONT", "DejaVuSansMono.ttf")
FONT = "Cascadia Mono, JetBrains Mono, Consolas, DejaVu Sans Mono, Menlo, monospace"


def to_svg(screen, title="", cell_w=9.6, cell_h=20, background=None, chrome=True):
    """The screen as an SVG picture, inside a window frame."""
    bg = background or DEFAULT_BG
    pad, bar = 18, (34 if chrome else 0)
    width = screen.columns * cell_w + 2 * pad
    height = screen.rows * cell_h + 2 * pad + bar
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
           f'width="{width:.0f}" height="{height:.0f}">',
           f'<rect width="100%" height="100%" rx="12" fill="{bg}"/>']
    if chrome:
        out.append(f'<rect width="100%" height="{bar}" rx="12" fill="#000" fill-opacity="0.25"/>')
        out.append(f'<rect y="{bar - 12}" width="100%" height="12" fill="{bg}"/>')
        for n, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            out.append(f'<circle cx="{20 + n * 20}" cy="{bar / 2:.0f}" r="6" fill="{color}"/>')
        if title:
            out.append(f'<text x="{width / 2:.0f}" y="{bar / 2 + 5:.0f}" text-anchor="middle" font-family="{FONT}" '
                       f'font-size="13" fill="#9A9A9A">{html.escape(title)}</text>')
    out.append(f'<g font-family="{FONT}" font-size="{cell_h * 0.8:.1f}" xml:space="preserve">')
    for y, row in enumerate(screen.grid):
        top = pad + bar + y * cell_h
        x = 0
        while x < len(row):  # backgrounds in runs
            cell = row[x]
            end = x
            while end < len(row) and row[end].bg == cell.bg:
                end += 1
            if cell.bg and cell.bg != bg:
                out.append(f'<rect x="{pad + x * cell_w:.1f}" y="{top}" width="{(end - x) * cell_w + 0.6:.1f}" '
                           f'height="{cell_h + 0.6}" fill="{cell.bg}"/>')
            x = end
        x = 0
        while x < len(row):  # letters in runs of the same color
            cell = row[x]
            end = x
            while end < len(row) and (row[end].fg, row[end].bold) == (cell.fg, cell.bold) and \
                    row[end].char not in "▀▄█" and row[end].char not in QUADRANTS:
                end += 1
            if cell.char in QUADRANTS:
                for n, on in enumerate(QUADRANTS[cell.char]):
                    if on:
                        out.append(f'<rect x="{pad + x * cell_w + (n % 2) * cell_w / 2:.1f}" '
                                   f'y="{top + (n // 2) * cell_h / 2:.1f}" width="{cell_w / 2 + 0.6:.1f}" '
                                   f'height="{cell_h / 2 + 0.6:.1f}" fill="{cell.fg or DEFAULT_FG}"/>')
                x += 1
                continue
            if cell.char in "▀▄█":
                h = cell_h if cell.char == "█" else cell_h / 2
                offset = cell_h / 2 if cell.char == "▄" else 0
                out.append(f'<rect x="{pad + x * cell_w:.1f}" y="{top + offset:.1f}" width="{cell_w + 0.6:.1f}" '
                           f'height="{h + 0.6:.1f}" fill="{cell.fg or DEFAULT_FG}"/>')
                x += 1
                continue
            text = "".join(c.char for c in row[x:end])
            if text.strip():
                weight = ' font-weight="bold"' if cell.bold else ""
                out.append(f'<text x="{pad + x * cell_w:.1f}" y="{top + cell_h * 0.78:.1f}" '
                           f'textLength="{len(text) * cell_w:.1f}" lengthAdjust="spacingAndGlyphs" '
                           f'fill="{cell.fg or DEFAULT_FG}"{weight}>{html.escape(text)}</text>')
            x = end
    out.append("</g></svg>")
    return "\n".join(out)


def to_image(screen, title="", scale=1, background=None, chrome=True):
    """The screen as a Pillow image (needs Pillow)."""
    from PIL import Image, ImageDraw, ImageFont
    cell_w, cell_h = 10 * scale, 21 * scale
    bg = background or DEFAULT_BG
    pad, bar = 18 * scale, (34 * scale if chrome else 0)
    width, height = screen.columns * cell_w + 2 * pad, screen.rows * cell_h + 2 * pad + bar
    image = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_FILE, int(16 * scale))
    bold = ImageFont.truetype(FONT_FILE, int(16 * scale))
    if chrome:
        draw.rectangle([0, 0, width, bar], fill=_mix(bg, "#000000", 0.25))
        for n, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            cx, cy, r = (20 + n * 20) * scale, bar // 2, 6 * scale
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
        if title:
            small = ImageFont.truetype("DejaVuSansMono.ttf", int(13 * scale))
            draw.text((width / 2, bar / 2), title, fill="#9A9A9A", font=small, anchor="mm")
    for y, row in enumerate(screen.grid):
        top = pad + bar + y * cell_h
        for x, cell in enumerate(row):
            left = pad + x * cell_w
            if cell.bg and cell.bg != bg:
                draw.rectangle([left, top, left + cell_w, top + cell_h], fill=cell.bg)
            fg = cell.fg or DEFAULT_FG
            if cell.char == "█":
                draw.rectangle([left, top, left + cell_w, top + cell_h], fill=fg)
            elif cell.char == "▀":
                draw.rectangle([left, top, left + cell_w, top + cell_h // 2], fill=fg)
            elif cell.char == "▄":
                draw.rectangle([left, top + cell_h // 2, left + cell_w, top + cell_h], fill=fg)
            elif cell.char in QUADRANTS:
                for n, on in enumerate(QUADRANTS[cell.char]):
                    if on:
                        qx, qy = left + (n % 2) * cell_w / 2, top + (n // 2) * cell_h / 2
                        draw.rectangle([qx, qy, qx + cell_w / 2, qy + cell_h / 2], fill=fg)
            elif cell.char in LINES:
                _line(draw, cell.char, left, top, cell_w, cell_h, fg, max(1, scale))
            elif cell.char != " ":
                draw.text((left, top + cell_h * 0.5), cell.char, fill=fg, font=bold if cell.bold else font, anchor="lm")
    return image


def _mix(a, b, amount):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * amount) for x, y in zip(pa, pb))


# Quadrant blocks: which quarters are filled (top left, top right, bottom left, bottom right).
QUADRANTS = {"▘": (1, 0, 0, 0), "▝": (0, 1, 0, 0), "▖": (0, 0, 1, 0), "▗": (0, 0, 0, 1), "▌": (1, 0, 1, 0),
             "▐": (0, 1, 0, 1), "▚": (1, 0, 0, 1), "▞": (0, 1, 1, 0), "▛": (1, 1, 1, 0), "▜": (1, 1, 0, 1),
             "▙": (1, 0, 1, 1), "▟": (0, 1, 1, 1)}

# Box-drawing characters drawn as real lines (fonts often leave gaps between rows).
LINES = {"─": "lr", "│": "ud", "┌": "rd", "┐": "ld", "└": "ru", "┘": "lu", "├": "udr", "┤": "udl",
         "┬": "lrd", "┴": "lru", "┼": "lrud", "╭": "rd", "╮": "ld", "╰": "ru", "╯": "lu"}


def _line(draw, char, left, top, w, h, color, thickness):
    cx, cy = left + w // 2, top + h // 2
    ends = {"l": (left, cy), "r": (left + w, cy), "u": (cx, top), "d": (cx, top + h)}
    for side in LINES[char]:
        draw.line([(cx, cy), ends[side]], fill=color, width=thickness)


def replace_text(screen, old, new):
    """Writes `new` where `old` is on screen (keeping colors), to show tidy example paths."""
    for row in screen.grid:
        text = "".join(c.char for c in row)
        start = text.find(old)
        while start >= 0:
            style_cell = row[start]
            tail = row[start + len(old):]
            made = [Cell(ch, style_cell.fg, style_cell.bg, style_cell.bold) for ch in new]
            row[start:] = (made + tail + [Cell() for _ in range(len(old))])[:len(row) - start]
            text = "".join(c.char for c in row)
            start = text.find(old, start + len(new))
