"""The screen of what is left to do in the project: what is pending on one side and what is done on the other."""

import time

from orbit import ui
from orbit.core import notes as N
from orbit.core import project as P
from orbit.i18n import t
from orbit.project.status import ago
from orbit.ui import buttons, style
from orbit.ui.menu_screen import Entry, MenuScreen, back, item, section

EDIT, DELETE = "edit", "delete"


class NotesScreen(MenuScreen):
    """A click on a note marks it as done, or not. Its small buttons change and delete it, like Ctrl+E and Del."""

    def finish(self, value=None):
        if value in (EDIT, DELETE):
            focused = self.lit() or ""
            if not focused.startswith("#"):
                return
            value = value, focused
        super().finish(value)


def _rows(notes):
    """The two lists, that are always there, and the buttons."""
    rows = []
    for done, title, nothing in ((False, "notes.pending", "notes.empty"), (True, "notes.done", "notes.nothing_done")):
        some = [(i, n) for i, n in enumerate(notes) if bool(n.get("done")) == done]
        rows.append(section(f"{t(title)} ({len(some)})" if some else t(title)))
        for i, note in some:
            when = note.get("done_at") if done else note.get("when")
            extra = ago(when) if isinstance(when, (int, float)) else ""
            tools = [(EDIT, "✎"), (DELETE, "✕")]
            rows.append(
                Entry(key=f"#{i}", sign="✓" if done else "○", label=note["text"], extra=extra, gray=done, tools=tools)
            )
        if not some:
            rows.append(Entry(label=t(nothing)))
    rows.append(item("+", t("notes.add"), foot=True))
    done = sum(1 for note in notes if note.get("done"))
    if notes:
        every, none = t("menu.mark_all"), t("menu.unmark_all")
        rows.append(item("*", buttons.steady(none if done == len(notes) else every, every, none), foot=True))
    if done:
        rows.append(item("-", t("notes.clear_done", n=done), foot=True))
    return [*rows, back()]


def notes_menu():
    focus = "+"
    while True:
        ui.clear()
        notes = N.all_of(P.current.folder_text)
        choice = ui.menu(
            _rows(notes),
            header=[style.head(P.current.name, t("main.option_notes"))],
            focus=focus,
            keys_help=t("notes.help_bar"),
            shortcuts={"delete": DELETE, "ctrl+e": EDIT},
            screen_class=NotesScreen,
            beside=True,
        )
        if choice == "0":
            return
        focus = choice[1] if isinstance(choice, tuple) else choice
        ui.clear()
        now = N.all_of(P.current.folder_text)
        if now != notes and choice != "+":
            continue  # another Orbit changed them: the one that was chosen may be another one now
        try:
            _do(choice, now)
        except OSError as error:
            ui.say(style.red(t("settings.save_failed", error=error)))
            ui.pause()


def _do(choice, notes):
    """Raises OSError if it cannot be saved."""
    if choice == "+":
        text = ui.ask_text(t("notes.add"), t("notes.field"))
        if not text:
            return
        notes.append({"text": text, "done": False, "when": time.time()})
    elif choice == "*":
        everything = all(note.get("done") for note in notes)
        for note in notes:
            if bool(note.get("done")) == everything:
                note["done"], note["done_at"] = not everything, time.time()
    elif choice == "-":
        notes = [note for note in notes if not note.get("done")]
    elif isinstance(choice, tuple):
        action, position = choice[0], int(choice[1][1:])
        if action == DELETE:
            del notes[position]
        elif text := ui.ask_text(t("notes.change"), t("notes.field"), value=notes[position]["text"]):
            notes[position]["text"] = text
    else:
        note = notes[int(choice[1:])]
        note["done"], note["done_at"] = not note.get("done"), time.time()
    N.save(P.current.folder_text, notes)
