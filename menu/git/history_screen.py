"""«Ver historial de commits» as a picture: a timeline ribbon on top (days, the current branch as a line of dots,
tags and a mark under the chosen commit), and under it the commits with their rails of colors. The chosen
commit's files are shown beside the list (or under it, in a narrow window), with buttons to see its changes or
to go back to it."""
import datetime
from collections import Counter
from dataclasses import dataclass

from menu.git import graph
from menu.git.repo import EVERY_BRANCH, commits_outside
from menu.git.runner import run
from menu.i18n import t
from menu.project.status import ago
from menu.ui import buttons, style
from menu.ui.screen import Frame, Screen
from menu.ui.text import cut, strip_ansi, width

SIDE_FROM = 100      # columns from which the details go beside the list
SIDE_WIDTH = 42
LIMIT = 200          # commits read
LIST_ROWS = 8        # rows of commits in view, as few as possible, when the details go under the list


@dataclass
class Commit:
    full: str
    short: str
    parents: list
    when: float
    author: str
    refs: str
    subject: str
    on_head: bool = True
    unpushed: bool = False

    def tags(self):
        return [r.strip()[5:] for r in self.refs.split(",") if r.strip().startswith("tag: ")]

    def branches(self):
        names = [r.strip().replace("HEAD -> ", "") for r in self.refs.split(",") if r.strip()]
        return [n for n in names if n and n != "HEAD" and not n.startswith("tag: ")]


def load(limit=LIMIT):
    """The newest commits of every branch, in an order that draws well."""
    fields = "%H%x1f%h%x1f%P%x1f%ct%x1f%an%x1f%D%x1f%s"
    out = run("log", *EVERY_BRANCH, f"-{limit}", f"--format={fields}").lines
    outside = commits_outside()
    unpushed = set(run("rev-list", "@{u}..HEAD").words)   # nothing if the branch is not on GitHub
    commits = []
    for line in out:
        parts = line.split("\x1f", 6)
        if len(parts) != 7:
            continue
        full, short, parents, stamp, author, refs, subject = parts
        commits.append(Commit(full, short, parents.split(), float(stamp) if stamp.isdigit() else 0.0, author, refs,
                              subject, full not in outside, full in unpushed))
    return in_drawing_order(commits)


def in_drawing_order(commits):
    """Children always before their parents, and each line of work kept together: what `git log --topo-order` does,
    but Git walks the whole history for it and here only the commits that will be drawn."""
    by_hash = {c.full: c for c in commits}
    children = Counter(p for c in commits for p in c.parents if p in by_hash)
    ready = [c for c in reversed(commits) if not children[c.full]]
    ordered = []
    while ready:
        commit = ready.pop()
        ordered.append(commit)
        for parent in commit.parents:
            if parent in by_hash:
                children[parent] -= 1
                if not children[parent]:
                    ready.append(by_hash[parent])
    return ordered


def files_of(commit):
    """[(added, removed, path)] of what the commit changed (compared with its first parent)."""
    if commit.parents:
        out = run("diff", "--numstat", "--no-renames", commit.parents[0], commit.full).lines
    else:
        out = run("show", "--numstat", "--format=", "--root", commit.full).lines
    files = []
    for line in out:
        parts = line.split("\t", 2)
        if len(parts) == 3:
            files.append((parts[0], parts[1], parts[2]))
    return files


def _rails(cells):
    out = []
    for char, lane in cells:
        name = graph.LANE_COLORS[lane % len(graph.LANE_COLORS)]
        out.append(style.color(name, char) if char.strip() else char)
    return "".join(out)


def _cells(row):
    return "".join(style.color(color, char) if color else char for char, color in row)


