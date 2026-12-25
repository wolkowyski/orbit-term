"""A row of buttons drawn as boxes (like Sí / No), shared by every screen that has one."""

from orbit.ui import style
from orbit.ui.marquee import PAUSE_STEPS
from orbit.ui.text import columns_to_index, cut, slide_offset, width

GAP, PADDING = 2, 4  # space between boxes, two spaces inside each side


def _share(widths, total):
    """Shares `total` columns among boxes that would like `widths`: the short ones stay whole and the rest is
    split evenly among the long ones."""
    given = [0] * len(widths)
    pending = sorted(range(len(widths)), key=lambda i: widths[i])
    remaining = total
    for k, i in enumerate(pending):
        quota = remaining // (len(pending) - k)
        if widths[i] <= quota:
            given[i] = widths[i]
            remaining -= widths[i]
        else:
            for j in pending[k:]:
                given[j] = quota
            break
    return given


def layout(labels, columns):
    """(start, end, letters that fit) of each box. If the row does not fit, the long boxes get shorter."""
    widths = [width(label) + PADDING for label in labels]
    total = max(0, columns - GAP * (len(labels) - 1))
    if sum(widths) > total:
        widths = _share(widths, total)
    boxes, start = [], 0
    for w in widths:
        boxes.append((start, start + w, max(1, w - PADDING)))
        start += w + GAP
    return boxes


def _shown(label, letters, active, step):
    if width(label) <= letters:
        return label
    if active and step is not None:
        offset = slide_offset(step, width(label) - letters, PAUSE_STEPS)
        start = columns_to_index(label, offset)
        return label[start : start + letters]
    return cut(label, letters).removesuffix(style.RESET)


def row(labels, highlighted, columns, step=None):
    """The row of boxes as text. `highlighted` is the index of the lit box (-1 for none); a box whose label
    does not fit shows dots, or slides while highlighted (`step`)."""
    parts = []
    for i, (_, _, letters) in enumerate(layout(labels, columns)):
        parts.append(style.box(_shown(labels[i], letters, i == highlighted, step), i == highlighted))
    return (" " * GAP).join(parts)
