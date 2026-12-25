"""Tests seen while they run: a progress bar, one row per group with a dot per test (green passed, red failed,
gray still to run) and the first failure always in view, with buttons to open it in the editor or run only it
again. Used by Herramientas (Orbit's own tests) and by «Iniciar tests» (a project's tests).

The test program writes one «@orbit {json}» line per event: «plan» (the groups and how many tests each has),
«result» (one test) and «done». Everything else it writes is kept as its normal output."""
import json
import time
from dataclasses import dataclass, field

from menu import ui
from menu.i18n import t
from menu.ui import buttons, programs, style
from menu.ui.console import LINES_PER_FRAME, take
from menu.ui.screen import Frame, Screen
from menu.ui.text import cut, sanitize, width

PREFIX = "@orbit "
NAME_ROOM = 24       # widest group name shown
BAR_ROOM = 24        # width of the progress bar
FAILED = ("fail", "error")


@dataclass
class Group:
    key: str
    name: str
    count: int
    results: list = field(default_factory=list)   # outcomes in the order they arrived

    def done(self):
        return len(self.results)

    def failed(self):
        return sum(1 for r in self.results if r in FAILED)


class LiveRun:
    """What is known so far about a run, built from its event lines."""

    def __init__(self):
        self.groups = {}
        self.failures = []     # the «result» events of the tests that failed, in order
        self.output = []       # every line that was not an event
        self.started = time.monotonic()
        self.seconds = None    # set when the run ends
        self.finished = False

    def feed(self, line):
        """Takes one line of the program. What it says ends up on the screen, so it is made safe first."""
        start = line.find(PREFIX)
        if start < 0:
            self.output.append(sanitize(line))
            return
        if start:  # something written without a line break before the event (progress dots)
            self.output.append(sanitize(line[:start]))
            line = line[start:]
        try:
            event = json.loads(line[len(PREFIX):])
        except ValueError:
            self.output.append(line)
            return
        kind = event.get("kind")
        if kind == "plan":
            for g in event.get("groups", []):
                self.groups[g["key"]] = Group(g["key"], g.get("name") or g["key"], int(g.get("count", 0)))
        elif kind == "result":
            group = self.groups.setdefault(event.get("group", ""), Group(event.get("group", ""),
                                                                         event.get("group", ""), 0))
            group.results.append(event.get("outcome", "ok"))
            group.count = max(group.count, group.done())
            if event.get("outcome") in FAILED:
                self.failures.append(event)
        elif kind == "done":
            self.seconds = float(event.get("seconds", 0))

    def total(self):
        return sum(g.count for g in self.groups.values())

    def done(self):
        return sum(g.done() for g in self.groups.values())

    def cut_short(self):
        """The program ended without saying «done» and with tests still to run: it crashed or was closed."""
        return self.finished and self.seconds is None and self.done() < self.total()

    def elapsed(self):
        return self.seconds if self.seconds is not None else time.monotonic() - self.started


