"""The project's settings, grouped by topic. Text values are typed in their own row; yes/no values switch
with one click; lists and environments open a screen of their own."""
from menu import actions, ui
from menu.core import project as P
from menu.core import validators as V
from menu.git.repo import ensure_gitignore
from menu.i18n import t
from menu.project import venvs
from menu.project.version_notes import edit_version_and_notes, read_version
from menu.ui import style
from menu.ui.menu_screen import MenuScreen, item

# (field, label key, kind, help key). The kind decides how it is edited.
SETTINGS = [
    ("name", "settings.name", "name", "settings.name_help"),
    ("folder_text", "settings.folder", "project_folder", "settings.folder_help"),
    ("releases", "settings.releases", "folder", "settings.releases_help"),
    ("tests", "settings.tests", "tests_folder", "settings.tests_help"),
    ("excluded", "settings.excluded", "list", "settings.excluded_help"),
    ("environments", "settings.environments", "environments", "settings.environments_help"),
    ("@version_notes", "settings.edit_version_notes", "action", "settings.edit_version_notes_help"),
    ("version_file", "settings.version_file", "file", "settings.version_file_help"),
    ("version_variable", "settings.version_variable", "variable", "settings.version_variable_help"),
    ("notes_file", "settings.notes_file", "file", "settings.notes_file_help"),
    ("qt_variable", "settings.qt_variable", "simple", "settings.qt_variable_help"),
    ("editor", "settings.editor", "simple", "settings.editor_help"),
    ("use_colors", "settings.use_colors", "bool", "settings.use_colors_help"),
    ("separate_terminal", "settings.separate_terminal", "bool", "settings.separate_terminal_help"),
]
VALIDATORS = {"name": V.current_project_name, "simple": V.simple_name, "folder": V.releases_folder,
              "project_folder": V.current_project_folder, "tests_folder": V.tests_folder,
              "file": V.project_file, "variable": V.identifier}
OWN_SCREEN = ("list", "environments", "action")
# Topics: (title key, fields). «Editar versión y notas» sits with the settings that say which files those are.
GROUPS = [
    ("settings.group_general", ["name", "folder_text"]),
    ("settings.group_folders", ["releases", "tests", "excluded"]),
    ("settings.group_version", ["@version_notes", "version_file", "version_variable", "notes_file"]),
    ("settings.group_environments", ["environments", "qt_variable"]),
    ("settings.group_editor", ["editor", "use_colors", "separate_terminal"]),
]
AREA = "settings.title"


def settings_of(fields):
    return [s for s in SETTINGS if s[0] in fields]


def visible_value(field, kind):
    if kind == "action":
        version = read_version()
        return style.gray(t("settings.version_shown", version=version) if version else t("settings.no_version"))
    value = getattr(P.current, field)
    if kind == "bool":
        return style.green(t("common.yes")) if value else style.red(t("common.no"))
    if kind == "list":
        return ", ".join(value) if value else style.gray(t("settings.none"))
    if kind == "environments":
        return ", ".join(e["nombre"] for e in value) if value else style.gray(t("settings.none"))
    return value if value else style.gray(t("settings.undefined"))


def save_setting(field, value):
    """Saves a setting. Returns an error message or ""."""
    try:
        P.current.set(field, value)
        if field == "use_colors":
            style.set_enabled(value)
    except (OSError, ValueError) as error:
        return t("settings.save_failed", error=error)
    return ""


class SettingsScreen(MenuScreen):
    """A topic's settings: choosing a text value opens it for typing in its own row (Enter saves, Esc cancels,
    a long value scrolls inside its box); yes/no values switch; lists and environments return to open their
    own screen. The help of the highlighted setting is shown below."""

    def __init__(self, settings, back_label, header=(), **options):
        self.settings = settings
        self.back_label = back_label
        super().__init__(self._entries(), header=header, search=False, **options)

    def _entries(self):
        rows = [item(str(i), t(label), visible_value(field, kind))
                for i, (field, label, kind, _) in enumerate(self.settings, 1)]
        rows.append(item("0", self.back_label, keep=True))
        return rows

    def refresh(self):
        self.entries = self._entries()

    def choose(self, key):
        if key == "0":
            self.finish("0")
            return
        field, _, kind, _ = self.settings[int(key) - 1]
        if kind in OWN_SCREEN:
            self.finish(key)
        elif kind == "bool":
            self.message = save_setting(field, not getattr(P.current, field))
            self.refresh()
        else:
            self.start_edit(key, str(getattr(P.current, field)))

    def submit_edit(self, key, typed):
        field, _, kind, _ = self.settings[int(key) - 1]
        typed = typed.strip()
        if not typed:
            return True, ""
        try:
            value = VALIDATORS[kind](typed)
        except ValueError as error:
            return False, str(error)
        message = save_setting(field, value)
        self.refresh()
        return True, message

    def _message_line(self):
        line = super()._message_line()
        if line or self.editing is not None:
            return line
        focused = self.lit()
        if focused and focused != "0":
            help_key = self.settings[int(focused) - 1][3]
            return style.gray(t(help_key))
        return ""


def edit_list(field, label):
    """A list of names (files left out of the zip). A button removes one; «+» adds one by typing its name."""
    while True:
        ui.clear()
        current = list(getattr(P.current, field))
        header = [style.title(label), style.gray(t("settings.excluded_intro")), ""]
        if not current:
            header.append(style.gray(t("settings.none")))
        rows = [item(str(i), name) for i, name in enumerate(current, 1)]
        rows += [item("+", t("settings.add_name")), item("0", t("common.back"), keep=True)]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        if choice == "+":
            def validate(value):
                try:
                    value = V.inside_project(value, P.folder())[1].as_posix()
                except ValueError:
                    raise ValueError(t("validate.file_inside")) from None
                if value in current:
                    raise ValueError(t("settings.already_listed"))
                return value
            new = ui.ask(t("settings.file_name_question"), validate)
            if new is None:
                continue
            current.append(new)
        else:
            name = current[int(choice) - 1]
            if not ui.confirm(t("settings.remove_question", name=name)):
                continue
            del current[int(choice) - 1]
        message = save_setting(field, current)
        if message:
            ui.say(style.red(message))
            ui.pause()


