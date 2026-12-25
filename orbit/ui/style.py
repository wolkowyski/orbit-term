"""Colors. Every color comes from the active theme (orbit/themes/<name>.json), for what the menu draws and for
what Git paints by itself. A theme gives each color as a terminal code ("92") or as #rrggbb; one with a
"base" also paints the background of the whole screen."""

import json
import os
import re
from pathlib import Path

from orbit.constants import APP_NAME
from orbit.ui.text import cut, width

THEMES_DIR = Path(__file__).resolve().parent.parent / "themes"
DEFAULT_THEME = "clasico"
INVERSE = "\033[7m"
RESET = "\033[0m"

# The classic terminal colors and the names Git knows them by.
_GIT_NAMES = {
    "30": "black",
    "31": "red",
    "32": "green",
    "33": "yellow",
    "34": "blue",
    "35": "magenta",
    "36": "cyan",
    "37": "white",
    "90": "brightblack",
    "91": "brightred",
    "92": "brightgreen",
    "93": "brightyellow",
    "94": "brightblue",
    "95": "brightmagenta",
    "96": "brightcyan",
    "97": "brightwhite",
}
COLOR_NAMES = ("green", "yellow", "red", "cyan", "gray")
BARS = ("highlight", "box", "selection", "field", "field_idle", "field_placeholder", "field_placeholder_idle")

_enabled = True
_theme_name = None
PALETTE = {}  # name: (terminal code, Git color)
BASE = ""  # the screen's own letters and background, or "" to keep the terminal's
HIGHLIGHT = BOX = SELECTION = FIELD = FIELD_IDLE = FIELD_PLACEHOLDER = FIELD_PLACEHOLDER_IDLE = ""


def color_code(spec, background=False):
    """'92' stays as it is; '#rrggbb' becomes a 24-bit color for the letters or the background."""
    if isinstance(spec, str) and spec.startswith("#") and len(spec) == 7:
        red, green, blue = (int(spec[i : i + 2], 16) for i in (1, 3, 5))
        return f"{48 if background else 38};2;{red};{green};{blue}"
    return str(spec)


def _shades(data):
    """Four shades of the theme's green for the activity map, from dim to full. With the terminal's own colors
    there is nothing to mix: the first ones are the same green, dimmed."""
    green, back = str(data["colors"]["green"]), (data.get("base") or {}).get("bg", "")
    if not (green.startswith("#") and back.startswith("#")):
        return [f"2;{green}", f"2;{green}", green, f"1;{green}"]
    pairs = [(int(back[i : i + 2], 16), int(green[i : i + 2], 16)) for i in (1, 3, 5)]
    return ["38;2;" + ";".join(str(round(b + (g - b) * part)) for b, g in pairs) for part in (0.35, 0.55, 0.78, 1)]


def _git_color(spec):
    if spec.startswith("#"):
        return spec
    parts = spec.split(";")
    bold = "bold " if "1" in parts[:-1] else ""
    return bold + _GIT_NAMES.get(parts[-1], "normal")


def _bar(spec):
    codes = []
    if "fg" in spec:
        codes.append(color_code(spec["fg"]))
    if "bg" in spec:
        codes.append(color_code(spec["bg"], background=True))
    return f"\033[{';'.join(codes)}m" if codes else ""


def available_themes():
    return sorted(p.stem for p in THEMES_DIR.glob("*.json"))


def read_theme(name):
    with open(THEMES_DIR / f"{name}.json", encoding="utf-8") as file:
        return json.load(file)


def first_theme():
    """Before the user chooses one: Orbit's own, if the terminal has enough colors for it."""
    enough = os.name == "nt" or os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")
    return "nocturno" if enough else DEFAULT_THEME


