"""What is seen after starting a program in a terminal of its own: that it is open there, what it runs and how it goes.
One can go back at any moment: the program does not depend on
this screen, and the panel at the top of all of them (ui/dock.py) has it until it ends."""

from orbit import ui
from orbit.core import project as P
from orbit.i18n import t
from orbit.project import running
from orbit.project.own_terminal import Launched
from orbit.project.running import clock
from orbit.ui import buttons, cards, style
from orbit.ui.menu_look import block_of
from orbit.ui.screen import Frame, Screen
from orbit.ui.text import pad, split_rows_by_words, width

WIDEST = 88
LOOK_AGAIN = 0.25  # seconds between two looks at how it goes
MARKS = {
    "running": ("●", style.cyan),
    "well": ("✓", style.green),
    "badly": ("✘", style.red),
    "stopped": ("■", style.yellow),
    "closed": ("■", style.gray),
}
HOW = {
    "running": "run.is_running",
    "well": "run.is_well",
    "badly": "run.is_badly",
    "stopped": "run.is_stopped",
    "closed": "run.is_closed",
}
SAID = {
    "running": "run.goes_on",
    "well": "run.said_well",
    "badly": "run.said_badly",
    "stopped": "run.said_stopped",
    "closed": "run.said_closed",
}


class LaunchScreen(Screen):
    """Finishes with "again" to start it once more, or with None."""

    def __init__(self, launched, shown, folder, name=""):
        super().__init__()
        self.launched, self.shown, self.folder, self.name = launched, shown, str(folder), name
        self.state = launched.state()
        self.focus, self.hover = 0, None  # the button with the keyboard, and the one under the mouse
        self.keys_help = t("run.help_bar")

    def labels(self):
        """[(what it does, its name)] of the buttons."""
        running, stop, again = self.state == "running", t("console.stop_process"), t("run.again")
        other = "stop" if running else "again", buttons.steady(stop if running else again, stop, again)
        return [("back", t("common.back")), other]

    def press(self, action):
        if action == "stop":
            self.launched.stop()
            self.tick(self.now())
        else:
            self.finish("again" if action == "again" else None)

    def tick(self, now):
        before, self.state = (self.state, clock(self.launched.elapsed())), self.launched.state()
        moved, wake = self.marquee.tick(now)
        changed = before != (self.state, clock(self.launched.elapsed()))
        if self.state == "running":
            wake = min(wake or now + LOOK_AGAIN, now + LOOK_AGAIN)
        return moved or changed, wake

    def moves(self, key):
        return key.name in ("left", "right", "tab")

    def wakes(self, key):
        return self.mouse_mode and self.hover is None and (self.moves(key) or key.name == "enter")

    def lets_go(self):
        return True

    def on_key(self, key):
        super().on_key(key)
        if key.name in ("left", "right", "tab"):
            self.focus = 1 - self.focus
        elif key.name == "enter":
            self.press(self.labels()[self.focus][0])
        elif key.name == "esc":
            self.finish()
        elif key.is_char() and key.char.lower() == "t" and self.state == "running":
            self.press("stop")

    def on_mouse(self, mouse, line, frame):
        zone = frame.zone_at(line, mouse.x)
        self.hover = zone if isinstance(zone, int) else None
        if mouse.kind == "press" and self.hover is not None:
            self.press(self.labels()[self.hover][0])

    def _facts(self, room, first):
        """(rows, places of what does not fit): what runs, where, and how it goes. first: the row where they start."""
        mark, paint = MARKS[self.state]
        goes = paint(f"{mark} {t(HOW[self.state])}") + style.gray(f"  {clock(self.launched.elapsed())}")
        facts = [("run.command", self.shown), ("panel.folder", self.folder), ("run.state", goes)]
        names, rows, cuts = max(width(t(name)) for name, _ in facts) + 3, [], {}
        for number, (name, value) in enumerate(facts):
            drawn, was_cut = self.fitted(name, value, room - names)
            rows.append(style.gray(pad(f"{t(name)}:", names)) + drawn)
            if was_cut:
                cuts[name] = (first + number, 0, room)
        return rows, cuts

    def render(self, columns, rows):
        left, wide = block_of(columns, WIDEST)
        room, airy = wide - cards.EDGES - 2, [""] if rows > 18 else []
        head = style.head(*(ui.current().place or (self.name, t("main.option_start"))))
        said = split_rows_by_words(t(SAID[self.state]), room)
        body = [*airy, style.green("✓ " + t("run.opened_separate")), ""]
        facts, cuts = self._facts(room, len(body))
        body += [*facts, "", *map(style.gray, said), *airy]
        lit = self.hover if self.mouse_mode else self.focus
        boxes, places, zones = buttons.footer([name for _, name in self.labels()], -1 if lit is None else lit, wide)
        card = cards.card([" " + line for line in body], wide, t("main.option_start"), active=self.state == "running")
        lines = [head.line(wide), *airy, *card, *airy, *boxes]
        top = max(0, (rows - len(lines)) // 2)
        first = top + len(lines) - len(boxes)
        zones |= dict(enumerate(places))
        inside = top + 2 + len(airy)
        return Frame(
            [""] * top + [" " * left + line for line in lines],
            {key: (first + row, left + a, left + b) for key, (row, a, b) in zones.items()},
            cuts={key: (inside + row, left + 3 + a, left + 3 + b) for key, (row, a, b) in cuts.items()},
        ).with_way(head, top, left, wide)


def run(shown, command, folder, variables):
    """Runs a command in a terminal of its own. `shown`: how it is written."""
    if ui.current().full_screen:
        project = P.current
        _started(lambda: running.Program(project.folder_text, project.name, shown, command, folder, variables))
        return
    try:
        Launched(shown, command, folder, variables).forget()
        ui.say(style.green("✓ " + t("run.opened_separate")))
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))


def start_again(program):
    _started(program.again)
    ui.pause_if_unseen()


def _started(start):
    try:
        program = start()
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
        return
    look(program)


def look(program):
    """How it goes. Going back from here does not stop it: it is still in the panel of the top."""
    screen = LaunchScreen(program.launched, program.shown, program.how[1], program.name)
    if ui.run(screen) == "again":
        start_again(program)
    elif program.state() == "badly":
        running.forget(program)  # it was seen here: no need of a warning