def edit_environments():
    """The project's environments. Choosing one lets you change its folder or remove it from the list (the
    folder on disk is not deleted); «+» creates a new one."""
    while True:
        ui.clear()
        current = [dict(e) for e in P.current.environments]
        header = [style.title(t("settings.environments")), style.gray(t("settings.environments_intro")), ""]
        if not current:
            header.append(style.gray(t("settings.none")))
        rows = [item(str(i), e["nombre"], venvs.status_of(e)) for i, e in enumerate(current, 1)]
        rows += [item("+", t("venv.create_new")), item("0", t("common.back"), keep=True)]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        if choice == "+":
            venvs.create_and_register()
            continue
        index = int(choice) - 1
        environment = current[index]
        option = ui.choose(f"{environment['nombre']}  ({environment['carpeta']})",
                           [t("settings.change_folder"), t("settings.remove_from_list"), t("common.back")], initial=2)
        if option == 0:
            new = ui.ask(t("settings.env_folder_question"), V.simple_name)
            if new is None:
                continue
            current[index]["carpeta"] = new
            added, warning = ensure_gitignore(P.folder(), [current[index]])
            if added or warning:
                ui.say(style.gray(t("venv.gitignore_added", names=", ".join(added))) if added else style.yellow(warning))
                ui.pause(t("common.press_enter_continue"))
        elif option == 1:
            if not ui.confirm(t("settings.remove_env_question", name=environment["nombre"])):
                continue
            del current[index]
        else:
            continue
        message = save_setting("environments", current)
        if message:
            ui.say(style.red(message))
            ui.pause()


def open_own_screen(setting):
    field, label, kind, _ = setting
    if kind == "list":
        edit_list(field, t(label))
    elif kind == "environments":
        edit_environments()
    else:
        edit_version_and_notes()


def edit_one(setting):
    """Edits one setting directly (from the general search): its own screen, a switch, or a box to type."""
    field, label, kind, help_key = setting
    if kind in OWN_SCREEN:
        open_own_screen(setting)
        return
    if kind == "bool":
        message = save_setting(field, not getattr(P.current, field))
        ui.say(style.red(message) if message else style.green(
            t("settings.switched", name=t(label), value=strip_value(visible_value(field, kind)))))
        return
    from menu.ui.dialogs import Button
    key, value = ui.dialog(t(label), [(t(help_key), "gray")],
                           [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
                           field=t(label), value=str(getattr(P.current, field)), validate=VALIDATORS[kind], esc="no")
    if key == "ok":
        message = save_setting(field, value)
        ui.say(style.red(message) if message else style.green(t("settings.saved", name=t(label))))


def strip_value(text):
    from menu.ui.text import strip_ansi
    return strip_ansi(text)


def breadcrumb(*parts):
    return style.gray(t("common.breadcrumb_separator").join(parts))


def settings_group(group):
    """The settings of one topic (for example «Carpetas y releases»)."""
    title, fields = group
    settings = settings_of(fields)
    while True:
        ui.clear()
        header = [style.title(t(title)),
                  breadcrumb(t("common.menu_name"), P.current.name, t(AREA), t(title)), ""]
        if ui.current().full_screen:
            choice = ui.run(SettingsScreen(settings, t("settings.back_to_settings"), header=header))
        else:
            rows = [item(str(i), t(label), visible_value(field, kind))
                    for i, (field, label, kind, _) in enumerate(settings, 1)]
            rows.append(item("0", t("settings.back_to_settings"), keep=True))
            choice = ui.menu(rows, header=header)
            if choice != "0":
                edit_plain(settings[int(choice) - 1])
                continue
        if choice == "0":
            return
        open_own_screen(settings[int(choice) - 1])


def edit_plain(setting):
    """Editing in plain text mode (consoles without full screens)."""
    field, label, kind, help_key = setting
    if kind in OWN_SCREEN:
        open_own_screen(setting)
        return
    if kind == "bool":
        message = save_setting(field, not getattr(P.current, field))
    else:
        ui.say("")
        ui.say(style.cyan(t(label)))
        ui.say(style.gray(t(help_key)))
        value = ui.ask(t("settings.new_value_question"), VALIDATORS[kind])
        if value is None:
            return
        message = save_setting(field, value)
    if message:
        ui.say(style.red(message))
        ui.pause()


def settings_menu():
    """The project's settings, ordered by topic. Each topic opens its own screen."""
    while True:
        ui.clear()
        header = [style.title(t(AREA)), breadcrumb(t("common.menu_name"), P.current.name, t(AREA)), ""]
        rows = [item(str(i), t(title)) for i, (title, _) in enumerate(GROUPS, 1)]
        rows.append(item("0", t("main.back_to_project"), keep=True))
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        settings_group(GROUPS[int(choice) - 1])


def _register():
    actions.register("settings:menu", "settings.title", settings_menu, path=("main.area",))
    for title, fields in GROUPS:
        actions.register(f"settings:group:{title}", title, lambda g=(title, fields): settings_group(g),
                         path=("main.area", AREA))
        for setting in settings_of(fields):
            actions.register(f"settings:edit:{setting[0]}", setting[1], lambda s=setting: edit_one(s),
                             path=("main.area", AREA, title), keywords=setting[3])


_register()
