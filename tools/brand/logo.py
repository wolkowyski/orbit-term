"""Orbit's logo, drawn once as a list of shapes: it becomes the README's SVG pictures and the version in
terminal blocks that the opening animation shows (orbit/assets/logo.json). Needs Pillow. From the menu's folder:

    python tools/brand/logo.py        writes docs/img/logo-*.svg and orbit/assets/logo.json

A letter after it picks another drawing: a (thick ring) or b (orbit with a gap and >_); c, the ring in motion, is the one in use."""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROLES_HEX = {"a": "#7DCFFF", "b": "#E0AF68", "t": "#E6E9F2", "d": "#3D6E8C"}
LIGHT_HEX = {"a": "#1F6FEB", "b": "#C98410", "t": "#1F2430", "d": "#7FA7D9"}
ROLE_NAMES = {"a": "cyan", "b": "yellow", "t": "text", "d": "gray"}
BG = "#0F1117"
W = 10  # stroke width

def wordmark(x):
    t = "t"
    return [
        ("line", [(x, 22), (x, 78)], W, t),
        ("path", [("M", x, 22), ("L", x + 18, 22), ("A", x + 18, 36, 14, -90, 90), ("L", x, 50)], W, t),
        ("line", [(x + 12, 50), (x + 33, 78)], W, t),
        ("line", [(x + 50, 22), (x + 50, 78)], W, t),
        ("path", [("M", x + 50, 22), ("L", x + 66, 22), ("A", x + 66, 35, 13, -90, 90), ("L", x + 50, 48)], W, t),
        ("path", [("M", x + 50, 48), ("L", x + 68, 48), ("A", x + 68, 63, 15, -90, 90), ("L", x + 50, 78)], W, t),
        ("line", [(x + 104, 22), (x + 104, 78)], W, t),
        ("line", [(x + 122, 22), (x + 162, 22)], W, t),
        ("line", [(x + 142, 22), (x + 142, 78)], W, t),
    ]

def mark_a():  # thick ring, centered chevron, satellite breaking the ring
    a = math.radians(-45); sx, sy = 50 + 40 * math.cos(a), 50 + 40 * math.sin(a)
    return [("ring", 50, 50, 40, 11, "a"), ("disc", sx, sy, 14, "bg"), ("disc", sx, sy, 9, "b"),
            ("line", [(40, 32), (60, 50), (40, 68)], 11, "t")]

def mark_b():  # thinner orbit with a gap, prompt ">_" centered
    return [("arc", 50, 50, 40, 5, 265, 7, "a"), ("disc", 50 + 40 * math.cos(math.radians(-45)), 50 + 40 * math.sin(math.radians(-45)), 8, "b"),
            ("line", [(34, 34), (50, 48), (34, 62)], 9, "t"), ("line", [(54, 64), (68, 64)], 9, "b")]

def mark_c():  # two-tone ring as if it were turning, satellite with a short trail
    out = [("arc", 50, 50, 40, 135, 315, 11, "a"), ("arc", 50, 50, 40, -45, 135, 11, "d")]
    a = math.radians(-45)
    out += [("disc", 50 + 40 * math.cos(a), 50 + 40 * math.sin(a), 14, "bg"), ("disc", 50 + 40 * math.cos(a), 50 + 40 * math.sin(a), 9, "b")]
    for i, r in enumerate((4.5, 3.2)):
        ang = a - math.radians(24 + i * 16)
        out.append(("disc", 50 + 40 * math.cos(ang), 50 + 40 * math.sin(ang), r, "b"))
    out.append(("line", [(40, 32), (60, 50), (40, 68)], 11, "t"))
    return out

VARIANTS = {"a": ("Anillo grueso", mark_a), "b": ("Órbita con hueco y prompt >_", mark_b), "c": ("Anillo en movimiento", mark_c)}

def shapes(key):
    return VARIANTS[key][1]() + wordmark(114)

BOX = (0, 0, 290, 100)

