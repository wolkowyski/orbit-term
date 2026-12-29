"""The project's files: going through the folders with a look at the marked file, or finding any of them by typing a
few letters of its path. Enter opens it in the editor."""

from orbit import stacks, ui
from orbit.core import project as P
from orbit.git import changes
from orbit.i18n import t
from orbit.project import code, highlight
from orbit.project.clean import written
from orbit.project.open_with import open_in_editor
from orbit.ui import clip, logo, style
from orbit.ui.searchbox import SearchBox
from orbit.ui.split import SplitScreen
from orbit.ui.text import fold, tail

MOST_SHOWN = 300
PREVIEW = 400  # lines of a file that are shown


def score(query, name):
    """How well a path fits what was typed (lower is better), or None: every letter, in order, wherever it is. Letters
    together, and in the name rather than in the folders, fit better."""
    at, total, last = -1, 0, None
    for letter in query:
        at = name.find(letter, at + 1)
        if at < 0:
            return None
        total += 0 if last is not None and at == last + 1 else 3
        last = at
    base = name.rfind("/") + 1
    if query in name[base:]:
        total -= 10 + (5 if name.startswith(query, base) else 0)
    return total, len(name)


class FilesScreen(SplitScreen):
    """Returns ("edit", name of a file) or None. Folders are opened here."""

    keys = {"enter": "open"}
    list_part = 0.4

    def __init__(self, names, folder="", selected=0):
        super().__init__(selected)
        self.names, self.folder = names, folder
        self.field = SearchBox(t("files.type"))
        self.changed = {name for name, _ in changes.read()}
        self.crumbs = (P.current.name, t("code.option_files"))
        self.right, self.keys_help = style.gray(t("changes.files", n=len(names))), t("files.help_bar")

    def under(self, wide):
        return self.field.draw(wide)

    def title_of(self, key):
        return key

    def rows(self):
        self.list_title = f"./{self.folder}" if not self.field.text else t("files.found")
        if self.field.text.strip():
            query = fold(self.field.text).replace(" ", "")
            found = [(fits, name) for name in self.names if (fits := score(query, fold(name)))]
            return [(self._line(name, name), name) for _, name in sorted(found)[:MOST_SHOWN]]
        folders, files = set(), []
        for name in self.names:
            if name.startswith(self.folder):
                first, inside, _ = name[len(self.folder) :].partition("/")
                if inside:
                    folders.add(first)
                elif first:
                    files.append(first)
        rows = [(style.cyan(".."), "..")] if self.folder else []
        rows += [(style.cyan(f"{name}/"), f"{self.folder}{name}/") for name in sorted(folders, key=str.casefold)]
        return rows + [
            (self._line(name, self.folder + name), self.folder + name) for name in sorted(files, key=str.casefold)
        ]

    def _line(self, shown, name):
        return shown + (style.yellow(" ●") if name in self.changed else "")

    def short(self, key, room):
        """The end of a path is what tells it from the others."""
        return self._line(tail(key, room - 2), key) if self.field.text.strip() else None

    def detail(self, key, room):
        if key == "..":
            return []
        if key.endswith("/"):
            inside = [name for name in self.names if name.startswith(key)]
            kinds = {}
            for name in inside:
                language = stacks.language_of(name.rpartition("/")[2]) or t("files.others")
                kinds[language] = kinds.get(language, 0) + 1
            return code.bars(sorted(kinds.items(), key=lambda k: -k[1])[:8], min(room, 60))
        lines = code.read_lines(key)
        try:
            size = written((P.folder() / key).stat().st_size)
        except OSError:
            return [style.gray(t("files.gone"))]
        top = [style.gray(f"{size} · {t('files.lines', n=len(lines))}" if lines else size), ""]
        digits = len(str(min(PREVIEW, len(lines))))
        shown = highlight.painted([line.expandtabs(4) for line in lines[:PREVIEW]], key)
        return top + [style.gray(str(n).rjust(digits)) + "  " + line for n, line in enumerate(shown, 1)]

    def empty(self, room, tall):
        return logo.lost(tall, room, (t("menu.nothing_with", query=self.field.text.strip()), t("menu.esc_clears")))

    # --- keys: what is typed looks for a file ---

    def typing(self):
        return self.field.lit()

    def lets_go(self):
        return not self.typing()

    def moves(self, key):
        return super().moves(key) and not self.field.wants(key)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel" or not self.field.takes(
            mouse, frame.zones["input"], frame.zone_at(line, mouse.x) == "input"
        ):
            super().on_mouse(mouse, line, frame)

    def on_key(self, key):
        spec, name = key.spec(), self.current()
        if spec == "enter" or (spec == "right" and name and name.endswith("/")):
            self.act("open")
        elif spec == "ctrl+y" and name:
            self.message = clip.copy(str(P.folder() / name))
        elif spec in ("left", "backspace") and not self.field.text:
            if self.folder:
                self._go("..")
        elif spec == "esc" and self.field.lit():
            self.field.set("")
            self.selected = 0
        elif self.field.wants(key):
            self._type(self.field.key, key)
        else:
            super().on_key(key)

    def on_paste(self, text):
        self._type(self.field.paste, text)

    def _type(self, change, what):
        before = self.field.text
        change(what)
        if self.field.text != before:
            self.selected = self.list_left = 0
            self._from_the_beginning()

    def act(self, action):
        name = self.current()
        if name is None:
            return
        if name == ".." or name.endswith("/"):
            self._go(name)
        else:
            self.finish(("edit", name))

    def _go(self, name):
        came_from = self.folder
        self.folder = self.folder.rstrip("/").rpartition("/")[0] if name == ".." else name
        self.folder += "/" if self.folder and not self.folder.endswith("/") else ""
        keys = [key for _, key in self.rows()]
        self.selected = keys.index(came_from) if came_from in keys else min(1, len(keys) - 1) if self.folder else 0
        self.top = self.list_left = 0
        self._from_the_beginning()


def show():
    names = code.files()
    if not names:
        ui.say(t("files.none"))
        return
    if not ui.current().full_screen:
        ui.view(names)
        return
    folder, selected, typed = "", 0, ""
    while True:
        screen = FilesScreen(names, folder, selected)
        screen.field.set(typed)
        screen.message = ui.current().take_notice()
        result = ui.current().run(screen)
        if result is None:
            return
        folder, selected, typed = screen.folder, screen.selected, screen.field.text
        ui.clear()
        open_in_editor(P.folder() / result[1])
        ui.pause_if_unseen()
        ui.clear()
