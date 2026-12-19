"""Colors. One palette for everything the menu draws and for what Git paints by itself."""

# name: (terminal code, Git color name)
PALETTE = {
    "green": ("92", "brightgreen"),
    "yellow": ("33", "yellow"),
    "red": ("31", "red"),
    "cyan": ("1;96", "brightcyan"),
    "gray": ("90", "brightblack"),
}
HIGHLIGHT = "\033[107;30m"       # white background, black letters: what the mouse or keyboard points at
BOX = "\033[100m"                 # gray background: a button that is not highlighted
SELECTION = "\033[44;97m"         # blue background, white letters: selected text
FIELD = "\033[107;30m"
FIELD_IDLE = "\033[100m"
FIELD_PLACEHOLDER = "\033[107;90m"
FIELD_PLACEHOLDER_IDLE = "\033[100;37m"
INVERSE = "\033[7m"
INVERSE_OFF = "\033[27m"
RESET = "\033[0m"

_enabled = True


def set_enabled(value):
    global _enabled
    _enabled = bool(value)


def enabled():
    return _enabled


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
    """A button drawn as a box: white when highlighted, gray otherwise (with brackets when there are no colors)."""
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