def dots(group, room):
    """A dot per test, or per few tests when they do not fit: red if any of them failed, gray while any is still
    to run, green when all passed."""
    count = max(group.count, 1)
    per_dot = max(1, -(-count // max(1, room)))
    out = []
    for start in range(0, count, per_dot):
        chunk = group.results[start:start + per_dot]
        if any(r in FAILED for r in chunk):
            out.append(style.red("●"))
        elif len(chunk) < min(per_dot, count - start):
            out.append(style.gray("○"))
        elif all(r == "skip" for r in chunk):
            out.append(style.yellow("●"))
        else:
            out.append(style.green("●"))
    return "".join(out)


def group_icon(group, running):
    if group.failed():
        return style.red("✘")
    if group.done() >= group.count and group.count:
        return style.green("✔")
    if group.done() and running:
        return style.cyan("◐")
    return style.gray("·")


def bar(done, total, room=BAR_ROOM):
    filled = room if not total else round(room * done / total)
    return style.green("█" * filled) + style.gray("░" * (room - filled))


class LiveTestsScreen(Screen):
    """Returns ("rerun", test id), ("details", None) or ("back", stopped by the user)."""

    def __init__(self, title, source, can_open=True):
        super().__init__()
        self.title, self.source, self.can_open = title, source, can_open
        self.run = LiveRun()
        self.shown = 0            # which failure is in view
        self.focus = 0            # which button has the keyboard focus
        self.hover = -1
        self.mouse_mode = False
        self.stopped = False
        self.message = ""

    # --- reading ---

    def tick(self, now):
        changed = False
        for item in take(self.source, LINES_PER_FRAME):
            changed = True
            if item is None:
                self.run.finished = True
                break
            text, complete = item
            if complete:
                self.run.feed(text)
        return changed, None if self.run.finished else now + 0.1

    # --- buttons ---

    def failure_labels(self):
        if not self.run.failures:
            return []
        names = []
        if self.can_open and self.run.failures[min(self.shown, len(self.run.failures) - 1)].get("file"):
            names.append(("open", t("live.open_in_editor")))
        return names + [("rerun", t("live.rerun_this"))]

    def nav_labels(self):
        if self.run.finished:
            return [("details", t("live.details")), ("back", t("console.back_to_menu"))]
        return [("stop", t("console.stop_process"))]

    def labels(self):
        """Every button, in keyboard order: the failure's (beside it) and then the bottom row."""
        return self.failure_labels() + self.nav_labels()

    def press(self, action):
        failure = self.run.failures[self.shown] if self.run.failures else None
        if action == "open" and failure:
            self.message = self.open_failure(failure)
        elif action == "rerun" and failure:
            self.finish(("rerun", failure["id"]))
        elif action == "details":
            self.finish(("details", None))
        elif action in ("back", "stop"):
            self.stopped = action == "stop"
            self.finish(("back", self.stopped))

    def open_failure(self, failure):
        """Overridden by the caller: opens the failing test's file. Returns a message for the screen."""
        return ""

    def on_key(self, key):
        super().on_key(key)
        self.mouse_mode = False
        labels = self.labels()
        if key.name in ("left", "right"):
            self.focus = (self.focus + (1 if key.name == "right" else -1)) % len(labels)
        elif key.name in ("up", "down") and self.run.failures:
            self.shown = (self.shown + (1 if key.name == "down" else -1)) % len(self.run.failures)
        elif key.name == "enter":
            self.press(labels[min(self.focus, len(labels) - 1)][0])
        elif key.name == "esc":
            self.press("back" if self.run.finished else "stop")

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        self.mouse_mode = True
        zone = next((k for k, (row, start, end) in frame.zones.items()
                     if row == line and start <= mouse.x < end), None)
        self.hover = zone[1] if isinstance(zone, tuple) and zone[0] == "button" else -1
        if mouse.kind == "press" and zone is not None:
            if zone[0] == "button":
                self.press(self.labels()[zone[1]][0])
            elif zone[0] == "group":
                first = next((i for i, f in enumerate(self.run.failures) if f.get("group") == zone[1]), None)
                if first is not None:
                    self.shown = first

    # --- drawing ---

    def render(self, columns, rows):
        usable = max(20, columns - 1)
        run = self.run
        total, done = run.total(), run.done()
        seconds = t("live.seconds", n=f"{run.elapsed():.0f}")
        top = f" {style.title(self.title)}"
        progress = f"{bar(done, total)}  {done}/{total} · {seconds}"
        gap = usable - width(top) - width(progress) - 1
        lines = [top + " " * max(2, gap) + progress if gap >= 2 else top, ""]
        if gap < 2:
            lines.insert(1, " " + progress)
        header = len(lines)
        zones = {}
        groups = list(run.groups.values())
        name_room = min(NAME_ROOM, max((width(g.name) for g in groups), default=8))
        dot_room = max(4, usable - name_room - 16)
        for group in groups:
            count = f"{group.done() - group.failed()}/{group.count}"
            count = style.red(count) if group.failed() else style.gray(count)
            name = cut(group.name, name_room)
            row = (f" {group_icon(group, not run.finished)} {name}{' ' * (name_room - width(name))}  "
                   f"{dots(group, dot_room)}  {count}")
            zones[("group", group.key)] = (len(lines), 0, usable)
            lines.append(row)
        if not groups:
            lines.append(" " + style.gray(t("live.waiting")))
        first_footer = len(lines)
        lines += self._footer(usable, run)
        labels = self.labels()
        lit = self.hover if self.mouse_mode else min(self.focus, len(labels) - 1)
        first = 0
        for row_labels in (self.failure_labels(), self.nav_labels()):
            if not row_labels:
                continue
            names = [label for _, label in row_labels]
            local = lit - first if first <= lit < first + len(names) else -1
            lines.append(buttons.row(names, local, columns))
            for i, (start, end, _) in enumerate(buttons.layout(names, columns)):
                zones[("button", first + i)] = (len(lines) - 1, start, end)
            lines.append("")
            first += len(names)
        lines.pop()
        return Frame(lines, zones, header=header, footer=len(lines) - first_footer)

    def _footer(self, usable, run):
        lines = [""]
        if run.failures:
            self.shown = min(self.shown, len(run.failures) - 1)
            failure = run.failures[self.shown]
            group = run.groups.get(failure.get("group"))
            where = f"{failure.get('file')}:{failure.get('line')}" if failure.get("file") else ""
            count = (" " + style.gray(t("live.failure_of", n=self.shown + 1, total=len(run.failures)))
                     if len(run.failures) > 1 else "")
            lines.append(" " + style.red(cut(f"✘ {group.name if group else ''} · {failure.get('description', '')}",
                                             usable - 14)) + count)
            if failure.get("reason"):
                lines.append("   " + style.yellow(cut(sanitize(failure["reason"]), usable - 4)))
            if where:
                lines.append("   " + style.gray(where))
        if run.cut_short():
            lines.append(" " + style.red(t("live.cut_short", done=run.done(), total=run.total())))
        elif run.finished and not run.failures:
            total = run.total()
            if total == 0:
                lines.append(" " + style.yellow(t("live.none_ran")))
            else:
                lines.append(" " + style.green(t("live.all_passed_one") if total == 1
                                               else t("live.all_passed", total=total)))
        if self.message:
            lines.append(" " + style.gray(self.message))
        lines.append("")
        return lines


def watch(process, title, open_failure=None):
    """Shows a running test program live. Returns the screen's result and the run (with its output)."""
    source = programs.read_output(process)
    screen = LiveTestsScreen(title, source, can_open=open_failure is not None)
    if open_failure is not None:
        screen.open_failure = open_failure
    session = ui.current()
    if not session.full_screen:
        return _plain(source, screen, title)
    try:
        result = session.run(screen)
    finally:
        source.closed = True
        if screen.stopped:
            programs.stop(process)
    return result, screen.run


def _plain(source, screen, title):
    """Without a full screen: a line per group when it ends, and the failures with their reasons."""
    ui.say(title)
    reported = set()
    while (item := source.get()) is not None:
        text, complete = item
        if not complete:
            continue
        screen.run.feed(text)
        for group in screen.run.groups.values():
            if group.key not in reported and group.count and group.done() >= group.count:
                reported.add(group.key)
                mark = "✘" if group.failed() else "✔"
                ui.say(f"  {mark} {group.name}  {group.done() - group.failed()}/{group.count}")
    screen.run.finished = True
    if screen.run.cut_short():
        ui.say(style.red("  " + t("live.cut_short", done=screen.run.done(), total=screen.run.total())))
    for failure in screen.run.failures:
        ui.say(style.red(f"  ✘ {failure.get('description', '')}: {failure.get('reason', '')}"))
    return ("back", False), screen.run
