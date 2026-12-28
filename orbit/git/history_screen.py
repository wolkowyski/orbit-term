"""The history as a picture: a timeline ribbon on top (days, the current branch as a line of dots, tags and a mark
under the chosen commit), and under it the commits with their rails of colors, with what each one changed beside it."""

import time
from collections import Counter
from dataclasses import dataclass

from orbit.core import project as P
from orbit.git import graph
from orbit.git.repo import EVERY_BRANCH, commits_outside
from orbit.git.runner import run
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.split import SplitScreen
from orbit.ui.text import cut, width

BATCH = 200  # commits read each time the end of the list is reached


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


def load(limit):
    """The newest commits of every branch, in an order that draws well."""
    fields = "%H%x1f%h%x1f%P%x1f%ct%x1f%an%x1f%D%x1f%s"
    out = run("log", *EVERY_BRANCH, f"-{limit}", f"--format={fields}").lines
    outside = commits_outside()
    unpushed = set(run("rev-list", "@{u}..HEAD").words)  # nothing if the branch is not on GitHub
    commits = []
    for line in out:
        parts = line.split("\x1f", 6)
        if len(parts) != 7:
            continue
        full, short, parents, stamp, author, refs, subject = parts
        commits.append(
            Commit(
                full,
                short,
                parents.split(),
                float(stamp) if stamp.isdigit() else 0.0,
                author,
                refs,
                subject,
                full not in outside,
                full in unpushed,
            )
        )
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
    return "".join(
        style.color(graph.LANE_COLORS[lane % len(graph.LANE_COLORS)], char) if char.strip() else char
        for char, lane in cells
    )


def _cells(row):
    return "".join(style.color(color, char) if color else char for char, color in row)


class HistoryScreen(SplitScreen):
    """Returns ("show" or "revert", hash) or None (Esc)."""

    keys = {"enter": "show", "v": "revert", "right": "show"}
    list_part = 0.62

    def __init__(self, branch, selected, limit):
        super().__init__(selected)
        self.branch = branch
        self._read(limit)
        self.crumbs, self.right = (P.current.name, t("history.title")), style.green(branch)
        self.keys_help, self.list_title = t("history.keys"), t("history.commits")

    def _read(self, limit):
        commits = load(limit)
        self.limit, self.has_more = limit, len(commits) == limit
        self.commits = {c.full: c for c in commits}
        self.graph = graph.build([(c.full, c.parents) for c in commits])
        self.rail_width = graph.width_of(self.graph)
        self._choosable = [row.commit for row in self.graph]
        self._drawn, self._beside = [], {}  # its rows, and the rails of each commit

    def select(self, position):
        super().select(position)
        if self.selected == len(self._choosable) - 1:
            self._read_more()

    def scroll_to(self, top):
        super().scroll_to(top)
        total, shown = self._list_size
        if self.top >= total - shown:
            self._read_more()

    def _read_more(self):
        if self.has_more:
            marked = self.current()
            self._read(self.limit + BATCH)
            self.selected = self._choosable.index(marked)  # older commits can move the rows of other branches

    def title_of(self, key):
        return self.commits[key].short

    def options(self):
        return [("show", t("history.see_changes")), ("revert", t("history.go_back_here"))]

    def head_lines(self, room):
        points = [graph.Point(c.when, c.on_head, tuple(c.tags())) for c in self.commits.values()]
        ribbon = graph.ribbon(
            points,
            room,
            self.selected,
            now=time.time(),
            day_names=t("history.weekdays").split(),
            today_name=t("history.today"),
        )
        return [*map(_cells, ribbon)]

    def rows(self):
        """Each commit with its rails, whole. They are kept: there can be thousands."""
        if not self._drawn:
            for row in self.graph:
                rails = _rails(row.cells) + " " * max(0, self.rail_width - len(row.cells))
                self._beside[row.commit] = rails
                self._drawn += [(_rails(row.above), None)] if row.above else []
                self._drawn.append((f"{rails} {self._commit_line(self.commits[row.commit])}", row.commit))
                self._drawn += [(_rails(row.below), None)] if row.below else []
        return self._drawn

    def short(self, key, room):
        """Its message is what is cut, and not the branches that end in it."""
        return f"{self._beside[key]} {self._commit_line(self.commits[key], max(10, room - self.rail_width - 1))}"

    def _commit_line(self, commit, room=10**6):
        labels = "".join(style.yellow(f" ◆ {tag}") for tag in commit.tags())
        labels += "".join(
            style.cyan(f" ({b})") if b == self.branch else style.gray(f" ({b})") for b in commit.branches()
        )
        if commit.unpushed:
            labels += style.cyan(" " + t("history.unpushed"))
        subject = cut(commit.subject, max(16, room - width(commit.short) - 1 - width(labels)))
        subject = subject if commit.on_head else style.gray(subject)
        return cut(f"{style.yellow(commit.short)} {subject}{labels}", room)

    def detail(self, key, room):
        commit = self.commits[key]
        when = time.strftime("%d/%m/%Y %H:%M", time.localtime(commit.when)) if commit.when else ""
        lines = [style.bold(commit.subject), style.gray(f"{commit.author} · {when}"), ""]
        body = run("log", "-1", "--format=%b", key).out
        lines += [*body.split("\n"), ""] if body else []
        for added, removed, path in files_of(commit):
            mark = style.green("+") if removed == "0" else style.red("-") if added == "0" else style.yellow("~")
            counts = (style.green(f" +{added}") if added not in ("0", "-") else "") + (
                style.red(f" -{removed}") if removed not in ("0", "-") else ""
            )
            lines.append(f"{mark} {path}{counts}")
        return lines if lines[-1] else [*lines, style.gray(t("history.no_files"))]
