"""The first screen: every project with its state, read in the background so that the list appears at once. Typing
filters, Enter opens; what can be done with the list itself is in the buttons at the bottom."""

import datetime
import queue
import threading
import time
from pathlib import Path

from orbit import ui
from orbit.core import recents
from orbit.i18n import t
from orbit.ui import buttons, style
from orbit.ui.marquee import fit
from orbit.ui.menu_screen import PROMPT
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.text import clip, cut, fold, pad, strip_ansi, width
from orbit.ui.textfield import TextField

WIDEST = 118
READERS = 4  # projects read at the same time
BUTTONS = ("add", "scan", "clone", "activity", "settings", "exit")
SPARK = "▁▂▃▄▅▆▇"  # without the full block: it would touch the row above

FRESH = 20  # seconds during which a state is not read again

_known = {}  # {folder: Status} read so far, so coming back to the list shows it at once
_read_at = {}  # {folder: when}


class Reader:
    """Reads the state of the projects in a few threads, the first of the list first."""

    def __init__(self, projects):
        self.waiting, self.ready = queue.SimpleQueue(), queue.SimpleQueue()
        self.left = len(projects)
        for project in projects:
            self.waiting.put(project)
        for _ in range(min(READERS, len(projects))):
            threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        from orbit.project import status

        while True:
            try:
                project = self.waiting.get_nowait()
            except queue.Empty:
                return
            try:
                found = status.read(project)
            except Exception:  # noqa: BLE001 - one odd project must not leave the others without their state
                found = status.Status()
                found.exists = Path(project["carpeta"]).is_dir()
            self.ready.put((project["carpeta"], found))

    def stop(self):
        while not self.waiting.empty():
            try:
                self.waiting.get_nowait()
            except queue.Empty:
                break

    def collect(self):
        """Takes what is ready. True if there was something."""
        before = self.left
        while not self.ready.empty():
            folder, found = self.ready.get()
            _known[folder], _read_at[folder] = found, time.monotonic()
            self.left -= 1
        return self.left != before


def in_order(projects):
    """The favorites first, and then the ones opened last."""
    opened = recents.last_opened()
    return sorted(projects, key=lambda p: (not p["favorito"], -opened.get(p["carpeta"], 0), p["nombre"].casefold()))


def spark(activity, today=None):
    """One bar per week, as tall as the week's commits compared with the busiest one."""
    from orbit.project.status import ACTIVITY_WEEKS, first_day

    start, totals = first_day(today or datetime.date.today()), [0] * ACTIVITY_WEEKS
    for day, commits in activity.items():
        week = (day - start).days // 7
        if 0 <= week < ACTIVITY_WEEKS:
            totals[week] += commits
    top = max(totals) or 1
    heights = [max(1, round(n / top * (len(SPARK) - 1))) if n else 0 for n in totals]
    return "".join(style.green(SPARK[h]) if h else style.gray(SPARK[0]) for h in heights)


