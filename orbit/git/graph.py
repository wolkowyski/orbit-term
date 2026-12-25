"""The drawing of the history as rails: one column per line of work, a dot per commit, and the joins where a
branch starts or is merged. Pure functions on (hash, parents) lists, so they are easy to test."""

import datetime
from dataclasses import dataclass, field

LANE_COLORS = ("green", "cyan", "yellow", "red")


@dataclass
class GraphRow:
    """One commit's row: `cells` is a list of (character, lane) pairs, two columns per lane. `above` is the row
    drawn over it where lines meet in it, `below` the row under it where its other parents start (empty if
    none)."""

    commit: str
    lane: int
    cells: list = field(default_factory=list)
    above: list = field(default_factory=list)
    below: list = field(default_factory=list)


def _row(lanes, chars):
    cells = []
    for index, expected in enumerate(lanes):
        cells += [(chars.get(index, "│" if expected is not None else " "), index), (" ", index)]
    return _trim(cells)


def _trim(cells):
    while len(cells) >= 2 and cells[-1][0] == " " and cells[-2][0] == " ":
        cells = cells[:-2]
    return cells


CORNERS = {("part", True): "╮", ("part", False): "╭", ("meet", True): "╯", ("meet", False): "╰"}


def _joins(width, active, col, meet, part):
    """The row under a commit where lines meet (`meet`: lanes that end in it) or part (`part`: lanes its other
    parents start): «├─╯», «├─╮» and the like."""
    targets = meet + part
    left, right = min(targets + [col]), max(targets + [col])
    chars = {}
    for p in range(width):
        if p == col:
            chars[p] = "┼" if left < col < right else ("├" if right > col else "┤")
        elif p in targets and p in (left, right):
            chars[p] = CORNERS[("meet" if p in meet else "part", p > col)]
        elif p in targets:
            chars[p] = "┴" if p in meet else "┬"
        elif left < p < right:
            chars[p] = "┼" if p in active else "─"
        else:
            chars[p] = "│" if p in active else " "
    cells = []
    for p in range(width):
        cells += [(chars[p], p), ("─" if left <= p < right else " ", p)]
    return _trim(cells)


def _lane_of(commit, lanes):
    """The lane that waits for a commit or, if none does, the first free one, which starts to."""
    if commit not in lanes:
        if None in lanes:
            lanes[lanes.index(None)] = commit
        else:
            lanes.append(commit)
    return lanes.index(commit)


def build(commits):
    """`commits`: [(hash, [parent hashes])] newest first, in topological order. Returns [GraphRow]."""
    lanes, rows = [], []
    for commit, parents in commits:
        col = _lane_of(commit, lanes)
        merged = [i for i, expected in enumerate(lanes) if expected == commit and i != col]
        row = GraphRow(commit, col)
        if merged:
            active = [i for i, expected in enumerate(lanes) if expected is not None and i != col and i not in merged]
            row.above = _joins(max(len(lanes), col + 1), active, col, merged, [])
        for i in merged:
            lanes[i] = None
        row.cells = _row(lanes, {col: "●"})
        lanes[col] = parents[0] if parents else None
        parted = [_lane_of(parent, lanes) for parent in parents[1:]]
        while lanes and lanes[-1] is None:
            lanes.pop()
        if parted:
            active = [i for i, expected in enumerate(lanes) if expected is not None and i != col and i not in parted]
            row.below = _joins(max(len(lanes), col + 1), active, col, [], parted)
        rows.append(row)
    return rows


def width_of(rows):
    """Columns the rails need."""
    return max([len(r.cells) for r in rows] + [len(r.above) for r in rows] + [len(r.below) for r in rows] + [0])


@dataclass
class Point:
    """A commit on the timeline: when, if it is in the current branch, and its tags."""

    when: float
    on_head: bool = True
    tags: tuple = ()


def place(when, first, last, columns):
    if last <= first:
        return columns - 1
    return max(0, min(columns - 1, round((when - first) / (last - first) * (columns - 1))))


def spread(points, first, last, columns, gap=2):
    """Each point's column: by its time, but at least `gap` columns from its neighbors, so commits made close
    together are still told apart."""
    order = sorted(range(len(points)), key=lambda i: points[i].when)
    xs = {}
    previous = None
    for i in order:
        x = place(points[i].when, first, last, columns)
        if previous is not None:
            x = max(x, previous + gap)
        xs[i] = previous = x
    if order and xs[order[-1]] > columns - 1:
        following = None
        for i in reversed(order):
            x = columns - 1 if following is None else min(xs[i], following - gap)
            xs[i] = following = max(0, x)
    return xs


def _dates(first, last, columns, day_names, today_name):
    """The row of days (or dates) of the timeline."""
    row = [(" ", None)] * columns
    span_days = (last - first) / 86400
    began = datetime.datetime.fromtimestamp(first)
    # Counted from the first day: Windows cannot say when a day of 1970 began.
    midnight = first - (began - began.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds()
    day = first_day = began.date()
    end = datetime.date.fromtimestamp(last)
    step = 1 if span_days <= 10 else 7 if span_days <= 70 else 30
    used_until = -1
    while day <= end:
        x = place(midnight + (day - first_day).days * 86400, first, last, columns)
        if day == end and today_name:
            text = today_name
        elif step == 1 and day_names:
            text = day_names[day.weekday()]
        else:
            text = day.strftime("%d/%m" if span_days <= 365 else "%m/%Y")
        if x > used_until and x + len(text) <= columns:
            row[x : x + len(text)] = [(char, "gray") for char in text]
            used_until = x + len(text)
        day += datetime.timedelta(days=step)
    return row


def _marks(points, xs, chosen, columns):
    """The row under the timeline: ▲ under the chosen commit and ◆ with the name of each tag that has room."""
    row = [(" ", None)] * columns
    if chosen is not None:
        row[chosen] = ("▲", "cyan")
    for i, point in enumerate(points):
        if not point.tags:
            continue
        tag, aside = point.tags[0], int(xs[i] == chosen)
        # The name goes to the left when there is no room to the right, where the newest commits are.
        for name, x in ((f"◆{tag}", xs[i] + aside), (f"{tag}◆", xs[i] - aside - len(tag))):
            if 0 <= x <= columns - len(name) and all(c == " " for c, _ in row[x : x + len(name)]):
                row[x : x + len(name)] = [(char, "yellow") for char in name]
                break
    return row


def ribbon(points, columns, selected=None, now=None, day_names=(), today_name=""):
    """The timeline over the history: the days (or dates) on top, the current branch as a line of dots, the
    other branches' commits under it, and a row of marks: ◆ for a tag, ▲ under the selected commit. Returns
    rows of (text, color) cells: a list per row of (char, color name or None)."""
    columns = max(10, columns)
    if not points:
        return []
    first = min(p.when for p in points)
    last = max(max(p.when for p in points), now or 0)
    xs = spread(points, first, last, columns)
    head = [i for i, p in enumerate(points) if p.on_head]
    head_row = [(" ", None)] * columns
    if head:
        for x in range(min(xs[i] for i in head), max(xs[i] for i in head) + 1):
            head_row[x] = ("─", "gray")
        for i in head:
            head_row[xs[i]] = ("●", "green")
    other_row = [(" ", None)] * columns
    for i, p in enumerate(points):
        if not p.on_head:
            other_row[xs[i]] = ("●", "cyan")
    chosen = xs.get(selected) if selected is not None else None
    rows = [_dates(first, last, columns, day_names, today_name), head_row]
    if any(c != " " for c, _ in other_row):
        rows.append(other_row)
    rows.append(_marks(points, xs, chosen, columns))
    return rows