# ---- SVG ----
def svg(key, colors, bg=None, pad=14):
    x0, y0, x1, y1 = BOX
    Wd, Ht = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - pad} {y0 - pad} {Wd} {Ht}" width="{Wd * 2}" height="{Ht * 2}" role="img" aria-label="Orbit">']
    if bg: o.append(f'<rect x="{x0 - pad}" y="{y0 - pad}" width="{Wd}" height="{Ht}" rx="14" fill="{bg}"/>')
    for s in shapes(key):
        kind = s[0]
        col = lambda k: (bg or "none") if k == "bg" else colors[k]
        if kind == "ring":
            _, cx, cy, r, w, k = s
            o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{col(k)}" stroke-width="{w}"/>')
        elif kind == "disc":
            _, cx, cy, r, k = s
            if k == "bg" and not bg:
                o.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r}" fill="#000" class="cut"/>')
            else:
                o.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r}" fill="{col(k)}"/>')
        elif kind == "line":
            _, pts, w, k = s
            d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
            o.append(f'<path d="{d}" fill="none" stroke="{col(k)}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')
        elif kind == "arc":
            _, cx, cy, r, a0, a1, w, k = s
            p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
            p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
            large = 1 if (a1 - a0) % 360 > 180 else 0
            o.append(f'<path d="M{p0[0]:.2f},{p0[1]:.2f} A{r},{r} 0 {large} 1 {p1[0]:.2f},{p1[1]:.2f}" fill="none" stroke="{col(k)}" stroke-width="{w}" stroke-linecap="round"/>')
        elif kind == "path":
            _, cmds, w, k = s
            d = ""
            for c in cmds:
                if c[0] in "ML": d += f"{c[0]}{c[1]},{c[2]} "
                else:
                    _, cx, cy, r, a0, a1 = c
                    p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
                    d += f"A{r},{r} 0 0 1 {p1[0]:.2f},{p1[1]:.2f} "
            o.append(f'<path d="{d.strip()}" fill="none" stroke="{col(k)}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')
    o.append("</svg>")
    out = "\n".join(o)
    if not bg:  # transparent: the gap around the satellite is a mask
        cuts = [l for l in o if 'class="cut"' in l]
        body = [l for l in o[1:-1] if 'class="cut"' not in l]
        mask = '<defs><mask id="m" maskUnits="userSpaceOnUse" x="-50" y="-50" width="400" height="200"><rect x="-50" y="-50" width="400" height="200" fill="#fff"/>' + "".join(c.replace('fill="#000" class="cut"', 'fill="#000"') for c in cuts) + '</mask></defs>'
        ring = [l for l in body if "<circle" in l and 'fill="none"' in l or ("<path" in l and "A" in l and l.count("A") == 1 and "L" not in l)]
        rest = [l for l in body if l not in ring]
        out = "\n".join([o[0], mask, '<g mask="url(#m)">', *ring, "</g>", *rest, "</svg>"])
    return out

