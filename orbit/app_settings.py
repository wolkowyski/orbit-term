"""Settings of Orbit itself (not of a project): how it looks, its language, and where it keeps its data."""

import json
import time

from orbit import i18n, ui
from orbit.constants import env
from orbit.core import files, old_data, preferences, store, trash
from orbit.core import project as P
from orbit.i18n import t
from orbit.system import open_in_explorer
from orbit.ui import style
from orbit.ui.menu_screen import Entry, MenuScreen, back, item, section


def theme_name(name):
    return style.read_theme(name).get("name", name)


def swatch(name):
    """A small sample of a theme's colors, drawn with its own colors."""
    colors = style.read_theme(name)["colors"]
    names = ("cyan", "green", "yellow", "red", "gray")
    # «22;» (not bold) says that these are not letters: the marked row leaves their color as it is
    drawn = (f"\033[22;{style.color_code(str(colors[color]))}m██{style.RESET}" for color in names)
    return " ".join(drawn) if style.enabled() else ""


class ThemePicker(MenuScreen):
    """The list of themes. Choosing one shows it on the whole screen, as many as one likes, and «Apply» keeps it. Going
    back without applying puts the one there was."""

    APPLY = "@apply"

    def __init__(self, entries, **options):
        self.names = style.available_themes()
        self.kept = style.theme()
        super().__init__(self._rows(), focus=self.kept, **options)

    def _rows(self):
        now = style.theme()
        rows = [
            item(
                name,
                theme_name(name),
                swatch(name),
                sign="✓" if name == self.kept else "●" if name == now else " ",
                still=name == now,
                about=t(f"themes.{name}"),
            )
            for name in self.names
        ]
        return [*rows, self._apply(now), back()]

    def _apply(self, now):
        return Entry(
            key=self.APPLY, label=t("main.theme_apply"), off=now == self.kept, about=t("main.theme_first"), foot=True
        )

    def choose(self, key):
        if key in self.names:
            style.use_theme(key)
            self.entries = self._rows()
        elif key == "0":
            style.use_theme(self.kept)
            self.finish("0")
        else:
            self.finish(style.theme())


def choose_theme():
    header = [style.head(t("list.settings"), t("main.theme")), *ui.hint(t("main.theme_intro"))]
    if ui.current().full_screen:
        choice = ui.menu([], header=header, screen_class=ThemePicker)
    else:
        rows = [item(name, theme_name(name), t(f"themes.{name}")) for name in style.available_themes()]
        choice = ui.menu([*rows, back()], header=header[:1])
    if choice != "0":
        style.use_theme(choice)
        _save("theme", choice)


def choose_language():
    codes = i18n.available_languages()
    rows = [
        item(str(n), i18n.language_name(code), sign="✓" if code == i18n.language() else " ")
        for n, code in enumerate(codes, 1)
    ]
    choice = ui.menu(
        [*rows, back()],
        focus=str(codes.index(i18n.language()) + 1),
        header=[style.head(t("list.settings"), t("main.language"))],
    )
    if choice != "0":
        i18n.load(codes[int(choice) - 1])
        _save("language", i18n.language())


def switch(key):
    _save(key, not preferences.get(key))
    apply()


def apply():
    """What the preferences change in the session that is open."""
    session = ui.current()
    session.slides = preferences.get("transitions") and session.full_screen and not env("NO_TRANSITIONS")
    if session.full_screen:
        session.terminal.shapes = preferences.get("pointer_shapes")
    style.set_own_background(preferences.get("own_background"))


def _save(key, value):
    try:
        preferences.set(key, value)
    except OSError as error:
        ui.say(style.red(t("settings.save_failed", error=error)))
        ui.pause()


def restore_backup():
    """Goes back to an earlier list of projects. The one there is now is kept as another copy."""
    copies = sorted(store.backups_folder().glob("projects_*.json"), reverse=True)
    if not copies:
        ui.say(t("main.no_backups"))
        return
    rows = []
    for number, path in enumerate(copies, 1):
        try:
            names = [p["name"] for p in old_data.projects(json.loads(path.read_text(encoding="utf-8-sig")))]
        except (OSError, ValueError, KeyError, TypeError):
            names = []
        when = time.strftime("%d/%m/%Y %H:%M", time.localtime(path.stat().st_mtime))
        rows.append(item(str(number), f"{when}  ·  {t('list.projects', n=len(names))}", ", ".join(names[:4])))
    choice = ui.menu([*rows, back()], header=[style.head(t("list.settings"), t("main.restore_backup"))], numbers=True)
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


# The settings that are only yes or no, in their cards, and the one that each needs to do something.
SWITCHES = {
    "main.group_logo": ("logo", "moving_logo"),
    "main.group_moves": ("opening_animation", "opening_waits", "transitions"),
    "main.group_help": ("explanations", "hints"),
}
NEEDS = {"moving_logo": "logo", "opening_animation": "logo", "opening_waits": "opening_animation"}


def _switch(key):
    """The row of one of them. Without what it needs it is off, with the value that it will have again, and says why."""
    needed = NEEDS.get(key)
    while needed and preferences.get(needed):
        needed = NEEDS.get(needed)
    if needed:
        kept = style.gray(t("common.yes" if preferences.get(key) else "common.no"))
        return item(key, t(f"main.{key}"), kept, off=True, about=t("main.needs", name=t(f"main.{needed}")))
    return item(key, t(f"main.{key}"), style.yes_no(preferences.get(key)), about=i18n.about(f"app:{key}"))


def app_settings():
    focus = None
    while True:
        ui.clear()
        rows = [
            section(t("main.group_look")),
            item("theme", t("main.theme"), theme_name(style.theme())),
            _switch("own_background"),
            item("language", t("main.language"), i18n.language_name(i18n.language())),
            _switch("pointer_shapes"),
            *(row for title, keys in SWITCHES.items() for row in (section(t(title)), *map(_switch, keys))),
            section(t("main.group_data")),
            item("restore", t("main.restore_backup"), about=i18n.about("app:restore")),
            item("data", t("main.open_data_folder"), about=str(store.data_folder())),
            item("backups", t("main.open_backups_folder"), about=str(store.backups_folder())),
            item("trash", t("main.open_trash_folder"), about=str(trash.folder())),
            back(),
        ]
        choice = ui.menu(rows, header=[style.head(t("list.settings"))], focus=focus, values=True, beside=True)
        if choice == "0":
            return
        focus = choice
        ui.clear()
        do = {
            "theme": choose_theme,
            "language": choose_language,
            "restore": restore_backup,
            "data": lambda: open_folder(store.data_folder()),
            "backups": lambda: open_folder(store.backups_folder()),
            "trash": lambda: open_folder(trash.folder()),
        }
        do[choice]() if choice in do else switch(choice)
        ui.pause_if_unseen()