class HistoryScreen(Screen):
    """Returns ("show", hash), ("revert", hash) or None (Esc)."""

    def __init__(self, commits, branch, selected=0):
        super().__init__()
        self.commits, self.branch = commits, branch
        self.rows = graph.build([(c.full, c.parents) for c in commits])
        self.rail_width = graph.width_of(self.rows)
        self.selected = min(selected, max(0, len(commits) - 1))
        self.top = 0
        self.files = {}
        self.hover = None

    def finish_with(self, action):
        if self.commits:
            self.finish((action, self.commits[self.selected].full))

    def move(self, step):
        self.selected = max(0, min(len(self.commits) - 1, self.selected + step))

    def on_key(self, key):
        super().on_key(key)
        steps = {"up": -1, "down": 1, "pageup": -10, "pagedown": 10, "home": -10 ** 6, "end": 10 ** 6}
        if key.name in steps:
            self.move(steps[key.name])
        elif key.name == "enter":
            self.finish_with("show")
        elif key.is_char() and key.char.lower() == "v":
            self.finish_with("revert")
        elif key.name == "esc":
            self.finish(None)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            self.move(-mouse.wheel)
            return
        target = next((k for k, (row, a, b) in frame.zones.items() if row == line and a <= mouse.x < b), None)
        self.hover = target
        if mouse.kind != "press" or target is None:
            return
        if target[0] == "commit":
            self.selected = target[1]
            if mouse.double:
                self.finish_with("show")
        elif target[0] == "button":
            self.finish_with(target[1])

    # --- drawing ---

    def _commit_line(self, index, room):
        commit = self.commits[index]
        labels = "".join(style.yellow(f" ◆ {tag}") for tag in commit.tags())
        labels += "".join(style.cyan(f" ({b})") if b == self.branch else style.gray(f" ({b})")
                          for b in commit.branches())
        if commit.unpushed:
            labels += style.cyan(" " + t("history.unpushed"))
        subject = commit.subject if commit.on_head else style.gray(commit.subject)
        text = f"{style.yellow(commit.short)} {subject}{labels}"
        return cut(text, room) if width(text) > room else text

    def _body(self, room):
        """[(text, commit index or None)] for every row of the list."""
        lines = []
        for index, row in enumerate(self.rows):
            if row.above:
                lines.append((_rails(row.above), None))
            rails = _rails(row.cells)
            pad = " " * max(0, self.rail_width - len(row.cells))
            commit_room = max(10, room - self.rail_width - 1)
            lines.append((f"{rails}{pad} {self._commit_line(index, commit_room)}", index))
            if row.below:
                lines.append((_rails(row.below), None))
        return lines

    def _details(self, room, most=8):
        commit = self.commits[self.selected]
        if commit.full not in self.files:
            self.files[commit.full] = files_of(commit)
        when = datetime.datetime.fromtimestamp(commit.when).strftime("%d/%m/%Y %H:%M") if commit.when else ""
        lines = [style.yellow(commit.short) + style.gray(f" · {ago(commit.when)}" if commit.when else ""),
                 style.gray(cut(f"{commit.author} · {when}", room)), ""]
        files = self.files[commit.full]
        for added, removed, path in files[:most]:
            mark = style.green("+") if removed == "0" else style.red("-") if added == "0" else style.yellow("~")
            counts = (style.green(f" +{added}") if added not in ("0", "-") else "") + \
                     (style.red(f" -{removed}") if removed not in ("0", "-") else "")
            lines.append(cut(f"{mark} {path}", max(8, room - width(strip_ansi(counts)))) + counts)
        if len(files) > most:
            lines.append(style.gray(t("history.more_files", n=len(files) - most)))
        if not files:
            lines.append(style.gray(t("history.no_files")))
        return lines

    def render(self, columns, rows):
        usable = max(30, columns - 1)
        side = usable >= SIDE_FROM
        list_room = usable - SIDE_WIDTH - 3 if side else usable - 1
        header = [" " + style.title(t("history.title")) + "  " + style.gray(t("history.branch", name=self.branch))]
        points = [graph.Point(c.when, c.on_head, tuple(c.tags())) for c in self.commits]
        header += [" " + _cells(r) for r in graph.ribbon(points, usable - 2, self.selected, now=datetime.datetime.now()
                                                          .timestamp(), day_names=t("history.weekdays").split(),
                                                          today_name=t("history.today"))]
        header.append(style.gray("─" * usable))
        labels = [("show", t("history.see_changes")), ("revert", t("history.go_back_here"))]
        help_line = " " + style.gray(t("history.keys"))
        # In a short window the list goes first: the details take what is left, from one file up.
        details = [] if side else self._details(usable - 2, max(1, min(8, rows - len(header) - 9 - LIST_ROWS)))
        footer_lines = 1 + (len(details) + 2 if not side else 0) + 2
        room = max(3, rows - len(header) - footer_lines)
        body = self._body(list_room)
        where = next(i for i, (_, index) in enumerate(body) if index == self.selected)
        if where < self.top:
            self.top = where
        elif where >= self.top + room:
            self.top = where - room + 1
        self.top = max(0, min(self.top, max(0, len(body) - room)))
        shown = body[self.top:self.top + room]
        zones, lines = {}, list(header)
        side_lines = self._details(SIDE_WIDTH) if side else []
        if side:
            side_lines.append("")
            for action, label in labels:
                side_lines.append((action, style.box(label, self.hover == ("button", action))))
        for i in range(room):
            text, index = shown[i] if i < len(shown) else ("", None)
            if index is not None:
                zones[("commit", index)] = (len(lines), 0, list_room + 1)
                if index == self.selected:
                    text = (style.HIGHLIGHT + strip_ansi(text) + style.RESET if style.enabled()
                            else "> " + strip_ansi(text))
            row = " " + text + " " * max(0, list_room - width(text))
            if side and i < max(len(shown), len(side_lines)):
                extra = side_lines[i] if i < len(side_lines) else ""
                if isinstance(extra, tuple):
                    zones[("button", extra[0])] = (len(lines), width(row) + 3, width(row) + 3 + width(extra[1]))
                    extra = extra[1]
                row = cut(row, list_room + 1) + style.gray(" │ ") + extra
            lines.append(row)
        if not side:
            lines.append(style.gray("─" * usable))
            lines += [" " + d for d in details]
            lines.append("")
            names = [label for _, label in labels]
            lines.append(buttons.row(names, -1 if not isinstance(self.hover, tuple) or self.hover[0] != "button"
                                     else [k for k, _ in labels].index(self.hover[1]), columns))
            for i, (start, end, _) in enumerate(buttons.layout(names, columns)):
                zones[("button", labels[i][0])] = (len(lines) - 1, start, end)
        lines.append("")
        lines.append(help_line)
        return Frame(lines, zones)
