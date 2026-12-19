"""A row of buttons drawn as boxes (like Sí / No), shared by every screen that has one."""
from menu.ui import style
from menu.ui.marquee import PAUSE_STEPS
from menu.ui.text import width, slide_offset, columns_to_index

MARGIN, GAP, PADDING = 2, 3, 4  # left margin, space between boxes, two spaces inside each side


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
    total = max(0, columns - 1 - MARGIN - GAP * (len(labels) - 1))
    if sum(widths) > total:
        widths = _share(widths, total)
    boxes, start = [], MARGIN
    for w in widths:
        boxes.append((start, start + w, max(1, w - PADDING)))
        start += w + GAP
    return boxes


def is_cut(labels, index, columns):
    return width(labels[index]) > layout(labels, columns)[index][2]


def _shown(label, letters, active, step):
    if width(label) <= letters:
        return label
    if active and step is not None:
        offset = slide_offset(step, width(label) - letters, PAUSE_STEPS)
        start = columns_to_index(label, offset)
        return label[start:start + letters]
    if letters >= 4:
        return label[:columns_to_index(label, letters - 3)] + "..."
    return label[:letters]


def row(labels, highlighted, columns, step=None):
    """The row of boxes as text. `highlighted` is the index of the lit box (-1 for none); a box whose label
    does not fit shows dots, or slides while highlighted (`step`)."""
    parts = []
    for i, (_, _, letters) in enumerate(layout(labels, columns)):
        parts.append(style.box(_shown(labels[i], letters, i == highlighted, step), i == highlighted))
    return " " * MARGIN + (" " * GAP).join(parts)


def hit(labels, columns, x):
    return next((i for i, (start, end, _) in enumerate(layout(labels, columns)) if start <= x < end), -1)
