"""Colors. Every color comes from the active theme (orbit/themes/<name>.json), for what the menu draws and for
what Git paints by itself. A theme gives each color as a terminal code ("92") or as #rrggbb; one with a
"base" also paints the background of the whole screen.

A theme looks the same in every terminal, whatever its owner did to its colors: it paints letters and background with
colors of its own. Two things are left to who prefers the terminal's: the «terminal» theme, that takes its colors, and a
setting to keep its background with the colors of any theme. For both, the terminal is asked which colors it has
(`learn`), and the ones that would not be read are corrected."""

import json
import os
import re
from functools import lru_cache
from pathlib import Path

from orbit.constants import APP_NAME
from orbit.i18n import t
from orbit.ui import colors
from orbit.ui.text import cut, pad, strip_ansi, width, window

THEMES_DIR = Path(__file__).resolve().parent.parent / "themes"
TERMINAL_THEME = "terminal"  # the one with the colors of the terminal itself
DEFAULT_THEME = "graphite"
INVERSE = "\033[7m"
BOLD = "\033[1m"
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
BARS = ("highlight", "mark", "box", "selection", "field", "field_idle", "field_placeholder", "field_placeholder_idle")
TINTS = (0.3, 0.26, 0.22, 0.18, 0.14)  # how much color the marked row has over the background, the most first

_enabled = True
_theme_name = None
_depth = 24  # bits of color of the terminal: 24, 8 (256 colors) or 4 (only its own 16)
_terminal = None  # its real colors, if it said them: (letters, background, {number: color})
_own_background = True  # the theme paints its background; if not, the one of the terminal is seen
PALETTE = {}  # name: (terminal code, Git color)
_tones = {}  # name: the color as the theme gives it, «#RRGGBB» or a code of the terminal
BASE = ""  # the screen's own letters and background, or "" to keep the terminal's
HIGHLIGHT = MARK = SOFT = BOX = SELECTION = FIELD = FIELD_IDLE = FIELD_PLACEHOLDER = FIELD_PLACEHOLDER_IDLE = ""
_mark_is_solid = False  # the marked row has one color for all its letters, so their own ones are left out


def color_depth(variables=None):
    """How many colors the terminal gets: 24, 8 or 4 bits. Almost every one has the 16 million, also many that only say
    256, so those are what it gets unless it is known not to have them (ORBIT_COLORS says another thing: 256 or 16)."""
    variables = os.environ if variables is None else variables
    said = {"256": 8, "16": 4}.get(variables.get("ORBIT_COLORS", ""))
    if said or (os.name == "nt" and variables is os.environ):
        return said or 24  # every console of Windows 10 and 11
    term, program = variables.get("TERM", "").lower(), variables.get("TERM_PROGRAM", "").lower()
    if variables.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return 24
    if program == "apple_terminal" or term.startswith("screen"):
        return 8
    return 4 if term in ("", "linux", "dumb", "xterm-16color", "vt100", "vt220", "ansi", "cons25") else 24


def set_depth(bits):
    global _depth
    _depth = bits
    if _theme_name:
        use_theme(_theme_name)


def set_own_background(value):
    global _own_background
    _own_background = bool(value)
    if _theme_name:
        use_theme(_theme_name)


def learn(letters, back, palette):
    """What the terminal answered: its colors as they really are."""
    global _terminal
    _terminal = (letters, back, palette)
    if _theme_name:
        use_theme(_theme_name)


def forget():
    global _terminal
    _terminal = None


def color_code(spec, background=False):
    """'92' stays as it is; '#rrggbb' becomes a color for the letters or the background, as fine as the terminal
    can show it."""
    if isinstance(spec, str) and spec.startswith("#") and len(spec) == 7:
        kind = 48 if background else 38
        if _depth < 24:
            return f"{kind};5;{colors.nearest(spec)}"
        return f"{kind};2;" + ";".join(map(str, colors.parts(spec)))
    return str(spec)


def _shades(data):
    """Four shades of the theme's green for the activity map, from dim to full. With the terminal's own colors
    there is nothing to mix: the first ones are the same green, dimmed."""
    green, back = data["colors"]["green"], data.get("over")
    if not back:
        return [f"2;{green}", f"2;{green}", green, f"1;{green}"]
    return [color_code(colors.mix(back, green, part)) for part in (0.35, 0.55, 0.78, 1)]


def _git_color(spec):
    if spec.startswith("#"):
        return spec
    parts = spec.split(";")
    bold = "bold " if "1" in parts[:-1] else ""
    return bold + _GIT_NAMES.get(parts[-1], "normal")


