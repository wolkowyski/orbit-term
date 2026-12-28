"""The screen of what is left to do in the project."""

import time

from orbit import ui
from orbit.core import notes as N
from orbit.core import project as P
from orbit.i18n import t
from orbit.ui import buttons, style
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
        rows, header = [], [style.head(P.current.name, t("main.option_notes"))]
        for done, title in ((False, "notes.pending"), (True, "notes.done")):
            some = [(i, n) for i, n in enumerate(notes) if bool(n.get("done")) == done]
            if some:
                rows.append(section(t(title)))
                rows += [Entry(key=f"#{i}", sign="■" if done else "□", label=n["text"], gray=done) for i, n in some]
        done = sum(1 for n in notes if n.get("done"))
        rows.append(item("+", t("notes.add"), foot=True))
        if notes:
            every, none = t("menu.mark_all"), t("menu.unmark_all")
            rows.append(item("*", buttons.steady(none if done == len(notes) else every, every, none), foot=True))
            rows.append(item("-", t("notes.clear_done"), off=not done, about=t("menu.nothing_marked"), foot=True))
        else:
            header.append(style.gray(t("notes.empty")))
        rows.append(back())
        choice = ui.menu(
            rows,
            header=header,
            focus=focus,
            keys_help=t("notes.help_bar"),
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
                notes.append({"text": text, "done": False, "when": time.time()})
        elif choice == "*":
            for note in notes:
                note["done"] = done < len(notes)
        elif choice == "-":
            notes = [n for n in notes if not n.get("done")]
        elif choice.startswith("@delete"):
            del notes[int(choice.partition("#")[2])]
            focus = "+"
        else:
            note = notes[int(choice[1:])]
            note["done"] = not note.get("done")
        try:
            N.save(P.current.folder_text, notes)
        except OSError as error:
            ui.say(style.red(t("settings.save_failed", error=error)))
            ui.pause()
