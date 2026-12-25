"""The screen of what is left to do in the project."""

import time

from orbit import ui
from orbit.core import notes as N
from orbit.core import project as P
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import Entry, MenuScreen, back, item, section


class NotesScreen(MenuScreen):
    """The Delete key takes out the marked note."""

    def finish(self, value=None):
        if value == "@delete":
            focused = self.focused() or ""
            if not focused.startswith("#"):
                return
            value += focused
        super().finish(value)


def notes_menu():
    focus = "+"
    while True:
        ui.clear()
        notes = N.all_of(P.current.folder_text)
        rows = [item("+", t("notes.add"))]
        for done, title in ((False, "notes.pending"), (True, "notes.done")):
            some = [(i, n) for i, n in enumerate(notes) if bool(n.get("hecho")) == done]
            if some:
                rows.append(section(t(title)))
                rows += [Entry(key=f"#{i}", number="■" if done else "□", label=n["texto"], gray=done) for i, n in some]
        if any(n.get("hecho") for n in notes):
            rows.append(item("-", t("notes.clear_done")))
        rows.append(back(t("main.back_to_project")))
        choice = ui.menu(
            rows,
            header=[style.head(P.current.name, t("main.option_notes"))],
            focus=focus,
            help_bar=t("notes.help_bar"),
            shortcuts={"delete": "@delete"},
            screen_class=NotesScreen,
        )
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice == "+":
            text = ui.ask_text(t("notes.add"), t("notes.field"))
            if text:
                notes.append({"texto": text, "hecho": False, "cuando": time.time()})
        elif choice == "-":
            notes = [n for n in notes if not n.get("hecho")]
        elif choice.startswith("@delete"):
            del notes[int(choice.partition("#")[2])]
            focus = "+"
        else:
            note = notes[int(choice[1:])]
            note["hecho"] = not note.get("hecho")
        try:
            N.save(P.current.folder_text, notes)
        except OSError as error:
            ui.say(style.red(t("settings.save_failed", error=error)))
            ui.pause()