def _bar(spec):
    codes = [str(spec["code"])] if "code" in spec else []
    if "fg" in spec:
        codes.append(color_code(spec["fg"]))
    if "bg" in spec:
        codes.append(color_code(spec["bg"], background=True))
    return f"\033[{';'.join(codes)}m" if codes else ""


def available_themes():
    """The usual one, the dark ones, the light ones and the one of the terminal. One that is broken is left out, and so
    are the ones without a name: they are of a version before 2.3, still there if a new one was unpacked over it."""
    found = {}
    for path in THEMES_DIR.glob("*.json"):
        try:
            theme = read_theme(path.stem)
            back = (theme.get("base") or {}).get("bg", "#000000")
            if theme.get("name"):
                found[path.stem] = (path.stem == TERMINAL_THEME, colors.light(back) > 0.18, path.stem != DEFAULT_THEME)
        except (OSError, ValueError, AttributeError):
            continue
    return sorted(found, key=lambda name: (*found[name], name))


def read_theme(name):
    with open(THEMES_DIR / f"{name}.json", encoding="utf-8") as file:
        return json.load(file)


def _from_the_terminal():
    """A theme with the colors of the terminal itself, each one moved as little as needed to be read."""
    letters, back, palette = _terminal
    only256 = _depth < 24
    letters = colors.readable(letters, back, only256=only256)
    dark = colors.light(back) < 0.18
    usual = read_theme("night" if dark else "light")["colors"]  # for the ones it did not say
    # Each color has a bright and a normal one. Some palettes keep grays among the bright ones.
    theirs = {"green": (10, 2), "yellow": (11, 3), "red": (9, 1), "cyan": (14, 6)}
    own = {}
    for name, numbers in theirs.items():
        found = [palette[number] for number in numbers if number in palette] or [usual[name]]
        own[name] = next((color for color in found if colors.strength(color) > 40), found[-1])
    own["gray"] = colors.mix(letters, back, 0.3)
    soft, accent = colors.mix(back, letters, 0.16), own["cyan"]
    bright = colors.readable(accent, back, only256=only256)
    box, lit = {"fg": letters, "bg": soft}, {"fg": back, "bg": bright}
    return {
        "over": back,
        "base": {"fg": letters},  # without a background: the terminal's own is seen, also a transparent one
        "colors": own,
        "bars": {
            "highlight": lit,
            "box": box,
            "selection": lit,
            "field": lit,
            "field_idle": box,
            "field_placeholder": {"fg": soft, "bg": bright},
            "field_placeholder_idle": {"fg": own["gray"], "bg": soft},
        },
    }


def _finished(data):
    """The theme ready to use: every pair of letters and background that Orbit draws can be read, also after rounding
    them to the 256 colors of a simpler terminal."""
    over = data["over"] = data.get("over") or (data.get("base") or {}).get("bg")
    if not over:
        return data  # only the codes of the terminal: nothing to work out
    only256 = _depth < 24
    if not _own_background and "bg" in data["base"]:
        over = data["over"] = _terminal[1] if _terminal else over
        data["base"] = {"fg": data["base"]["fg"]}
    if only256 and "bg" in data["base"]:  # without one, the background is the real one of the terminal
        over = data["over"] = colors.snap(over)
    base, bars, own = data["base"], data["bars"], data["colors"]
    base["fg"] = colors.readable(base["fg"], over, only256=only256)
    for name, color in own.items():
        own[name] = colors.readable(color, over, only256=only256)
    own["border"] = colors.mix(over, base["fg"], 0.3)
    own["bar"] = colors.mix(over, own["cyan"], 0.75)
    own["key"] = colors.mix(own["gray"], base["fg"], 0.55)  # stands out from the gray without calling for attention
    for bar in bars.values():
        back = bar["bg"] = colors.snap(bar["bg"]) if only256 else bar["bg"]
        bar["fg"] = colors.readable(bar["fg"], back, only256=only256)
    if "mark" not in bars:
        letters = [base["fg"], *(own[name] for name in COLOR_NAMES if name != "gray")]
        accent = own["cyan"]
        for part in TINTS:
            tint = colors.mix(over, accent, part)
            tint = colors.snap(tint) if only256 else tint
            if tint != over and all(colors.contrast(color, tint) >= colors.LEAST for color in letters):
                break
        else:  # no soft background goes well with these colors as they are: they move a little too
            for name in COLOR_NAMES:
                own[name] = colors.readable(own[name], over, tint, only256=only256)
            base["fg"] = colors.readable(base["fg"], over, tint, only256=only256)
        bars["mark"] = {"bg": tint}
    # What is selected has to be seen over the box where one types too, and not only over the page.
    chosen, behind = bars["selection"], (over, bars["mark"].get("bg", over))
    chosen["bg"] = colors.apart(chosen["bg"], *behind, only256=only256)
    chosen["fg"] = colors.readable(chosen["fg"], chosen["bg"], only256=only256)
    if "fg" not in bars["mark"]:  # the box where one types is soft too, and what it asks for can be read
        tint = bars["mark"]["bg"]
        bars["field"] = {"fg": base["fg"], "bg": tint}
        bars["field_placeholder"] = {"fg": colors.readable(own["gray"], tint, only256=only256), "bg": tint}
    return data