class HomeScreen(Screen):
    """Finishes with (what to do, project or None): "open", "remove", "favorite", "search" or one of BUTTONS."""

    def __init__(self, projects, focus=None):
        super().__init__()
        self.projects = in_order(projects)
        old = time.monotonic() - FRESH
        self.reader = Reader([p for p in self.projects if p is focus or _read_at.get(p["carpeta"], old) <= old])
        self.field = TextField(max_length=40)
        self.message = ""
        places = [i for i, p in enumerate(self.projects) if p is focus]
        self.focus = places[0] if places else 0  # position in the list
        self.button = None if projects else 0  # the button with the keyboard focus, if any
        self.hover, self.mouse_mode = None, False
        self.session = None
        self._cut = False

    # --- which projects are shown ---

    def shown(self):
        """[(number, project)] with what was typed: a word looks in the name, the technology and the branch."""
        typed = self.field.text.strip()
        everything = list(enumerate(self.projects, 1))
        if not typed or typed.isdigit():
            return everything
        words = fold(typed).split()
        return [(n, p) for n, p in everything if all(word in self._words(p) for word in words)]

    @staticmethod
    def _words(project):
        status = _known.get(project["carpeta"])
        more = f"{status.stack.name if status.stack else ''} {status.branch}" if status else ""
        return fold(f"{project['nombre']} {more}")

    def current(self):
        shown = self.shown()
        if not shown:
            return None
        self.focus = max(0, min(self.focus, len(shown) - 1))
        return shown[self.focus][1]

    def pick(self, what, project=None):
        self.reader.stop()
        self.finish((what, project))

    # --- keys and mouse ---

    def tick(self, now):
        changed = self.reader.collect()
        moved, wake = self.marquee.tick(now)
        if self.reader.left:
            wake = min(wake, now + 0.05) if wake is not None else now + 0.05
        return changed or moved, wake

    def on_key(self, key):
        self.mouse_mode, self.message = False, ""
        spec, project = key.spec(), self.current()
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        if spec == "ctrl+k":
            self.pick("search")
        elif spec == "f1" or (spec == "?" and not self.field.text):
            self.session.help()
        elif spec == "f5":
            self.reader = Reader(self.projects)
        elif spec == "ctrl+n":
            self.pick("add")
        elif project and self.button is None and (spec == "ctrl+f" or (spec == "delete" and not self.field.text)):
            self.pick("favorite" if spec == "ctrl+f" else "remove", project)
        elif key.name in ("tab", "left", "right"):
            self._move_button(-1 if key.name == "left" or key.shift else 1, key.name == "tab")
        elif key.name in ("up", "down", "pageup", "pagedown", "home", "end"):
            self._move(key.name)
        elif key.name == "enter":
            self._enter()
        elif key.name == "esc":
            self.button = None if self.projects else 0
            self.field.set("")
        else:
            self.button = None if self.projects else 0
            self.field.key(key)
            if self.field.text and not self.field.text.isdigit():
                self.focus = 0

    def _move(self, name):
        last = len(self.shown()) - 1
        if self.field.text.isdigit():
            self.field.set("")
        if last < 0:
            return
        self.button = None
        if name in ("up", "down"):
            self.focus = (self.focus + (1 if name == "down" else -1)) % (last + 1)
        else:
            step = {"pageup": -10, "pagedown": 10, "home": -last, "end": last}[name]
            self.focus = max(0, min(last, self.focus + step))

    def _move_button(self, step, switch):
        if self.button is None:
            self.button = 0 if step > 0 else len(BUTTONS) - 1
        elif switch and self.projects:
            self.button = None
        else:
            self.button = (self.button + step) % len(BUTTONS)

    def _enter(self):
        typed = self.field.text.strip()
        if self.button is not None:
            self.pick(BUTTONS[self.button])
        elif typed.isdigit():
            self.field.set("")
            if 1 <= int(typed) <= len(self.projects):
                self.pick("open", self.projects[int(typed) - 1])
            else:
                self.message = t("common.invalid_option")
        elif self.current():
            self.pick("open", self.current())

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        self.mouse_mode = True
        self.hover = hit(frame.zones, line, mouse.x)
        kind, value = self.hover or (None, None)
        self.marquee.point(value if kind == "project" and self._cut else None, self.now())
        if kind == "project":
            self.focus, self.button = value, None
            if mouse.kind == "press":
                self.pick("open", self.current())
        elif kind == "button" and mouse.kind == "press":
            self.pick(BUTTONS[value])

    # --- drawing ---

    def _columns(self, wide, shown):
        """Widths of the columns that fit: (name, technology, branch, state, when, activity)."""
        name = max([12, *(width(p["nombre"]) for _, p in shown)]) if shown else 12
        states = [s for _, p in shown if (s := _known.get(p["carpeta"]))]
        branch = min(20, max([6, *(width(s.branch) for s in states)]))
        optional = [("activity", 12), ("tech", 10), ("branch", branch), ("when", 12)]
        room = wide - 8 - 18 - min(name, 28)
        fits = {}
        for key, size in sorted(optional, key=lambda c: ("when", "tech", "branch", "activity").index(c[0])):
            if room >= size + 2:
                fits[key] = size
                room -= size + 2
        return min(name + 2, 28 + max(0, room)), fits

    def _row(self, number, project, name_room, fits, chosen):
        status = _known.get(project["carpeta"])
        star = "★" if project["favorito"] else " "
        cells = [f"{number:>3}  ", pad(cut(project["nombre"], name_room), name_room) + "  "]
        if status is None:
            cells.append(style.gray("…"))
        elif not status.exists:
            cells.append(style.red(t("list.missing")))
        else:
            if "tech" in fits:
                tech = status.stack
                cells.append(style.color(tech.color, pad(cut(tech.name, 10), 10)) if tech else " " * 10)
                cells.append("  ")
            if "branch" in fits:
                cells.append(style.gray(pad(cut(status.branch, fits["branch"]), fits["branch"])) + "  ")
            cells.append(pad(self._state(status), 18))
            if "when" in fits:
                from orbit.project.status import ago

                when = ago(status.commit_time) if status.commit_time else ""
                cells.append("  " + style.gray(pad(cut(when, 12), 12)))
            if "activity" in fits:
                cells.append("  " + (spark(status.activity) if status.has_git else ""))
        line = "".join(cells)
        if not chosen:
            return style.yellow(star) + style.gray(line[:5]) + line[5:]
        return style.HIGHLIGHT + star + strip_ansi(line) if style.enabled() else ">" + line

    @staticmethod
    def _state(status):
        if not status.has_git:
            return style.gray(t("main.no_git"))
        parts = [style.yellow(f"● {status.changes}")] if status.changes else []
        parts += [style.cyan(f"↑{status.ahead}")] if status.ahead else []
        parts += [style.red(f"↓{status.behind}")] if status.behind else []
        if status.tests and not status.tests[0]:
            parts.append(style.red("✘ tests"))
        return "  ".join(parts) or style.green("✔")

    def _totals(self):
        states = [s for p in self.projects if (s := _known.get(p["carpeta"])) and s.exists]
        parts = [t("list.projects", n=len(self.projects))]
        for key, n in (
            ("list.with_changes", sum(1 for s in states if s.changes)),
            ("list.to_upload", sum(1 for s in states if s.ahead)),
        ):
            if n:
                parts.append(t(key, n=n))
        return style.gray(" · ".join(parts)) if self.projects else ""

    def _detail(self, project, room):
        """Under the list: where the marked project is and its last commit."""
        if project is None:
            return style.red(t("menu.no_matches", query=self.field.text)) if self.projects else ""
        status = _known.get(project["carpeta"])
        text = style.gray(project["carpeta"])
        if status and status.subject:
            text += style.gray("  ·  ") + status.subject
        drawn, self._cut = fit(text, room, self.marquee.step_for(self.focus) if self.mouse_mode else None)
        return drawn

    def render(self, columns, rows):
        usable = max(20, columns - 1)
        wide = min(WIDEST, usable - 2) if usable > 40 else usable
        left = (usable - wide) // 2
        margin, shown, current = " " * left, self.shown(), self.current()
        lines = [margin + line for line in style.head(right=self._totals())(wide)]
        header, zones, focus = len(lines), {}, None
        name_room, fits = self._columns(wide, shown)
        for position, (number, project) in enumerate(shown):
            chosen = position == self.focus and self.button is None
            row = self._row(number, project, name_room, fits, chosen)
            if chosen and style.enabled():
                row = pad(clip(row, wide), wide) + style.RESET
                focus = len(lines)
            zones[("project", position)] = (len(lines), left, left + wide)
            lines.append(margin + clip(row, wide))
        if not self.projects:
            lines += [
                margin + line for line in (style.title(t("list.welcome")), "", t("list.welcome_1"), t("list.welcome_2"))
            ]
        first_footer = len(lines)
        lines += ["", margin + (style.red(self.message) if self.message else self._detail(current, wide)), ""]
        lit = (
            self.hover[1]
            if self.mouse_mode and self.hover and self.hover[0] == "button"
            else self.button
            if self.button is not None and not self.mouse_mode
            else -1
        )
        labels = [t(f"list.{key}") for key in BUTTONS]
        boxes, places = buttons.draw(labels, lit, wide)
        for i, (row, start, end) in enumerate(places):
            zones[("button", i)] = (len(lines) + row, left + start, left + end)
        lines += [*(margin + line for line in boxes), ""]
        drawn, column = self.field.render(max(4, wide - len(PROMPT)), boxed=False)
        cursor = (len(lines), left + len(PROMPT) + column)
        hint = "" if self.field.text else style.gray(t("menu.type_here"))
        lines.append(margin + style.cyan(PROMPT) + drawn + cut(hint, wide - len(PROMPT)))
        lines.append(margin + clip(style.keys(t("list.help_bar")), wide))
        top = 1 if len(lines) < rows else 0
        lines = [""] * top + lines
        zones = {k: (r + top, a, b) for k, (r, a, b) in zones.items()}
        return Frame(
            lines,
            zones,
            cursor=(cursor[0] + top, cursor[1]),
            focus=None if focus is None else focus + top,
            header=header if not top else 0,
            footer=len(lines) - top - first_footer,
        )


def plain_home(screen):
    """The same list without a full screen: a number opens a project and a letter does the rest."""
    say, ask = ui.current()._print, ui.current()._input
    letters = dict(zip("nbgact", BUTTONS, strict=False), q="exit")
    for number, project in enumerate(screen.projects, 1):
        say(f"  {style.cyan(str(number).rjust(3))}  {project['nombre']}   {style.gray(project['carpeta'])}")
    for letter, what in letters.items():
        if what != "exit" or letter == "q":
            say(f"  {style.cyan(letter.rjust(3))}  {t(f'list.{what}')}")
    while True:
        answer = ask(t("common.choose_option")).strip().lower()
        if answer in letters:
            return letters[answer], None
        if answer.isdigit() and 1 <= int(answer) <= len(screen.projects):
            return "open", screen.projects[int(answer) - 1]
        if answer:
            say(style.red(t("common.invalid_option")))
