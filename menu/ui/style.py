"""Colors. Every color comes from the active theme (menu/themes/<name>.json), for what the menu draws and for
what Git paints by itself. A theme gives each color as a terminal code ("92") or as #rrggbb; one with a
"base" also paints the background of the whole screen."""
import json
from pathlib import Path

THEMES_DIR = Path(__file__).resolve().parent.parent / "themes"
DEFAULT_THEME = "clasico"
INVERSE = "\033[7m"
INVERSE_OFF = "\033[27m"
RESET = "\033[0m"

# The classic terminal colors and the names Git knows them by.
_GIT_NAMES = {"30": "black", "31": "red", "32": "green", "33": "yellow", "34": "blue", "35": "magenta",
              "36": "cyan", "37": "white", "90": "brightblack", "91": "brightred", "92": "brightgreen",
              "93": "brightyellow", "94": "brightblue", "95": "brightmagenta", "96": "brightcyan",
              "97": "brightwhite"}
COLOR_NAMES = ("green", "yellow", "red", "cyan", "gray")
BARS = ("highlight", "box", "selection", "field", "field_idle", "field_placeholder", "field_placeholder_idle")

_enabled = True
_theme_name = None
PALETTE = {}       # name: (terminal code, Git color)
BASE = ""          # the screen's own letters and background, or "" to keep the terminal's
HIGHLIGHT = BOX = SELECTION = FIELD = FIELD_IDLE = FIELD_PLACEHOLDER = FIELD_PLACEHOLDER_IDLE = ""


def _code(spec, background=False):
    """'92' stays as it is; '#rrggbb' becomes a 24-bit color for the letters or the background."""
    if isinstance(spec, str) and spec.startswith("#") and len(spec) == 7:
        red, green, blue = (int(spec[i:i + 2], 16) for i in (1, 3, 5))
        return f"{48 if background else 38};2;{red};{green};{blue}"
    return str(spec)


def _git_color(spec):
    if spec.startswith("#"):
        return spec
    parts = spec.split(";")
    bold = "bold " if "1" in parts[:-1] else ""
    return bold + _GIT_NAMES.get(parts[-1], "normal")


def _bar(spec):
    codes = []
    if "fg" in spec:
        codes.append(_code(spec["fg"]))
    if "bg" in spec:
        codes.append(_code(spec["bg"], background=True))
    return f"\033[{';'.join(codes)}m" if codes else ""


def available_themes():
    return sorted(p.stem for p in THEMES_DIR.glob("*.json"))


def read_theme(name):
    with open(THEMES_DIR / f"{name}.json", encoding="utf-8") as file:
        return json.load(file)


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
    PALETTE = {key: (_code(value), _git_color(value)) for key, value in colors.items()}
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


def green(text): return color("green", text)
def yellow(text): return color("yellow", text)
def red(text): return color("red", text)
def cyan(text): return color("cyan", text)
def gray(text): return color("gray", text)


# Named styles used by screens that receive (text, style) pairs.
_STYLES = {"title": cyan, "gray": gray, "warning": red, "ok": green, "yellow": yellow}


def styled(style, text):
    return _STYLES[style](text) if style in _STYLES else text


def title(text):
    return cyan(f"=== {text} ===")


def section(text):
    return cyan(f"-- {text} --")


def box(label, active):
    """A button drawn as a box: highlighted or not (with brackets when there are no colors)."""
    if _enabled:
        return f"{HIGHLIGHT if active else BOX}  {label}  {RESET}"
    return f"[ {label} ]" if active else f"  {label}  "


def git_color_args():
    """Makes status, log, diff and branch use the same colors as the rest of the menu."""
    g = {name: value[1] for name, value in PALETTE.items()}
    settings = {
        "status.added": g["green"], "status.updated": g["green"],
        "status.changed": g["red"], "status.untracked": g["red"],
        "diff.new": g["green"], "diff.old": g["red"],
        "diff.frag": g["cyan"], "diff.commit": g["yellow"],
        "decorate.HEAD": g["cyan"], "decorate.branch": g["green"],
        "decorate.tag": g["yellow"], "decorate.remoteBranch": g["red"],
        "branch.current": g["green"], "branch.remote": g["red"],
    }
    args = ["-c", "color.ui=always"]
    for key, value in settings.items():
        args += ["-c", f"color.{key}={value}"]
    return args


use_theme()


def as_background(code):
    """The same color for the background: 92 -> 102, 38;2;r;g;b -> 48;2;r;g;b (a bold mark is dropped)."""
    parts = code.split(";")
    if parts[0] == "1" and len(parts) > 1:
        parts = parts[1:]
    if parts and parts[0] == "38":
        return ";".join(["48", *parts[1:]])
    if parts and parts[-1].isdigit() and (30 <= int(parts[-1]) <= 37 or 90 <= int(parts[-1]) <= 97):
        return str(int(parts[-1]) + 10)
    return "49"


def text_code():
    """The theme's own letter color (its base), or the terminal's."""
    data = read_theme(_theme_name)
    base_fg = (data.get("base") or {}).get("fg")
    return _code(base_fg) if base_fg else "39"
