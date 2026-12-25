"""Tests seen while they run: a progress bar, one row per file with a dot per test (green passed, red failed, gray
still to run) and the first failure always in view, with buttons to open it in the editor or run only it again."""

from orbit import ui
from orbit.i18n import t
from orbit.project.live_run import FAILED, LiveRun
from orbit.ui import buttons, programs, style
from orbit.ui.console import LINES_PER_FRAME, take
from orbit.ui.menu_screen import block_of
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import cut, pad, width

NAME_ROOM = 34  # widest group name shown
BAR_ROOM = 24  # width of the progress bar
CAN_RUN_ONE = ("unittest", "pytest", "cargo", "go")


def dots(group, room):
    """A dot per test, or per few tests when they do not fit: red if any of them failed, gray while any is still
    to run, green when all passed."""
    count = max(group.count, 1)
    per_dot = max(1, -(-count // max(1, room)))
    out = []
    for start in range(0, count, per_dot):
        chunk = group.results[start : start + per_dot]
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
    """Returns (what to do, test or None): "again" (all of them, or one), "details", "back" or "stopped"."""

    def __init__(self, title, source, tool="", open_failure=None):
        super().__init__()
        self.title, self.source, self.tool = title, source, tool
        self.open_failure = open_failure  # opens a failing test's file and returns a message for the screen
        self.run = LiveRun(tool)
        self.shown = 0  # which failure is in view
        self.focus = None  # which button has the keyboard focus; until the arrows move it, the last one
        self.hover = -1
        self.mouse_mode = False
        self.message = ""

    # --- reading ---

    def tick(self, now):
        if self.run.finished:
            return False, None
        changed = False
        for item in take(self.source, LINES_PER_FRAME):
            changed = True
            if item is None:
                self.run.end()
                break
            text, complete = item
            if complete:
                self.run.feed(text)
        return changed, now + 0.1

    # --- buttons ---

    def failure(self):
        return self.run.failures[min(self.shown, len(self.run.failures) - 1)] if self.run.failures else None

    def labels(self):
        """[(what it does, its name)] of the buttons, in one row."""
        failure, names = self.failure(), []
        if failure:
            if self.open_failure and failure["file"]:
                names.append(("open", t("live.open_in_editor")))
            if self.tool in CAN_RUN_ONE and self.run.finished:
                names.append(("one", t("live.rerun_this")))
        if self.run.finished:
            return [*names, ("again", t("live.rerun_all")), ("details", t("live.details")), ("back", t("common.back"))]
        return [*names, ("stopped", t("console.stop_process"))]

    def press(self, action):
        if action == "open":
            self.message = self.open_failure(self.failure())
        elif action == "one":
            self.finish(("again", self.failure()["id"]))
        else:
            self.finish((action, None))

    def _focused(self, labels):
        return len(labels) - 1 if self.focus is None else min(self.focus, len(labels) - 1)

    def on_key(self, key):
        super().on_key(key)
        self.mouse_mode = False
        labels = self.labels()
        if key.name in ("left", "right"):
            self.focus = (self._focused(labels) + (1 if key.name == "right" else -1)) % len(labels)
        elif key.name in ("up", "down") and self.run.failures:
            self.shown = (self.shown + (1 if key.name == "down" else -1)) % len(self.run.failures)
        elif key.name == "enter":
            self.press(labels[self._focused(labels)][0])
        elif key.name == "esc":
            self.press("back" if self.run.finished else "stopped")

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        self.mouse_mode = True
        kind, value = hit(frame.zones, line, mouse.x) or (None, None)
        self.hover = value if kind == "button" else -1
        if mouse.kind != "press":
            return
        if kind == "button":
            self.press(self.labels()[value][0])
        elif kind == "group":
            self.shown = next((i for i, f in enumerate(self.run.failures) if f["group"] == value), self.shown)

    # --- drawing ---

    def render(self, columns, rows):
        left, wide = block_of(columns)
        run, margin, zones = self.run, " " * left, {}
        total, done = run.total(), run.done()
        progress = f"{bar(done, total)}  {done}/{total} · {t('live.seconds', n=f'{run.elapsed():.0f}')}"
        lines = [
            *style.head(*ui.current().place[:1], t("live.title"))(wide)[:2],
            pad(style.gray(cut(self.title, max(8, wide - width(progress) - 2))), wide - width(progress)) + progress,
            "",
        ]
        header, groups = len(lines), list(run.groups.values())
        name_room = min(NAME_ROOM, wide // 3, max((width(g.name) for g in groups), default=8))
        for group in groups:
            count = f"{group.done() - group.failed()}/{group.count}"
            count = style.red(count) if group.failed() else style.gray(count)
            zones[("group", group.key)] = (len(lines), left, left + wide)
            name = pad(cut(group.name, name_room), name_room)
            lines.append(
                f"{group_icon(group, not run.finished)} {name}  {dots(group, max(4, wide - name_room - 14))}  {count}"
            )
        if not groups:  # nothing yet, or a tool whose results Orbit cannot read
            lines += [style.gray(cut(line, wide)) for line in run.output[-8:]] or [style.gray(t("live.waiting"))]
        first_footer = len(lines)
        lines += self._footer(wide)
        labels = self.labels()
        lit = self.hover if self.mouse_mode else self._focused(labels)
        names = [label for _, label in labels]
        for i, (start, end, _) in enumerate(buttons.layout(names, wide)):
            zones[("button", i)] = (len(lines), left + start, left + end)
        lines.append(buttons.row(names, lit, wide))
        return Frame([margin + line for line in lines], zones, header=header, footer=len(lines) - first_footer)

    def _footer(self, room):
        run, failure = self.run, self.failure()
        lines = [""]
        if failure:
            many = len(run.failures)
            count = "  " + style.gray(t("live.failure_of", n=self.shown + 1, total=many)) if many > 1 else ""
            lines.append(
                cut(style.red(f"✘ {failure['group']} · {failure['description']}"), room - width(count)) + count
            )
            if failure["reason"]:
                lines.append("  " + style.yellow(cut(failure["reason"], room - 2)))
            if failure["file"]:
                lines.append("  " + style.gray(cut(f"{failure['file']}:{failure['line']}", room - 2)))
        elif run.finished and not run.cut_short():
            total = run.total()
            lines.append(
                style.yellow(t("live.none_ran")) if total == 0 else style.green("✔ " + (t("live.all_passed", n=total)))
            )
        if run.cut_short():
            lines.append(style.red(t("live.cut_short", done=run.done(), total=run.total())))
        if self.message:
            lines.append(style.gray(self.message))
        return [*lines, ""]


def watch(process, title, tool="", open_failure=None):
    """Shows a running test program live. Returns the screen's result and the run (with its output)."""
    source = programs.read_output(process)
    screen = LiveTestsScreen(title, source, tool, open_failure)
    session = ui.current()
    if not session.full_screen:
        return _plain(source, screen.run, title)
    try:
        result = session.run(screen)
    finally:
        source.closed = True
    if result[0] == "stopped":
        programs.stop(process)
    return result, screen.run


def _plain(source, run, title):
    """Without a full screen: a line per group when it ends, and the failures with their reasons."""
    ui.say(title)
    reported = set()
    while (item := source.get()) is not None:
        text, complete = item
        if complete:
            run.feed(text)
        for group in run.groups.values():
            if group.key not in reported and group.count and group.done() >= group.count:
                reported.add(group.key)
                ui.say(
                    f"  {'✘' if group.failed() else '✔'} {group.name}  {group.done() - group.failed()}/{group.count}"
                )
    run.end()
    if run.cut_short():
        ui.say(style.red("  " + t("live.cut_short", done=run.done(), total=run.total())))
    if not run.groups:
        for line in run.output:
            ui.say(line)
    for failure in run.failures:
        ui.say(style.red(f"  ✘ {failure['description']}: {failure['reason']}"))
    return ("back", None), run
