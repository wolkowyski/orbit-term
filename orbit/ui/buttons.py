"""Buttons drawn as boxes (like Sí / No), shared by every screen that has some."""

from orbit.ui import style
from orbit.ui.marquee import PAUSE_STEPS
from orbit.ui.text import columns_to_index, cut, slide_offset, width

GAP, PADDING = 2, 4  # space between boxes, two spaces inside each side


def layout(labels, columns):
    """(row, start, end) of each box. The ones that do not fit in a row go to the next one."""
    boxes, row, start = [], 0, 0
    for label in labels:
        size = min(width(label) + PADDING, max(PADDING + 1, columns))
        if start and start + size > columns:
            row, start = row + 1, 0
        boxes.append((row, start, start + size))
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
    places, lines = layout(labels, columns), []
    for i, (row, start, end) in enumerate(places):
        box = style.box(_shown(labels[i], end - start - PADDING, step if i == lit else None), i == lit)
        if row == len(lines):
            lines.append(box)
        else:
            lines[row] += " " * GAP + box
    return lines, places
