"""The unsaved changes: the files on one side and what changed in the marked one on the other. Files can be marked to
save only those in a commit, or to undo only those."""

from orbit import ui
from orbit.core import project as P
from orbit.git import changes, versions
from orbit.git.runner import text_lines
from orbit.i18n import t
from orbit.project.open_with import open_in_editor
from orbit.ui import buttons, style
from orbit.ui.split import SplitScreen, paint_diff
from orbit.ui.text import tail

LONGEST = 3000  # lines of a diff that are shown


class ChangesScreen(SplitScreen):
    """Returns ("commit" or "discard", [names]), ("edit", name) or None."""

    MARKS = {"new": ("+", "green"), "changed": ("~", "yellow"), "deleted": ("-", "red"), "conflict": ("!", "red")}
    keys = {" ": "mark", "a": "mark_all", "c": "commit", "enter": "commit", "d": "discard", "e": "edit"}
    list_part = 0.38

    def __init__(self, files, selected=0, marked=None):
        super().__init__(selected)
        self.files = files
        self.marked = {name for name, _ in files} if marked is None else marked
        self.crumbs, self.keys_help = (P.current.name, t("git.option_changes")), t("changes.help_bar")
        self.list_title = t("changes.files", n=len(files))

    def title_of(self, key):
        return key

    def options(self):
        count, total = len(self.marked), len(self.files)
        every, none = t("menu.mark_all"), t("menu.unmark_all")
        return [
            ("commit", buttons.steady(t("changes.commit", n=count), t("changes.commit", n=total))),
            ("mark_all", buttons.steady(none if count == total else every, every, none)),
            ("edit", t("live.open_in_editor")),
            ("discard", buttons.steady(t("changes.discard", n=count), t("changes.discard", n=total))),
        ]

    def rows(self):
        return [(self._line(name, kind, name), name) for name, kind in self.files]

    def short(self, key, room):
        """The end of a path is what tells it from the others."""
        return self._line(key, dict(self.files)[key], tail(key, room - 4))

    def _line(self, name, kind, shown):
        mark, color = self.MARKS[kind]
        box = style.cyan("■") if name in self.marked else style.gray("□")
        return f"{box} {style.color(color, mark)} {shown}"

    def detail(self, key, room):
        if dict(self.files)[key] == "new":
            try:
                raw = (P.folder() / key).read_bytes()
            except OSError as error:
                return [style.red(str(error))]
            if b"\0" in raw[:8000]:
                return [style.gray(t("changes.not_text"))]
            return [style.green("+" + line) for line in raw.decode("utf-8", "replace").splitlines()[:LONGEST]] or [
                style.gray(t("changes.empty"))
            ]
        lines = text_lines("diff", "HEAD", "--", f":(literal){key}")[:LONGEST]
        return [paint_diff(line) for line in lines if not line.startswith(("diff --git", "index "))] or [
            style.gray(t("changes.only_mode"))
        ]

    def act(self, action):
        name = self.current()
        if action == "mark":
            self.marked ^= {name}
            self.select(self.selected + 1)
        elif action == "mark_all":
            everything = {name for name, _ in self.files}
            self.marked = set() if self.marked == everything else everything
        elif action == "edit":
            self.finish(("edit", name))
        elif self.marked:
            self.finish((action, [name for name, _ in self.files if name in self.marked]))
        else:
            self.message = style.yellow(t("menu.nothing_marked"))


def show():
    selected, marked = 0, None
    while True:
        files = changes.read()
        if not files:
            ui.say(style.green("✓ " + t("git.same_as_last_commit")))
            return
        if not ui.current().full_screen:
            ui.view([f"  {ChangesScreen.MARKS[kind][0]} {name}" for name, kind in files])
            return
        names = {name for name, _ in files}
        screen = ChangesScreen(files, selected, None if marked is None else marked & names)
        screen.message = ui.current().take_notice()
        result = ui.current().run(screen)
        if result is None:
            return
        action, value = result
        selected, marked = screen.selected, set(screen.marked)
        ui.clear()
        if action == "commit":
            versions.commit_files(value, everything=len(value) == len(files))
            marked = None
        elif action == "discard":
            changes.discard_files(value, dict(files))
        else:
            open_in_editor(P.folder() / value)
        ui.pause_if_unseen()
        ui.clear()
