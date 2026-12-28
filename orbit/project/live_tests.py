"""Tests seen while they run: a progress bar, one row per file with a dot per test (green passed, red failed, gray
still to run) and the first failure always in view, with buttons to open it in the editor or run only it again."""

from orbit import ui
from orbit.i18n import t
from orbit.project.live_run import FAILED
from orbit.ui import buttons, cards, programs, style
from orbit.ui.console import LINES_PER_FRAME, take
from orbit.ui.menu_look import block_of
from orbit.ui.screen import Frame, Screen
from orbit.ui.text import cut, pad, width

NAME_ROOM = 34  # widest group name shown
RESULT_ROWS = 4  # rows of the card with the failure in view
CAN_RUN_ONE = ("unittest", "pytest", "cargo", "go", "jest", "vitest")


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
        return style.green("✓")
    if group.done() and running:
        return style.cyan("◐")
    return style.gray("·")


def bar(done, total, room):
    filled = room if not total else round(room * done / total)
    return style.green("█" * filled) + style.gray("░" * (room - filled))


class LiveTestsScreen(Screen):
    """Returns (what to do, test or None): "again" (all of them, or one), "details", "back" or "stopped"."""

    def __init__(self, title, source, run, open_failure=None):
        super().__init__()
        self.title, self.source, self.run = title, source, run
        self.open_failure = open_failure  # opens a failing test's file and returns a message for the screen
        self.shown = 0  # which failure is in view
        self.focus = None  # which button has the keyboard focus; until the arrows move it, the last one
        self.hover = -1
        self.mouse_mode = False
        self.message = ""
        self.keys_help = t("live.help_bar")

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
            if self.run.tool in CAN_RUN_ONE and self.run.finished:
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

    def leave(self):
        self.press("back" if self.run.finished else "stopped")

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
            self.leave()

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        self.mouse_mode = True
        zone = frame.zone_at(line, mouse.x)
        kind, value = zone if isinstance(zone, tuple) else (None, None)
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
        run, zones, room = self.run, {}, wide - cards.EDGES
        total, done = run.total(), run.done()
        count = f"{done}/{total} · {t('live.seconds', n=f'{run.elapsed():.0f}')}"
        groups = list(run.groups.values())
        name_room = min(NAME_ROOM, room // 3, max((width(g.name) for g in groups), default=8))
        body = [bar(done, total, room), ""]
        first_group = len(body)
        for group in groups:
            passed = f"{group.done() - group.failed()}/{group.count}"
            passed = style.red(passed) if group.failed() else style.gray(passed)
            name = pad(cut(group.name, name_room), name_room)
            body.append(
                f"{group_icon(group, not run.finished)} {name}  {dots(group, max(4, room - name_room - 14))}  {passed}"
            )
        if not groups:  # nothing yet, or a tool whose results Orbit cannot read
            body += [style.gray(cut(line, room)) for line in run.output[-8:]] or [style.gray(t("live.waiting"))]
        head = style.head(*ui.current().place[:1], t("live.title"))
        edge = {"active": not run.finished}
        header = [head.line(wide), *([""] if rows > 20 else []), cards.top(wide, self.title, count, **edge)]
        lines = [*header, *(cards.inside(row, wide, **edge) for row in body), cards.bottom(wide, **edge)]
        for n, group in enumerate(groups):
            if not group.failed():
                continue
            zones[("group", group.key)] = (len(header) + first_group + n, left, left + wide)
        first_footer = len(lines) - 1
        lines += self._result_card(wide)
        labels = self.labels()
        lit = self.hover if self.mouse_mode else self._focused(labels)
        boxes, places, helps = buttons.footer([label for _, label in labels], lit, wide)
        lines += [""] if rows > 20 else []
        for key, (row, start, end) in [*((("button", i), place) for i, place in enumerate(places)), *helps.items()]:
            zones[key] = (len(lines) + row, left + start, left + end)
        lines += boxes
        top = max(0, (rows - len(lines)) // 2)
        zones = {key: (row + top, a, b) for key, (row, a, b) in zones.items()}
        frame = Frame(
            [""] * top + [" " * left + line for line in lines],
            zones,
            header=0 if top else len(header),
            footer=len(lines) - first_footer,
            edge=left + wide - 1,
        )
        # While they run they are stopped with the button, and not by going to another place.
        return frame.with_way(head, top, left, wide) if run.finished else frame

    def _result_card(self, wide):
        """How it goes: the failure in view, or that there is none. As tall in every case, so nothing jumps."""
        failure, room = self.failure(), wide - cards.EDGES
        lines = self._result(room)
        lines += [""] * (RESULT_ROWS - len(lines))
        many = len(self.run.failures)
        count = style.gray(t("live.failure_of", n=self.shown + 1, total=many)) if many > 1 else ""
        return cards.card(lines, wide, t("live.results"), count, danger=failure is not None)

    def _result(self, room):
        run, failure, lines = self.run, self.failure(), []
        if failure:
            lines.append(cut(style.red(f"✘ {failure['group']} · {failure['description']}"), room))
            if failure["reason"]:
                lines.append("  " + style.yellow(cut(failure["reason"], room - 2)))
            if failure["file"]:
                lines.append("  " + style.gray(cut(f"{failure['file']}:{failure['line']}", room - 2)))
        elif not run.finished:
            lines.append(style.gray(t("live.going_well")))
        elif not run.cut_short():
            total = run.total()
            lines.append(
                style.yellow(t("live.none_ran")) if total == 0 else style.green("✓ " + (t("live.all_passed", n=total)))
            )
        if run.cut_short():
            lines.append(cut(style.red(t("live.cut_short", done=run.done(), total=run.total())), room))
        if self.message:
            lines.append(style.gray(cut(self.message, room)))
        return lines


def watch(process, title, run, open_failure=None, details=None):
    """Shows a running test program live. details: shows all that it wrote, and then the results are there again.
    Returns the screen's result and the run (with its output)."""
    source = programs.read_output(process)
    screen = LiveTestsScreen(title, source, run, open_failure)
    session = ui.current()
    if not session.full_screen:
        return _plain(source, run, title)
    try:
        result = session.run(screen)
        while result[0] == "details":
            details(run)
            screen.done = False
            result = session.run(screen)
    finally:
        source.closed = True
    if result[0] == "stopped":
        programs.stop(process)
    return result, run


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
                    f"  {'✘' if group.failed() else '✓'} {group.name}  {group.done() - group.failed()}/{group.count}"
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
