"""Cards: the frames with rounded corners that everything on the screen is in, and how they are put together."""

from orbit.ui import style
from orbit.ui.text import clip, cut, pad, strip_ansi, width

EDGES = 4  # columns that the frame of a card takes: a line and a space on each side
GAP = 1  # columns between two cards side by side


def edge(text, active=False, danger=False):
    """A piece of a frame: soft, or in color for the card with the keyboard or for one that warns."""
    return style.red(text) if danger else style.cyan(text) if active else style.color("border", text)


def top(columns, title="", right="", active=False, danger=False, ends="╭╮"):
    """The first row of a card, with its name and something to know about it at the right."""

    def line(text):
        return edge(text, active, danger)

    room = columns - 6
    right = cut(right, max(0, room - 6)) if right else ""
    name = cut(title, max(4, room - (width(right) + 3 if right else 0))) if title else ""
    if right and width(name) + width(right) + 3 > room:
        right = ""  # there is no place for both
    painted = (style.red(name) if danger else style.bold(style.cyan(name))) + _reset() if name else ""
    start = f"{line(ends[0] + '─')} {painted} " if name else line(ends[0] + "─")
    end = f" {right} {line('─' + ends[1])}" if right else line("─" + ends[1])
    return start + line("─" * max(0, columns - width(start) - width(end))) + end


def divider(columns, title="", right="", active=False, danger=False):
    """The row that starts another part of the same card."""
    return top(columns, title, right, active, danger, ends="├┤")


def bottom(columns, text="", active=False, danger=False):
    text = f" {cut(text, max(0, columns - 6))} " if text else ""
    fill = edge("─" * max(0, columns - 3 - width(text)), active, danger)
    return edge("╰", active, danger) + fill + text + edge("─╯", active, danger)


def _reset():
    return style.RESET if style.enabled() else ""


def inside(line, columns, active=False, danger=False, thumb=False):
    """A row of a card. `thumb`: the bar that says which part of a long list is in view goes over its edge."""
    side = edge("│", active, danger)
    last = style.cyan("┃") if thumb else side
    return f"{side} {pad(clip(line, columns - EDGES), columns - EDGES)} {last}"


def marked(line, columns, active=False, danger=False, thumb=False):
    """The marked row: its background goes from one edge of the card to the other."""
    side = edge("│", active, danger)
    last = style.cyan("┃") if thumb else side
    return f"{side}{style.mark(clip(line, columns - EDGES), columns - 2)}{last}"


def card(lines, columns, title="", right="", foot="", height=0, active=False, danger=False):
    """A whole card. `height`: rows it has to have, with its frame, so it ends where the one beside it does."""
    lines = [*lines, *[""] * (height - 2 - len(lines))]
    return [
        top(columns, title, right, active, danger),
        *(inside(line, columns, active, danger) for line in lines),
        bottom(columns, foot, active, danger),
    ]


def shared(needs, room):
    """The width of each card of a row, from what each one needs: the same for all if it can be. None if they do not
    fit."""
    count, spare = len(needs), room - sum(needs)
    if spare < 0:
        return None
    even = room // count
    found = [even] * count if max(needs) <= even else [need + spare // count for need in needs]
    found[-1] += room - sum(found)
    return found


def beside(*blocks, gap=GAP):
    """Blocks of rows side by side: [(rows, width)]. The short ones end with blank rows."""
    tall = max(len(rows) for rows, _ in blocks)
    padded = [[pad(row, columns) for row in rows] + [" " * columns] * (tall - len(rows)) for rows, columns in blocks]
    return [(" " * gap).join(row).rstrip(" ") for row in zip(*padded, strict=True)]


def thumb(total, shown, first):
    """(first row, last row) of the bar of a list of `total` rows of which `shown` are in view from `first`, or None
    if all of them are."""
    if total <= shown or shown < 1:
        return None
    size = max(1, round(shown * shown / total))
    start = round((shown - size) * first / (total - shown))
    return start, start + size - 1


def centered(line, columns):
    return " " * max(0, (columns - width(strip_ansi(line))) // 2) + line