def use_theme(name=None):
    """Activates a theme (an unknown or broken one falls back to the classic one). Returns its name."""
    global _theme_name, PALETTE, BASE
    name = name or DEFAULT_THEME
    try:
        data = read_theme(name)
        colors = {key: str(data["colors"][key]) for key in COLOR_NAMES}
    except (OSError, ValueError, KeyError, TypeError):
        if name == DEFAULT_THEME:
            raise
        return use_theme(DEFAULT_THEME)
    PALETTE = {key: (color_code(value), _git_color(value)) for key, value in colors.items()}
    PALETTE.update((f"level{n}", (code, "")) for n, code in enumerate(_shades(data), 1))
    BASE = _bar(data["base"]) if data.get("base") else ""
    bars = data.get("bars", {})
    for bar in BARS:
        globals()[bar.upper()] = _bar(bars.get(bar, {}))
    _theme_name = name
    return name


def theme():
    return _theme_name


def set_enabled(value):
    global _enabled
    _enabled = bool(value)


def enabled():
    return _enabled


def base():
    """What every row of a full screen starts with (and returns to after each color), or ""."""
    return BASE if _enabled else ""


def color(name, text):
    if _enabled and name in PALETTE:
        return f"\033[{PALETTE[name][0]}m{text}{RESET}"
    return text


def green(text):
    return color("green", text)


def yellow(text):
    return color("yellow", text)


def red(text):
    return color("red", text)


def cyan(text):
    return color("cyan", text)


def gray(text):
    return color("gray", text)


# Named styles used by screens that receive (text, style) pairs.
_STYLES = {"title": cyan, "gray": gray, "warning": red, "ok": green, "yellow": yellow}


def styled(style, text):
    return _STYLES[style](text) if style in _STYLES else text


MARK = "◍"  # Orbit's sign: the planet of its logo


def title(text):
    return bold(cyan(text))


def bold(text):
    return f"\033[1m{text}" if _enabled else text


def rule(columns):
    return gray("─" * columns)


def section(text, columns=0):
    """The title of a group: small, gray, with a line that goes to the edge."""
    return gray(f"{text} " + "─" * max(0, columns - width(text) - 1)) if columns else gray(text)


def head(*crumbs, right=""):
    """The top of a screen: where you are, something to know about it on the right, and a line. It is a function of
    the width, which only the screen knows."""

    def lines(columns):
        if _enabled:
            left = (
                f"{cyan(MARK)} " + gray(" › ").join([gray(APP_NAME), *map(gray, crumbs[:-1]), title(crumbs[-1])])
                if crumbs
                else f"{cyan(MARK)} {title(APP_NAME)}"
            )
        else:
            left = " > ".join([APP_NAME, *crumbs])
        side = cut(right, max(0, columns // 2))
        left = cut(left, max(8, columns - width(side) - 2))
        return [left + " " * max(1, columns - width(left) - width(side)) + side, rule(columns), ""]

    return lines


def keys(text):
    """The help at the bottom: «[Esc] volver» with the key standing out."""
    return (
        re.sub(r"\[([^]]+)\]", lambda m: cyan(m.group(1)), text) if _enabled else text.replace("[", "").replace("]", "")
    )


def box(label, active):
    """A button: highlighted or not (with brackets when there are no colors)."""
    if _enabled:
        return f"{HIGHLIGHT if active else BOX}  {label}  {RESET}"
    return f"[ {label} ]" if active else f"  {label}  "


def git_color_args():
    """Makes status, log, diff and branch use the same colors as the rest of the menu."""
    g = {name: git_name for name, (_, git_name) in PALETTE.items()}
    settings = {
        "status.added": g["green"],
        "status.updated": g["green"],
        "status.changed": g["red"],
        "status.untracked": g["red"],
        "diff.new": g["green"],
        "diff.old": g["red"],
        "diff.frag": g["cyan"],
        "diff.commit": g["yellow"],
        "decorate.HEAD": g["cyan"],
        "decorate.branch": g["green"],
        "decorate.tag": g["yellow"],
        "decorate.remoteBranch": g["red"],
        "branch.current": g["green"],
        "branch.remote": g["red"],
    }
    args = ["-c", "color.ui=always"]
    for key, value in settings.items():
        args += ["-c", f"color.{key}={value}"]
    return args


use_theme()


def text_code():
    """The theme's own letter color (its base), or the terminal's."""
    data = read_theme(_theme_name)
    base_fg = (data.get("base") or {}).get("fg")
    return color_code(base_fg) if base_fg else "39"