def use_theme(name=None):
    """Activates a theme (an unknown or broken one falls back to the usual one). Returns its name."""
    global _theme_name, PALETTE, BASE, SOFT, _mark_is_solid
    name = name or DEFAULT_THEME
    try:
        data = read_theme(TERMINAL_THEME if _depth < 8 else name)
        if not data.get("base") and _terminal and _depth >= 8:
            data = _from_the_terminal()
        data["colors"] = {key: str(data["colors"][key]) for key in (*COLOR_NAMES, *data["colors"])}
        data = _finished(data)
    except (OSError, ValueError, KeyError, TypeError):
        if name == DEFAULT_THEME:
            raise
        return use_theme(DEFAULT_THEME)
    PALETTE = {key: (color_code(value), _git_color(value)) for key, value in data["colors"].items()}
    PALETTE.update((f"level{n}", (code, "")) for n, code in enumerate(_shades(data), 1))
    _tones.clear()
    _tones.update(data["colors"], text=(data.get("base") or {}).get("fg", "1"))
    over = data.get("over")
    _tones["back"] = over or ""
    _tones["ring"] = colors.mix(over, _tones["cyan"], 0.28) if over else _tones["gray"]
    BASE = _bar(data["base"]) if data.get("base") else ""
    bars = data["bars"]
    for bar in BARS:
        globals()[bar.upper()] = _bar(bars.get(bar, {}))
    _mark_is_solid = "fg" in bars["mark"] or "code" in bars["mark"]
    soft = over and not _mark_is_solid and colors.mix(over, bars["mark"]["bg"], 0.55)
    SOFT = _bar({"bg": soft}) if soft else ""
    _theme_name = name
    return name


def theme():
    return _theme_name


def look():
    """Changes when anything about the colors does: what is kept drawn has to be drawn again."""
    return _theme_name, _depth, _own_background, _terminal and _terminal[1], _enabled


def tone(name):
    """A color of the theme to mix or to draw with: «#RRGGBB», or a code if it only has the ones of the terminal."""
    return _tones[name]


def painted(letters, back=None):
    """What starts a text with these letters and this background."""
    return f"\033[{color_code(letters)}{';' + color_code(back, background=True) if back else ''}m"


def set_enabled(value):
    global _enabled
    _enabled = bool(value)


def enabled():
    return _enabled


def base():
    """What every row of a full screen starts with (and returns to after each color), or ""."""
    return BASE if _enabled else ""


def around():
    """(the background of the theme, the color of the letters) for what the terminal paints by itself: the edge of its
    window and the cursor of the text. "" for the ones that are its own."""
    if not _enabled or _depth < 24:
        return "", ""
    own = _tones["back"] if _own_background and "48;" in BASE else ""
    return own, _tones["text"] if _tones["text"].startswith("#") else ""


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


def soft_edge(text):
    """The frame of a card without the keyboard."""
    return color("border", text)


def bar(text):
    """What says which part is in view."""
    return color("bar" if "bar" in PALETTE else "cyan", text)


# Named styles used by screens that receive (text, style) pairs.
_STYLES = {"title": cyan, "gray": gray, "hint": gray, "warning": red, "ok": green, "yellow": yellow}


def styled(style, text):
    return _STYLES[style](text) if style in _STYLES else text


def title(text):
    return bold(cyan(text))


def lit_text(text):
    """Something that is only words and can be clicked, under the mouse."""
    return color("cyan", f"\033[1;4m{text}") if _enabled else text


def bold(text):
    return f"\033[1m{text}" if _enabled else text


def rule(columns):
    return gray("─" * columns)


def section(text, columns=0):
    """The title of a group: small, gray, with a line that goes to the edge."""
    return gray(f"{text} " + "─" * max(0, columns - width(text) - 1)) if columns else gray(text)


