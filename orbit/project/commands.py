"""The project's commands: the ones Orbit found in its files and the ones the user added."""

import shutil

from orbit import ui
from orbit.core import project as P
from orbit.i18n import t
from orbit.project import runner
from orbit.ui import style
from orbit.ui.dialogs import Button
from orbit.ui.menu_screen import back, item, section


def commands_menu():
    focus = None
    while True:
        ui.clear()
        tasks, rows, last = runner.all_tasks(), [], None
        found = shutil.which
        for number, task in enumerate(tasks, 1):
            where = task.source + (f" · {task.folder}/" if task.folder else "")
            if where != last:
                rows.append(section(where))
                last = where
            missing = (
                not isinstance(task.command, str)
                and task.command[0] != "python"
                and not task.command[0].startswith(("./", ".\\"))
                and not found(task.command[0])
            )
            command = runner.shown(task._replace(folder=""))
            extra = style.red(t("commands.not_installed", program=task.command[0])) if missing else command
            rows.append(item(str(number), task.name, extra))
        if not tasks:
            rows.append(section(t("commands.none")))
        rows += [section(t("commands.yours")), item("+", t("commands.add"))]
        if P.current.commands:
            rows.append(item("-", t("commands.edit")))
        rows.append(back(t("main.back_to_project")))
        choice = ui.menu(rows, header=[style.head(P.current.name, t("main.option_commands"))], focus=focus)
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice == "+":
            add_command()
        elif choice == "-":
            edit_commands()
        else:
            runner.run_task(tasks[int(choice) - 1])
        ui.pause_if_unseen()


def _ask(title, value=""):
    """A command and its name. Returns {"nombre", "comando", "carpeta"} or None."""
    key, command = ui.dialog(
        title,
        [t("commands.question"), (t("commands.question_hint"), "gray")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("commands.field"),
        value=value,
        validate=_not_empty,
        esc="no",
    )
    if key != "ok":
        return None
    key, name = ui.dialog(
        title,
        [t("commands.name_question"), (t("commands.name_hint"), "gray")],
        [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("commands.name_field"),
        value=command.split()[0],
        validate=_not_empty,
        esc="no",
    )
    return {"nombre": name, "comando": command, "carpeta": ""} if key == "ok" else None


def _not_empty(text):
    if not text:
        raise ValueError(t("common.type_something"))
    return text


def _save(commands):
    try:
        P.current.set("commands", commands)
    except OSError as error:
        ui.say(style.red(t("settings.save_failed", error=error)))


def add_command():
    new = _ask(t("commands.add"))
    if new:
        _save([*P.current.commands, new])


def edit_commands():
    """Changing or deleting one of the user's own commands."""
    saved = list(P.current.commands)
    rows = [item(str(n), c["nombre"], c["comando"]) for n, c in enumerate(saved, 1)]
    choice = ui.menu([*rows, back()], header=[style.head(P.current.name, t("commands.edit"))])
    if choice == "0":
        return
    position = int(choice) - 1
    ui.clear()
    what = ui.choose(
        f"{saved[position]['nombre']}  ({saved[position]['comando']})",
        [t("commands.change"), t("commands.delete"), t("common.back")],
        initial=2,
    )
    if what == 0:
        new = _ask(t("commands.change"), saved[position]["comando"])
        if new:
            saved[position] = new
            _save(saved)
    elif what == 1:
        del saved[position]
        _save(saved)