# ---- raster ----
def raster(key, scale, colors):
    x0, y0, x1, y1 = BOX
    im = Image.new("RGBA", (int((x1 - x0) * scale), int((y1 - y0) * scale)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    def c(k): return (0, 0, 0, 0) if k == "bg" else colors[k]
    def P(x, y): return ((x - x0) * scale, (y - y0) * scale)
    def stroke_line(pts, w, k):
        pts = [P(*p) for p in pts]
        d.line(pts, fill=c(k), width=max(1, int(w * scale)), joint="curve")
        for p in pts:
            r = w * scale / 2
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=c(k))
    def arc(cx, cy, r, a0, a1, w, k, caps=True):
        R = (r + w / 2) * scale; X, Y = P(cx, cy)
        d.arc([X - R, Y - R, X + R, Y + R], a0, a1, fill=c(k), width=max(1, int(w * scale)))
        if caps:
            for a in (a0, a1):
                p = (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                rr = w * scale / 2; q = P(*p)
                d.ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=c(k))
    for s in shapes(key):
        kind = s[0]
        if kind == "ring": _, cx, cy, r, w, k = s; arc(cx, cy, r, 0, 360, w, k, caps=False)
        elif kind == "disc":
            _, cx, cy, r, k = s; X, Y = P(cx, cy); R = r * scale
            if k == "bg":
                hole = Image.new("L", im.size, 255)
                ImageDraw.Draw(hole).ellipse([X - R, Y - R, X + R, Y + R], fill=0)
                im.putalpha(ImageChops.darker(im.getchannel("A"), hole))
            else: d.ellipse([X - R, Y - R, X + R, Y + R], fill=c(k))
        elif kind == "line": _, pts, w, k = s; stroke_line(pts, w, k)
        elif kind == "arc": _, cx, cy, r, a0, a1, w, k = s; arc(cx, cy, r, a0, a1, w, k)
        elif kind == "path":
            _, cmds, w, k = s; cur = None
            for cm in cmds:
                if cm[0] == "M": cur = (cm[1], cm[2])
                elif cm[0] == "L": stroke_line([cur, (cm[1], cm[2])], w, k); cur = (cm[1], cm[2])
                else:
                    _, cx, cy, r, a0, a1 = cm; arc(cx, cy, r, a0, a1, w, k)
                    cur = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
    return im

QUAD = {(0,0,0,0): " ", (1,0,0,0): "▘", (0,1,0,0): "▝", (0,0,1,0): "▖", (0,0,0,1): "▗", (1,1,0,0): "▀", (0,0,1,1): "▄",
        (1,0,1,0): "▌", (0,1,0,1): "▐", (1,0,0,1): "▚", (0,1,1,0): "▞", (1,1,1,0): "▛", (1,1,0,1): "▜", (1,0,1,1): "▙",
        (0,1,1,1): "▟", (1,1,1,1): "█"}

def terminal_art(key, rows):
    """Quadrant blocks: each cell is 2x2 subpixels; one color per cell (the one covering most of it)."""
    x0, y0, x1, y1 = BOX
    cols = round((x1 - x0) / (y1 - y0) * rows * 2)       # a cell is twice as tall as it is wide
    sub_w, sub_h = 8, 16                                    # pixels per subpixel when sampling
    colors = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) + (255,) for k, v in ROLES_HEX.items()}
    big = raster(key, rows * 2 * sub_h / (y1 - y0), colors).resize((cols * 2 * sub_w, rows * 2 * sub_h), Image.NEAREST)
    px = big.load()
    cells = []
    for r in range(rows):
        row = []
        for cidx in range(cols):
            bits, votes = [], {}
            for sy in range(2):
                for sx in range(2):
                    cover = 0; tally = {}
                    for yy in range((r * 2 + sy) * sub_h, (r * 2 + sy + 1) * sub_h, 2):
                        for xx in range((cidx * 2 + sx) * sub_w, (cidx * 2 + sx + 1) * sub_w, 2):
                            p = px[xx, yy]
                            if p[3] > 128:
                                cover += 1
                                best = min(colors, key=lambda k: sum((p[i] - colors[k][i]) ** 2 for i in range(3)))
                                tally[best] = tally.get(best, 0) + 1
                    total = (sub_h // 2) * (sub_w // 2)
                    on = cover / total > 0.42
                    bits.append(1 if on else 0)
                    for k, n in tally.items(): votes[k] = votes.get(k, 0) + n
            char = QUAD[(bits[0], bits[1], bits[2], bits[3])]
            role = max(votes, key=votes.get) if votes and char != " " else ""
            row.append([char, role])
        cells.append(row)
    return cells

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    key = sys.argv[1] if len(sys.argv) > 1 else "c"
    (root / "docs" / "img" / "logo-oscuro.svg").write_text(svg(key, ROLES_HEX), encoding="utf-8")
    (root / "docs" / "img" / "logo-claro.svg").write_text(svg(key, LIGHT_HEX), encoding="utf-8")
    cells = terminal_art(key, 8)
    used = sorted({role for row in cells for _, role in row if role})
    data = {"cells": cells, "colors": {k: ROLE_NAMES[k] for k in used}}
    (root / "menu" / "assets" / "logo.json").write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n".join("".join(ch for ch, _ in row).rstrip() for row in cells))
