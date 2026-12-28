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
from orbit.ui.screen import Screen, closest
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
        self.hover, self.mouse_mode = None, False
        self.top, self.follow = 0, True  # first project in view, and whether the view goes after the marked one
        self.places = {}  # where each option was drawn, to go from one to the one beside it
        self.page = 10
        self.logo = logo.Clock(moves=not env("NO_SPLASH"))

    @property
    def keys_help(self):
        return t("list.help_bar_removing" if self.removing else "list.help_bar")

    # --- which projects are shown ---

    def shown(self):
        """[(number, project)] with what was typed: a word looks in the name, the technology and the branch. All of them
        if it is the name of an option."""
        typed = self.field.text.strip()
        everything = list(enumerate(self.projects, 1))
        if not typed or typed.isdigit():
            return everything
        words = fold(typed).split()
        found = [(n, p) for n, p in everything if all(word in self._words(p) for word in words)]
        return found if found or self.named() is None else everything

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

    def lit(self):
        """("project", position) or ("option", position): what is marked, with the mouse or with the keyboard. With the
        mouse, only what is under it. A number that nothing has marks nothing."""
        if self.mouse_mode:
            return self.hover or (None, None)
        if self.field.text.strip().isdigit() and self.numbered() is None:
            return None, None
        return ("project", self.focus) if self.option is None else ("option", self.option)

    def numbered(self):
        """The position of the project that has the number that was typed, or None."""
        typed = self.field.text.strip()
        number = int(typed) - 1 if typed.isdigit() else -1
        return number if 0 <= number < len(self.projects) else None

    def named(self):
        """The position of the option with what was typed in its name, or None."""
        words = fold(self.field.text).split()
        names = [fold(t(f"list.{option}")).split() for option in OPTIONS]
        found = (i for i, name in enumerate(names) if all(any(n.startswith(w) for n in name) for w in words))
        return next(found, None) if words else None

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
        turned, next_turn = self.logo.tick(now)
        moved, next_move = self.marquee.tick(now)
        waits = [next_turn, next_move, now + 0.05 if self.reader.left else None]
        return changed or turned or moved, min((w for w in waits if w is not None), default=None)

    def on_key(self, key):
        self.mouse_mode, self.message, self.notice, self.follow = False, "", "", True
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
            self.option, self.removing = None if self.projects else 0, False
            self.field.set("")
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
        self.option = None if self.projects else 0
        found = self.numbered()
        if found is not None:
            self.focus = found
        elif self.field.text.strip() and not self.field.text.isdigit():
            shown = self.shown()
            if len(shown) == len(self.projects) and self.named() is not None:
                self.option = self.named()
            else:
                self.focus = 0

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
            self.option = 0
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
        self.mouse_mode, self.follow = True, False
        target = frame.zone_at(line, mouse.x)
        if self.field.takes(mouse, frame.zones["input"], target == "input"):
            return
        kind, value = target if isinstance(target, tuple) else (None, None)
        if kind == logo.ZONE:
            if mouse.kind == "press":
                self.logo.spin(self.now())
            kind = None
        self.hover = target if kind else None
        if self.projects and kind is None:  # it left the options: the keyboard goes on from the project in view
            self.option = None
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
