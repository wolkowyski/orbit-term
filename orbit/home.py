"""The first screen: the logo, every project with its state, how the marked one is, and what else can be done. The
states are read in the background, so the list appears at once. Typing filters it and Enter opens. How it is laid out in
each window is in home_look.py."""

import queue
import threading
import time
from pathlib import Path

from orbit import ui
from orbit.constants import env
from orbit.core import recents
from orbit.i18n import t
from orbit.ui import logo, style
from orbit.ui.screen import MOVES, Screen, closest
from orbit.ui.searchbox import SearchBox
from orbit.ui.text import fold

READERS = 4  # projects read at the same time
# What else can be done, under the title of its card.
GROUPS = (
    ("list.section_add", ("add", "scan", "clone")),
    ("list.section_list", ("search", "activity", "take_out")),
    ("common.menu_name", ("tools", "settings", "exit")),
)
OPTIONS = tuple(option for _, options in GROUPS for option in options)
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
                found.exists = Path(project["folder"]).is_dir()
            self.ready.put((project["folder"], found))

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


def read_again():
    """What was read is old: something changed all of them."""
    _read_at.clear()


def known(project):
    """The state of a project, if it was already read."""
    return _known.get(project["folder"])


def in_order(projects):
    """The favorites first, and then the ones opened last."""
    opened = recents.last_opened()
    return sorted(projects, key=lambda p: (not p["favorite"], -opened.get(p["folder"], 0), p["name"].casefold()))