class Head:
    """The top of a screen: where you are and, at the right, something to know about it."""

    def __init__(self, *crumbs, right=""):
        self.crumbs, self.right = crumbs, right
        self.way = crumbs  # with the menus in between that were gone through, if the session knows more of them

    def _shown(self, columns):
        """(the names that fit, how many of the first ones are left out, the columns for them, what goes at the
        right). The last name is never left out."""
        side = cut(self.right, max(0, columns // 2))
        room = max(8, columns - width(side) - 2)
        names, out = [APP_NAME, *self.way], 0
        while len(names) > 1 and width(" › ".join(names)) > room:
            del names[0]
            out += 1
        return names, out, room, side

    def line(self, columns):
        names, _, room, side = self._shown(columns)
        if _enabled:
            left = gray(" › ").join([*map(gray, names[:-1]), title(names[-1])])
        else:
            left = " > ".join(names)
        left = cut(left, room)
        return left + " " * max(1, columns - width(left) - width(side)) + side

    def places(self, columns):
        """[(names up to it, first column, the one after the last)] of each place that one can go back to."""
        names, out, _, _ = self._shown(columns)
        found, start = [], 0
        for number, name in enumerate(names[:-1], out):
            found.append((tuple(self.way[:number]), start, start + width(name)))
            start += width(name) + 3
        return found

    def __call__(self, columns):
        """For the screens that are only text."""
        return [self.line(columns), rule(columns), ""]


def head(*crumbs, right=""):
    return Head(*crumbs, right=right)


def keys(text):
    """Keys and what they do, «[Esc] cancel», without calling for attention: the key a bit lighter than the rest."""
    if not _enabled:
        return text.replace("[", "").replace("]", "")
    parts = [part for part in re.split(r"(\[[^]]+\])", text) if part]
    return "".join(color("key", part[1:-1]) if part.startswith("[") else gray(part) for part in parts)


def help_line():
    """The only help that is always in view: which key has all of it."""
    return keys(t("menu.help_line"))


def box(label, active, lit=False):
    """A button: highlighted or not. With brackets if there is no background of its own to draw it with. `lit`: the
    mouse is on one that opens something in the same screen, where another one is already highlighted."""
    if _enabled and (active or BOX):
        back = HIGHLIGHT if active else (MARK + BOLD) if lit else BOX
        label = strip_ansi(label) if active or lit else label.replace(RESET, RESET + back)
        return f"{back}  {label}  {RESET}"
    if _enabled:
        return f"{cyan('[')} {bold(label) if lit else label} {cyan(']')}"
    return f"[ {label} ]" if active or lit else f"  {label}  "


@lru_cache(maxsize=2048)
def over(row, column, sign):
    """A row with `sign` over what it has from `column` on. The bars do it with every row, and most do not change."""
    return pad(window(row, 0, column), column) + sign + window(row, column + width(sign), 10**6)


def chip(text):
    """The name of a key, drawn like one."""
    return f"{BOX} {text} {RESET}" if _enabled and BOX else f"[{text}]"


def mark(text, columns):
    """The row of a list that is marked, `columns` wide: a soft background and a bar at its left. Its letters keep
    their colors (the gray ones become normal), unless the theme has one color for all of them."""
    if not _enabled:
        return pad(">" + strip_ansi(text), columns)
    if _mark_is_solid:
        return f"{MARK}{pad('▌' + strip_ansi(text), columns)}{RESET}"
    text = text.replace(f"\033[{PALETTE['gray'][0]}m", "").replace(RESET, RESET + MARK + BOLD)
    return f"{MARK}{cyan('▌')}{MARK}{BOLD}{pad(text, columns - 1)}{RESET}"


def soft_mark(text, columns):
    """The row that what is under the list talks about, or that Enter would choose of what is being typed: hardly lit,
    with a bar at its left. The gray letters become normal, as in the marked one."""
    if not _enabled or not SOFT:
        return pad(("·" if not _enabled else cyan("▎")) + text, columns)
    text = text.replace(f"\033[{PALETTE['gray'][0]}m", "").replace(RESET, RESET + SOFT)
    return f"{SOFT}{cyan('▎')}{SOFT}{pad(text, columns - 1)}{RESET}"


def yes_no(value):
    """What a setting that is switched says, always as wide."""
    yes, no = t("common.yes"), t("common.no")
    return green(pad(yes, width(no))) if value else red(pad(no, width(yes)))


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
