"""The signs that a terminal can lack. The classic console of Windows and the one of Linux without a desktop only have
the letters of one font, and draw a question mark for the rest: there Orbit uses the closest one that they do have."""

ALWAYS = {
    **dict(zip("▘▝▖▗▚▞▛▜▙▟", "▀▀▄▄██████", strict=True)),  # quarters of a letter, in the logo
    **dict(zip("▁▂▃▅▆▇", "_▄▄███", strict=True)),
    **dict(zip("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "|/-\\|/-\\|/", strict=True)),
    "❯": ">",
    "▎": "▌",
    "▏": "│",
    "◍": "●",
    "◐": "○",
    "◆": "■",
    "★": "*",
    "✓": "√",
    "✘": "x",
    "✕": "x",
    "✎": "=",
}
CORNERS = dict(zip("╭╮╰╯□┃━", "┌┐└┘-█▄", strict=True))


def table(corners=True):
    """For str.translate. `corners`: the font has the rounded ones."""
    return str.maketrans(ALWAYS if corners else {**ALWAYS, **CORNERS})
