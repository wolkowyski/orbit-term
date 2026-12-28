"""The project's commands: the ones Orbit found in its files and the ones the user added."""

from orbit import stacks, ui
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
        for number, task in enumerate(tasks, 1):
            where = task.source + (f" · {task.folder}/" if task.folder else "")
            if where != last:
                rows.append(section(where))
                last = where
            rows.append(item(str(number), task.name, runner.beside(task, with_folder=False)))
        if not tasks:
            rows.append(section(t("commands.none")))
        rows.append(item("+", t("commands.add"), foot=True))
        if P.current.commands:
            rows.append(item("-", t("commands.edit"), foot=True))
        rows.append(back())
        header = [style.head(P.current.name, t("main.option_commands"))]
        choice = ui.menu(rows, header=header, focus=focus, numbers=True, values=True)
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


def pick_command(tasks, kind, header, now=""):
    """What Orbit finds, another of the commands of the project or one typed by hand. Returns it as it is saved ("" is
    what Orbit finds), or None. `kind`: the ones that go first."""
    tasks = sorted(tasks, key=lambda task: task.kind != kind)
    found = next((runner.shown(task) for task in tasks if task.kind == kind), "")
    rows = [
        item("1", t("settings.automatic_command"), found or t("settings.nothing_found")),
        *(item(str(n), task.name, runner.shown(task)) for n, task in enumerate(tasks, 2)),
        item("type", t("settings.type_command"), foot=True),
        back(),
    ]
    choice = ui.menu(rows, header=header, numbers=True, values=True, asks=True)
    if choice == "0":
        return None
    if choice == "type":
        typed = ui.ask_text(t("settings.type_command"), t("commands.field"), value=now)
        return typed if typed and _is_there(typed) else None
    return "" if choice == "1" else _written(tasks[int(choice) - 2])


def _written(task):
    """A task as one line for the shell, that also goes to the folder it runs in."""
    command = runner.shown(task._replace(folder=""))
    return f'cd "{task.folder}" && {command}' if task.folder else command


def _ask(title, value=""):
    """A command and its name. Returns {"name", "command", "folder"} or None."""
    key, command = ui.dialog(
        title,
        [t("commands.question"), (t("commands.question_hint"), "hint")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("commands.field"),
        value=value,
        validate=_not_empty,
        esc="no",
    )
    if key != "ok" or not _is_there(command):
        return None
    key, name = ui.dialog(
        title,
        [t("commands.name_question"), (t("commands.name_hint"), "hint")],
        [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("commands.name_field"),
        value=command.split()[0],
        validate=_not_empty,
        esc="no",
    )
    return {"name": name, "command": command, "folder": ""} if key == "ok" else None


def _is_there(command):
    """True if the program of a command is in the computer, or if the user wants to save it anyway."""
    program = stacks.missing(stacks.Task("", command), P.current.data)
    return not program or ui.yes_no(command, [t("commands.save_anyway", program=program)])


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
    """Changing or deleting the user's own commands."""
    while P.current.commands and _edit_one():
        ui.clear()


def _edit_one():
    saved = list(P.current.commands)
    rows = [item(str(n), c["name"], c["command"]) for n, c in enumerate(saved, 1)]
    header = [style.head(P.current.name, t("commands.edit"))]
    choice = ui.menu([*rows, back()], header=header, numbers=True, values=True)
    if choice == "0":
        return False
    position = int(choice) - 1
    ui.clear()
    what = ui.choose(
        f"{saved[position]['name']}  ({saved[position]['command']})",
        [t("commands.change"), t("commands.delete"), t("common.back")],
        initial=2,
    )
    if what == 0:
        new = _ask(t("commands.change"), saved[position]["command"])
        if new:
            saved[position] = new
            _save(saved)
    elif what == 1:
        del saved[position]
        _save(saved)
    return True
