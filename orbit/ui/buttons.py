"""Buttons drawn as boxes (like Sí / No), shared by every screen that has some."""

from orbit.ui import style
from orbit.ui.marquee import PAUSE_STEPS
from orbit.ui.pointer import HELP
from orbit.ui.text import columns_to_index, cut, pad, slide_offset, width

GAP, PADDING = 2, 4  # space between boxes, two spaces inside each side


def size(labels):
    """Columns that they need to be in one row."""
    return sum(width(label) + PADDING + GAP for label in labels) - GAP if labels else 0


def steady(label, *others):
    """A name that changes, in the middle of the room of the longest that it can have: its button never changes size."""
    spare = max(map(width, (label, *others))) - width(label)
    return " " * (spare // 2) + pad(label, width(label) + spare - spare // 2)


def layout(labels, columns):
    """(row, start, end) of each box. If they do not fit in one row they are shared out among as few as needed, each
    with about as many, so none is left alone under the others."""
    sizes = [min(width(label) + PADDING, max(PADDING + 1, columns)) for label in labels]
    for rows in range(1, len(sizes) + 1):
        most = -(-len(sizes) // rows)
        shared = [sizes[first : first + most] for first in range(0, len(sizes), most)]
        if all(sum(row) + GAP * (len(row) - 1) <= columns for row in shared):
            break
    boxes = []
    for number, row in enumerate(shared):
        start = 0
        for size in row:
            boxes.append((number, start, start + size))
            start += size + GAP
    return boxes


def _shown(label, letters, step):
    """A label longer than the screen shows dots, or slides while its box is lit (`step`)."""
    if width(label) <= letters:
        return label
    if step is not None:
        offset = slide_offset(step, width(label) - letters, PAUSE_STEPS)
        start = columns_to_index(label, offset)
        return label[start : start + letters]
    return cut(label, letters).removesuffix(style.RESET)


def draw(labels, lit, columns, step=None, air=1):
    """(lines, places) of the boxes. `lit` is the index of the lit one (-1 for none) and `places` has the
    (line, start, end) of each one, to know which was pressed. `air`: blank lines between their rows, if they need more
    than one."""
    places, lines = layout(labels, columns) if labels else [], []
    places = [(row * (1 + air), start, end) for row, start, end in places]
    for i, (row, start, end) in enumerate(places):
        box = style.box(_shown(labels[i], end - start - PADDING, step if i == lit else None), i == lit)
        if row >= len(lines):
            lines += [""] * (row - len(lines)) + [box]
        else:
            lines[row] += " " * GAP + box
    return lines, places


def tabs(names, now, lit, columns, off=False):
    """The buttons that change what is in view, in the middle: (row, {number: (first column, the one after the last)}).
    now: the one in view, that is highlighted.  lit: the one under the mouse.  off: none of them is in view. If they do
    not fit, the one in view between two arrows."""
    if size(names) <= columns:
        row, places, start = "", {}, (columns - size(names)) // 2
        for number, name in enumerate(names):
            places[number] = start, start + width(name) + PADDING
            row = pad(row, start) + style.box(name, number == now and not off, lit=number == lit)
            start += width(name) + PADDING + GAP
        return row, places
    arrow, count = 1 + PADDING, f"{now + 1}/{len(names)}"
    name = cut(names[now], max(4, columns - 2 * (arrow + GAP) - PADDING - 2 - width(count))).removesuffix(style.RESET)
    first = max(0, (columns - 2 * (arrow + GAP) - width(name) - PADDING - 2 - width(count)) // 2)
    after = first + arrow + GAP + width(name) + PADDING + GAP
    before, following = (now - 1) % len(names), (now + 1) % len(names)
    parts = (
        style.box("‹", False, lit=lit == before),
        style.box(name, not off),
        style.box("›", False, lit=lit == following),
    )
    row = " " * first + (" " * GAP).join(parts) + f"  {style.gray(count)}"
    return row, {before: (first, first + arrow), following: (after, after + arrow)}


def footer(labels, lit, columns, step=None):
    """The last rows of a screen without a box to search: its buttons and, at the end, «F1 help». (lines, places of the
    buttons, zones of the help)."""
    helps = style.help_line()
    lines, places = draw(labels, lit, columns, step)
    end = max((end for row, _, end in places if row == len(lines) - 1), default=0)
    start = columns - width(helps)
    if end + 3 > start:
        lines += ["", ""]
        end = 0
    lines[-1] += " " * (start - end) + helps
    return lines, places, {HELP: (len(lines) - 1, start, columns)}