class HomeScreen(Screen):
    """Finishes with (what to do, project or None): "open", "remove", "favorite" or one of OPTIONS."""

    direct = {"ctrl+k": "search", "ctrl+n": "add"}

    def __init__(self, projects, focus=None, notice=""):
        super().__init__()
        self.notice = notice  # how what was done before ended
        self.projects = in_order(projects)
        old = time.monotonic() - FRESH
        self.reader = Reader([p for p in self.projects if p is focus or _read_at.get(p["folder"], old) <= old])
        self.field = SearchBox(t("menu.type_here"))
        self.message = ""
        places = [i for i, p in enumerate(self.projects) if p is focus]
        self.focus = places[0] if places else 0  # position in the list
        self.option = None if projects else 0  # the option with the keyboard; None: it is in the list
        self.removing = False  # choosing a project takes it out of the list instead of opening it
        self.hover = None
        self.top, self.follow = 0, True  # first project in view, and whether the view goes after the marked one
        self.places = {}  # where each option was drawn, to go from one to the one beside it
        self.page = 10
        self.logo = logo.Clock(moves=not env("NO_SPLASH"))

    @property
    def keys_help(self):
        return t("list.help_bar_removing" if self.removing else "list.help_bar")

    # --- which projects and options are shown ---

    def query(self):
        """The word that is being searched: a number is not one."""
        typed = self.field.text.strip()
        return "" if typed.isdigit() else typed

    def shown(self):
        """[(number, project)] with what was typed: a word looks in the name, the technology and the branch."""
        everything = list(enumerate(self.projects, 1))
        words = fold(self.query()).split()
        return [(n, p) for n, p in everything if all(word in self._words(p) for word in words)]

    def options(self):
        """The positions of the options with what was typed in their names."""
        words = fold(self.query()).split()
        names = [fold(t(f"list.{option}")).split() for option in OPTIONS]
        return [i for i, name in enumerate(names) if all(any(n.startswith(w) for n in name) for w in words)]

    @staticmethod
    def _words(project):
        status = known(project)
        more = f"{status.stack.name if status.stack else ''} {status.branch}" if status else ""
        return fold(f"{project['name']} {more}")

    def current(self):
        shown = self.shown()
        if not shown:
            return None
        self.focus = max(0, min(self.focus, len(shown) - 1))
        return shown[self.focus][1]

    def _focused(self):
        """("project", position) or ("option", position): where the keyboard is."""
        return ("project", self.focus) if self.option is None else ("option", self.option)

    def lit(self):
        """What is marked: with the mouse what is under it, and with the keyboard where one is."""
        if self.mouse_mode:
            return self.hover or (None, None)
        return self._focused() if self.shown() or self.options() else (None, None)

    def aimed(self):
        """What Enter would choose of what is being typed, that is hardly marked, or None."""
        if not self.mouse_mode or not self.field.text.strip():
            return None
        if not self.query():
            return ("project", self.focus) if self.numbered() is not None else None
        return self._focused() if self.shown() or self.options() else None

    def numbered(self):
        """The position of the project that has the number that was typed, or None."""
        typed = self.field.text.strip()
        number = int(typed) - 1 if typed.isdigit() else -1
        return number if 0 <= number < len(self.projects) else None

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

    def typing(self):
        return self.field.lit()

    def lets_go(self):
        return not self.typing()

    def moves(self, key):
        return key.name in MOVES and not self.field.wants(key)

    def wakes(self, key):
        marked = self.lit() != (None, None) or self.aimed() is not None
        return not marked and (self.moves(key) or (key.name == "enter" and not self.field.text))

    def tick(self, now):
        changed = self.reader.collect()
        turned, next_turn = self.logo.tick(now)
        moved, next_move = self.marquee.tick(now)
        waits = [next_turn, next_move, now + 0.05 if self.reader.left else None]
        return changed or turned or moved, min((w for w in waits if w is not None), default=None)

    def on_key(self, key):
        self.message, self.notice, self.follow = "", "", True
        spec, project = key.spec(), self.current()
        if key.is_ctrl("c") and not self.field.selection():
            raise KeyboardInterrupt
        if spec in self.direct:
            self.pick(self.direct[spec])
        elif spec == "?" and not self.field.text:
            self.session.help(self.keys_help)
        elif spec == "f5":
            self.reader = Reader(self.projects)
        elif project and self.option is None and (spec == "ctrl+f" or (spec == "delete" and not self.field.text)):
            self.pick("favorite" if spec == "ctrl+f" else "remove", project)
        elif key.name == "enter":
            self._enter()
        elif key.name == "esc":
            if self.field.lit():
                self.field.set("")
                self.option = None if self.projects else 0
            else:
                self.removing = False
        elif self.field.wants(key) or key.is_ctrl("c"):
            self._type(self.field.key, key)
        elif key.name in ("tab", "left", "right"):
            self._sideways(key.name)
        elif key.name in ("up", "down", "pageup", "pagedown", "home", "end"):
            self._move(key.name)

    def on_paste(self, text):
        self._type(self.field.paste, text)

    def _type(self, change, what):
        """Something was typed: a number marks the project that has it, and a word the first project that has it or, if
        there is none, the option."""
        before = self.field.text
        change(what)
        if self.field.text == before:
            return
        found, options = self.numbered(), self.options()
        self.option = None if self.projects else 0
        if found is not None:
            self.focus = found
        elif self.query():
            self.focus = 0
            self.option = options[0] if options and not self.shown() else None

    def _move(self, name):
        """Up and down go along the list and on to the options, that are under it, and from them back to the list."""
        if self.field.text.isdigit():
            self.field.set("")
        last = len(self.shown()) - 1
        step = 1 if name == "down" else -1
        if name in ("pageup", "pagedown", "home", "end"):
            if last >= 0:
                jump = {"pageup": -self.page, "pagedown": self.page, "home": -last, "end": last}[name]
                self.option, self.focus = None, max(0, min(last, self.focus + jump))
        elif self.option is None and 0 <= self.focus + step <= last:
            self.focus += step
        else:
            here = self.places.get(self.option)
            found = closest(self.places, here, name) if here else None
            if found is not None:
                self.option = found
            elif here and last >= 0:
                self.option, self.focus = None, 0 if step > 0 else last
            else:  # from the list, or around the ends if there is none
                rows = [row for row, _, _ in self.places.values()] or [0]
                edge = min(rows) - 1 if step > 0 else max(rows) + 1
                start, end = here[1:] if here else (0, 1)
                self.option = closest(self.places, (edge, start, end), name)

    def _sideways(self, name):
        """Tab goes from the list to the options and back. The arrows go from an option to the one beside it."""
        if self.option is None:
            self.option = min(self.places, default=None)
        elif name != "tab":
            found = closest(self.places, self.places.get(self.option, (0, 0, 0)), name)
            self.option = self.option if found is None else found
        elif self.projects:
            self.option = None

    def _enter(self):
        typed, found = self.field.text.strip(), self.numbered()
        if typed.isdigit():
            self.field.set("")
        if found is not None:
            self._choose_project(self.projects[found])
        elif typed.isdigit():
            self.message = t("list.no_number", number=typed)
        elif self.option is not None:
            self._choose_option(self.option)
        elif self.current():
            self._choose_project(self.current())

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            self.scroll_to(self.top - mouse.wheel)
            return
        self.follow = False
        target = frame.zone_at(line, mouse.x)
        if self.field.takes(mouse, frame.zones["input"], target == "input"):
            return
        kind, value = target if isinstance(target, tuple) else (None, None)
        if kind == logo.ZONE:
            if mouse.kind == "press":
                self.logo.spin(self.now())
            kind = None
        self.hover = target if kind else None
        if kind == "project":
            self.focus, self.option = value, None
            if mouse.kind == "press":
                self._choose_project(self.current())
        elif kind == "option":
            self.option = value
            if mouse.kind == "press":
                self._choose_option(value)

    def scroll_to(self, top):
        self.top, self.follow = top, False  # the drawing keeps it inside the list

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
        say(f"  {style.cyan(str(number).rjust(3))}  {project['name']}   {style.gray(project['folder'])}")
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
