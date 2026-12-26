"""Buttons drawn as boxes (like Sí / No), shared by every screen that has some."""

from orbit.ui import style
from orbit.ui.marquee import PAUSE_STEPS
from orbit.ui.text import columns_to_index, cut, slide_offset, width

GAP, PADDING = 2, 4  # space between boxes, two spaces inside each side


def numbered(labels):
    """The labels with the number that presses each one, when there is something to choose from."""
    return [f"{n} {label}" for n, label in enumerate(labels, 1)] if 1 < len(labels) < 10 else list(labels)


def pressed(key, labels):
    """The position of the button whose number was typed, or None."""
    number = int(key.char) if key.is_char() and key.char in "123456789" else 0
    return number - 1 if 1 < len(labels) < 10 and 0 < number <= len(labels) else None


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


def draw(labels, lit, columns, step=None):
    """(lines, places) of the boxes. `lit` is the index of the lit one (-1 for none) and `places` has the
    (line, start, end) of each one, to know which was pressed."""
    places, lines = layout(labels, columns) if labels else [], []
    for i, (row, start, end) in enumerate(places):
        box = style.box(_shown(labels[i], end - start - PADDING, step if i == lit else None), i == lit)
        if row == len(lines):
            lines.append(box)
        else:
            lines[row] += " " * GAP + box
    return lines, places
