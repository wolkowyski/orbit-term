"""The project's settings, grouped by topic. Text values are typed in their own row; yes/no values switch with one
click; lists open a screen of their own. A value left empty means that Orbit finds it out by itself."""

from orbit import actions, catalog, ui
from orbit.core import project as P
from orbit.core import validators as V
from orbit.i18n import t
from orbit.project import open_with, runner, venvs, version
from orbit.project.commands import pick_command
from orbit.stacks import START, TEST
from orbit.ui import style
from orbit.ui.dialogs import Button
from orbit.ui.menu_screen import MenuScreen, back, item, numbered

TEXT = {
    "name": V.current_project_name,
    "folder_text": V.current_project_folder,
    "version_file": V.project_file,
    "version_variable": V.identifier,
    "releases": V.releases_folder,
    "notes_file": V.project_file,
    "tests": V.tests_folder,
    "qt_variable": V.simple_name,
    "editor": V.simple_name,
}
OPTIONAL = ("version_file", "version_variable", "releases", "notes_file", "tests")  # with - they go back to empty
SWITCHES = ("separate_terminal", "use_colors")
OWN_SCREEN = {
    "start": lambda: choose_command("start", START),
    "tests_command": lambda: choose_command("tests_command", TEST),
    "excluded": lambda: edit_excluded(),
    "environments": venvs.environments_menu,
    "version_and_notes": open_with.version_and_notes,
}


def label(field):
    return t(f"settings.{field}")


def help_of(field):
    return t(f"settings.{field}_help") + (t("settings.dash") if field in OPTIONAL else "")


def shown(field):
    """The value beside its name; in gray, what Orbit found out by itself."""
    if field == "version_and_notes":
        return version.read(P.current.data) or style.gray(t("settings.nothing_found"))
    value = getattr(P.current, field)
    if field in SWITCHES:
        return style.green(t("common.yes")) if value else style.red(t("common.no"))
    if field in ("start", "tests_command") and not value:
        task = runner.start_task() if field == "start" else runner.tests_task()
        return style.gray(runner.shown(task) or t("settings.nothing_found"))
    if field == "environments":
        return ", ".join(e["name"] for e in value or venvs.environments()) or style.gray(t("settings.none"))
    if field == "excluded":
        return ", ".join(value) or style.gray(t("settings.none"))
    return style.cyan(value) if value else style.gray(t("settings.automatic"))


def save(field, value):
    """Saves a setting. Returns an error message or ""."""
    try:
        P.current.set(field, value)
    except OSError as error:
        return t("settings.save_failed", error=error)
    if field == "use_colors":
        style.set_enabled(value and ui.current().colors)
    return ""


def checked(field, typed):
    """The value to save for what was typed. Raises ValueError with the reason if it is not right."""
    return "" if field in OPTIONAL and typed == "-" else TEXT[field](typed)


class SettingsScreen(MenuScreen):
    """The settings of a topic: choosing a text value opens it for typing in its own row (Enter saves, Esc cancels);
    yes/no values switch; the others return their field to open their own screen."""

    def __init__(self, fields, header=(), focus=None):
        self.fields = fields
        super().__init__(self._rows(), header=header, search=False, focus=focus)

    def _rows(self):
        rows = [item(str(n), label(f), shown(f), about=help_of(f)) for n, f in enumerate(self.fields, 1)]
        return [*rows, back()]

    def choose(self, key):
        if key == "0":
            self.finish("0")
            return
        field = self.fields[int(key) - 1]
        if field in OWN_SCREEN:
            self.finish(key)
        elif field in SWITCHES:
            self.message = save(field, not getattr(P.current, field))
            self.entries = self._rows()
        else:
            self.start_edit(key, getattr(P.current, field))

    def submit_edit(self, key, typed):
        typed = typed.strip()
        if not typed:
            return True, ""
        field = self.fields[int(key) - 1]
        try:
            value = checked(field, typed)
        except ValueError as error:
            return False, str(error)
        message = save(field, value)
        self.entries = self._rows()
        return True, message


def settings_menu():
    """The settings by topic. Each one opens its own screen."""
    groups = [
        (title, fields)
        for title, fields in catalog.SETTINGS_GROUPS
        if title != "settings.group_python" or catalog.uses_python()
    ]
    focus = None
    while True:
        ui.clear()
        rows = [
            *(
                item(str(n), t(title), about=actions.get(f"settings:group:{title}").about())
                for n, (title, _) in enumerate(groups, 1)
            ),
            back(),
        ]
        choice = ui.menu(rows, header=[style.head(P.current.name, t("settings.title"))], focus=focus)
        if choice == "0":
            return
        focus = choice
        settings_group(groups[int(choice) - 1][0])


def settings_group(title):
    fields = dict(catalog.SETTINGS_GROUPS)[title]
    header, focus = [style.head(P.current.name, t("settings.title"), t(title))], None
    while True:
        ui.clear()
        if ui.current().full_screen:
            choice = ui.run(SettingsScreen(fields, header, focus))
        else:
            choice = ui.menu([*numbered((label(f), shown(f)) for f in fields), back()], header=header)
        if choice == "0":
            return
        focus, field = choice, fields[int(choice) - 1]
        if field in OWN_SCREEN:
            OWN_SCREEN[field]()
        else:
            edit_one(field)
        ui.pause_if_unseen()


def edit_one(field):
    """Changes one setting by itself (from Ctrl+K, or in plain text)."""
    if field in OWN_SCREEN:
        OWN_SCREEN[field]()
        return
    if field in SWITCHES:
        value = not getattr(P.current, field)
    else:
        key, value = ui.dialog(
            label(field),
            [(help_of(field), "gray")],
            [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
            field=label(field),
            value=getattr(P.current, field),
            validate=lambda typed: checked(field, typed),
            esc="no",
        )
        if key != "ok":
            return
    message = save(field, value)
    ui.say(style.red(message) if message else style.green(t("settings.saved", name=label(field))))


def choose_command(field, kind):
    """What «Start» or «Tests» run."""
    header = [style.head(P.current.name, label(field))]
    command = pick_command(runner.all_tasks(), kind, header, getattr(P.current, field))
    if command is None:
        return
    message = save(field, command)
    if message:
        ui.say(style.red(message))


def edit_excluded():
    """Files and folders that do not go into the zips nor count as changes."""
    while True:
        ui.clear()
        saved = list(P.current.excluded)
        rows = [*numbered(saved), item("+", t("settings.add_name")), back()]
        header = [style.head(P.current.name, label("excluded")), style.gray(t("settings.excluded_help")), ""]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        if choice == "+":
            name = ui.ask_text(t("settings.add_name"), t("settings.file_name"))
            if name is None:
                continue
            try:
                name = V.inside_project(name, P.folder())[1].as_posix()
            except ValueError:
                ui.say(style.red(t("validate.file_inside")))
                ui.pause()
                continue
            if name not in saved and name != ".":
                saved.append(name)
        else:
            name = saved[int(choice) - 1]
            if not ui.yes_no(label("excluded"), [t("settings.remove_question", name=name)]):
                continue
            saved.remove(name)
        message = save("excluded", saved)
        if message:
            ui.say(style.red(message))
            ui.pause()
