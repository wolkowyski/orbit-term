"""The first screen: the logo, every project with its state, and what else can be done, numbered one after the other.
The states are read in the background, so the list appears at once. Typing filters it and Enter opens. How it is laid
out in each window is in home_look.py."""

import datetime
import queue
import threading
import time
from pathlib import Path

from orbit import ui
from orbit.constants import env
from orbit.core import preferences, recents
from orbit.i18n import t
from orbit.ui import logo, style
from orbit.ui.screen import Screen, hit
from orbit.ui.text import fold
from orbit.ui.textfield import TextField

READERS = 4  # projects read at the same time
OPTIONS = ("add", "scan", "clone", "search", "activity", "tools", "settings", "take_out", "exit")
LOGO_RESTS = 120  # seconds without a key after which the logo stops moving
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


def known(project):
    """The state of a project, if it was already read."""
    return _known.get(project["carpeta"])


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
    """Finishes with (what to do, project or None): "open", "remove", "favorite" or one of OPTIONS."""

    def __init__(self, projects, focus=None):
        super().__init__()
        self.projects = in_order(projects)
        old = time.monotonic() - FRESH
        self.reader = Reader([p for p in self.projects if p is focus or _read_at.get(p["carpeta"], old) <= old])
        self.field = TextField(max_length=40)
        self.message = ""
        places = [i for i, p in enumerate(self.projects) if p is focus]
        self.focus = places[0] if places else 0  # position in the list
        self.option = None if projects else 0  # the option with the keyboard; None: it is in the list
        self.removing = False  # choosing a project takes it out of the list instead of opening it
        self.hover, self.mouse_mode = None, False
        self.session = None
        self.top, self.follow = 0, True  # first project in view, and whether the view goes after the marked one
        self.grid = 1  # options in each row, as they were last drawn; 1 is a column beside the list
        self.page = 10
        self.sliding = False  # the folder of the marked project does not fit
        self.logo_moves = preferences.get("logo_animado") and not env("NO_SPLASH")
        self._last_key = self._logo_step = None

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
        status = known(project)
        more = f"{status.stack.name if status.stack else ''} {status.branch}" if status else ""
        return fold(f"{project['nombre']} {more}")

    def current(self):
        shown = self.shown()
        if not shown:
            return None
        self.focus = max(0, min(self.focus, len(shown) - 1))
        return shown[self.focus][1]

    def lit(self):
        """("project", position) or ("option", position): what is marked, with the mouse or with the keyboard."""
        if self.mouse_mode and self.hover:
            return self.hover
        return ("project", self.focus) if self.option is None else ("option", self.option)

    def pick(self, what, project=None):
        self.reader.stop()
        self.finish((what, project))

    def _choose_project(self, project):
        self.pick("remove" if self.removing else "open", project)

    def _choose_option(self, position):
        if OPTIONS[position] != "take_out":
            self.pick(OPTIONS[position])
        elif self.projects:
            self.removing, self.option = not self.removing, None

    # --- keys and mouse ---

    def tick(self, now):
        changed = self.reader.collect()
        moved, wake = self.marquee.tick(now)
        waits = [wake, now + 0.05 if self.reader.left else None]
        if self._last_key is None:
            self._last_key = now
        if self.logo_moves and now - self._last_key < LOGO_RESTS:
            step = logo.next_step(now)
            moved = moved or step != self._logo_step
            self._logo_step = step
            waits.append(step)
        return changed or moved, min((w for w in waits if w is not None), default=None)

    def on_key(self, key):
        self.mouse_mode, self.message, self.follow, self._last_key = False, "", True, None
        spec, project = key.spec(), self.current()
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        direct = {"ctrl+k": "search", "ctrl+n": "add"}
        if spec in direct:
            self.pick(direct[spec])
        elif spec == "f1" or (spec == "?" and not self.field.text):
            self.session.help()
        elif spec == "f5":
            self.reader = Reader(self.projects)
        elif project and self.option is None and (spec == "ctrl+f" or (spec == "delete" and not self.field.text)):
            self.pick("favorite" if spec == "ctrl+f" else "remove", project)
        elif key.name in ("tab", "left", "right"):
            self._sideways(key.name)
        elif key.name in ("up", "down", "pageup", "pagedown", "home", "end"):
            self._move(key.name)
        elif key.name == "enter":
            self._enter()
        elif key.name == "esc":
            self.option, self.removing = None if self.projects else 0, False
            self.field.set("")
        else:
            self.option = None if self.projects else 0
            self.field.key(key)
            if self.field.text and not self.field.text.isdigit():
                self.focus = 0

    def _move(self, name):
        """Up and down go around the list, or around the options. With the options under the list, one goes on from the
        end of the other."""
        if self.field.text.isdigit():
            self.field.set("")
        last = len(self.shown()) - 1
        step = 1 if name == "down" else -1
        if name in ("pageup", "pagedown", "home", "end"):
            if last >= 0:
                jump = {"pageup": -self.page, "pagedown": self.page, "home": -last, "end": last}[name]
                self.option, self.focus = None, max(0, min(last, self.focus + jump))
        elif self.option is None:
            if self.grid > 1 and not 0 <= self.focus + step <= last:
                self.option = 0 if step > 0 else (len(OPTIONS) - 1) // self.grid * self.grid
            else:
                self.focus = (self.focus + step) % (last + 1)
        else:
            target = self.option + step * self.grid
            if 0 <= target < len(OPTIONS):
                self.option = target
            elif self.grid > 1 and last >= 0:
                self.option, self.focus = None, 0 if step > 0 else last
            else:
                self.option = target % len(OPTIONS)

    def _sideways(self, name):
        """Tab goes from the list to the options and back. The arrows do too when they are side by side, and go along
        a row of options when they are under the list."""
        step = -1 if name == "left" else 1
        if self.option is None:
            self.option = 0
        elif name != "tab" and self.grid > 1:
            self.option = (self.option + step) % len(OPTIONS)
        elif self.projects:
            self.option = None

    def _enter(self):
        typed = self.field.text.strip()
        if typed.isdigit():
            self.field.set("")
            number = int(typed) - 1
            if 0 <= number < len(self.projects):
                self._choose_project(self.projects[number])
            elif 0 <= number - len(self.projects) < len(OPTIONS):
                self._choose_option(number - len(self.projects))
            else:
                self.message = t("common.invalid_option")
        elif self.option is not None:
            self._choose_option(self.option)
        elif self.current():
            self._choose_project(self.current())

    def on_mouse(self, mouse, line, frame):
        self._last_key = None
        if mouse.kind == "wheel":
            self.top, self.follow = self.top - mouse.wheel, False  # the drawing keeps it inside the list
            return
        self.mouse_mode, self.follow = True, False
        self.hover = hit(frame.zones, line, mouse.x)
        kind, value = self.hover or (None, None)
        self.marquee.point(value if kind == "project" and self.sliding else None, self.now())
        if kind == "project":
            self.focus, self.option = value, None
            if mouse.kind == "press":
                self._choose_project(self.current())
        elif kind == "option":
            self.option = value
            if mouse.kind == "press":
                self._choose_option(value)

    def render(self, columns, rows):
        from orbit.home_look import draw

        return draw(self, columns, rows)


def plain_home(screen):
    """The same list without a full screen: a number opens a project and a letter does the rest."""
    say, ask = ui.current()._print, ui.current()._input
    letters = {
        "n": "add",
        "b": "scan",
        "g": "clone",
        "a": "activity",
        "h": "tools",
        "c": "settings",
        "r": "take_out",
        "q": "exit",
    }
    for number, project in enumerate(screen.projects, 1):
        say(f"  {style.cyan(str(number).rjust(3))}  {project['nombre']}   {style.gray(project['carpeta'])}")
    for letter, what in letters.items():
        say(f"  {style.cyan(letter.rjust(3))}  {t(f'list.{what}')}")

    def project_of(answer):
        found = answer.isdigit() and 1 <= int(answer) <= len(screen.projects)
        return screen.projects[int(answer) - 1] if found else None

    while True:
        answer = ask(t("common.choose_option")).strip().lower()
        if letters.get(answer) == "take_out":
            project = project_of(ask(t("list.plain_remove_question")).strip())
            if project:
                return "remove", project
        elif answer in letters:
            return letters[answer], None
        elif project_of(answer):
            return "open", project_of(answer)
        elif answer:
            say(style.red(t("common.invalid_option")))
