"""Settings of Orbit itself (not of a project): how it looks, its language, and where it keeps its data."""

import json
import time

from orbit import i18n, ui
from orbit.core import files, preferences, store, trash
from orbit.core import project as P
from orbit.i18n import t
from orbit.system import open_in_explorer
from orbit.ui import style
from orbit.ui.menu_screen import Entry, MenuScreen, back, item, numbered, section


def theme_name(name):
    return t(f"themes.{name}") if i18n.has(f"themes.{name}") else name


def swatch(name):
    """A small sample of a theme's colors, drawn with its own colors."""
    colors = style.read_theme(name)["colors"]
    names = ("cyan", "green", "yellow", "red", "gray")
    # «22;» (not bold) says that these are not letters: the marked row leaves their color as it is
    drawn = (f"\033[22;{style.color_code(str(colors[color]))}m██{style.RESET}" for color in names)
    return " ".join(drawn) if style.enabled() else ""


class ThemePicker(MenuScreen):
    """The list of themes. The screen takes the colors of the highlighted theme, so each one is seen before
    choosing it; leaving without choosing puts the previous theme back."""

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.previous = style.theme()

    def render(self, columns, rows):
        focused = self.focused() or "0"
        style.use_theme(self.previous if focused == "0" else focused)
        return super().render(columns, rows)

    def finish(self, value=None):
        style.use_theme(self.previous if value == "0" else value)
        super().finish(value)


def choose_theme():
    names, now = style.available_themes(), style.theme()
    rows = [
        Entry(
            key=name,
            number=str(n),
            label=theme_name(name),
            extra=swatch(name),
            about=t(f"themes.{name}_about") if i18n.has(f"themes.{name}_about") else "",
        )
        for n, name in enumerate(names, 1)
    ]
    header = [style.head(t("main.theme")), t("main.theme_intro"), ""]
    choice = ui.menu([*rows, back()], header=header, focus=now, screen_class=ThemePicker)
    if choice.isdigit() and choice != "0":  # in plain text the number is what comes back
        choice = names[int(choice) - 1]
    if choice != "0":
        style.use_theme(choice)
        _save("tema", choice)


def choose_language():
    codes = i18n.available_languages()
    choice = ui.menu(
        [*numbered(map(i18n.language_name, codes)), back()],
        focus=str(codes.index(i18n.language()) + 1),
        header=[style.head(t("main.language"))],
    )
    if choice != "0":
        i18n.load(codes[int(choice) - 1])
        _save("idioma", i18n.language())


def switch(key):
    _save(key, not preferences.get(key))
    ui.current().slides = preferences.get("transiciones") and ui.current().full_screen


def _save(key, value):
    try:
        preferences.set(key, value)
    except OSError as error:
        ui.say(style.red(t("settings.save_failed", error=error)))
        ui.pause()


def restore_backup():
    """Goes back to an earlier list of projects. The one there is now is kept as another copy."""
    copies = sorted(store.backups_folder().glob("proyectos_*.json"), reverse=True)
    if not copies:
        ui.say(t("main.no_backups"))
        return
    rows = []
    for number, path in enumerate(copies, 1):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            names = [p["nombre"] for p in (data["proyectos"] if isinstance(data, dict) else data)]
        except (OSError, ValueError, KeyError, TypeError):
            names = []
        when = time.strftime("%d/%m/%Y %H:%M", time.localtime(path.stat().st_mtime))
        rows.append(item(str(number), f"{when}  ·  {t('list.projects', n=len(names))}", ", ".join(names[:4])))
    choice = ui.menu([*rows, back()], header=[style.head(t("main.restore_backup"))])
    if choice == "0":
        return
    ui.clear()
    try:
        chosen = copies[int(choice) - 1].read_text(encoding="utf-8-sig")
        store.make_backup(store.config_path())
        files.write_json(store.config_path(), json.loads(chosen))
    except (OSError, ValueError) as error:
        ui.say(style.red(t("settings.save_failed", error=error)))
        return
    P.load()
    ui.say(style.green("✓ " + t("main.backup_restored", projects=t("list.projects", n=len(P.projects)))))


def open_folder(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)  # it may not exist yet (no backups yet)
    except OSError as error:
        ui.say(style.red(t("main.folder_create_failed", error=error)))
        return
    open_in_explorer(folder)


def app_settings():
    focus = None
    while True:
        ui.clear()

        def yes_no(key):
            return style.green(t("common.yes")) if preferences.get(key) else style.red(t("common.no"))

        rows = [
            section(t("main.group_look")),
            item("1", t("main.theme"), theme_name(style.theme()), about=t("about.app:theme")),
            item("2", t("main.language"), i18n.language_name(i18n.language()), about=t("about.app:language")),
            item("3", t("main.opening_animation"), yes_no("inicio_animado"), about=t("about.app:opening")),
            item("4", t("main.transitions"), yes_no("transiciones"), about=t("about.app:transitions")),
            item("5", t("main.moving_logo"), yes_no("logo_animado"), about=t("about.app:logo")),
            section(t("main.group_data")),
            item("6", t("main.restore_backup"), about=t("about.app:restore")),
            item("7", t("main.open_data_folder"), about=str(store.data_folder())),
            item("8", t("main.open_backups_folder"), about=str(store.backups_folder())),
            item("9", t("main.open_trash_folder"), about=str(trash.folder())),
            back(t("main.back_to_list")),
        ]
        header = [style.head(t("list.settings")), style.gray(t("main.app_settings_intro")), ""]
        choice = ui.menu(rows, header=header, focus=focus)
        if choice == "0":
            return
        focus = choice
        ui.clear()
        {
            "1": choose_theme,
            "2": choose_language,
            "3": lambda: switch("inicio_animado"),
            "4": lambda: switch("transiciones"),
            "5": lambda: switch("logo_animado"),
            "6": restore_backup,
            "7": lambda: open_folder(store.data_folder()),
            "8": lambda: open_folder(store.backups_folder()),
            "9": lambda: open_folder(trash.folder()),
        }[choice]()
        ui.pause_if_unseen()
