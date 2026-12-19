"""Settings of the menu itself (not of a project): how it looks, its language, the opening animation, the
transitions between screens and where it keeps its data."""
from menu import i18n, ui
from menu.core import preferences, store, trash
from menu.i18n import t
from menu.system import open_in_explorer
from menu.ui import style
from menu.ui.menu_screen import Entry, MenuScreen, item, section


def theme_name(name):
    key = f"themes.{name}"
    return t(key) if i18n.has(key) else name


def swatch(name):
    """A small sample of a theme's colors, drawn with its own colors."""
    data = style.read_theme(name)
    chips = []
    for color in ("cyan", "green", "yellow", "red", "gray"):
        chips.append(f"\033[{style._code(str(data['colors'][color]))}m██{style.RESET}")
    return " ".join(chips) if style.enabled() else ""


class ThemePicker(MenuScreen):
    """The list of themes. The screen takes the colors of the highlighted theme, so each one is seen before
    choosing it; leaving without choosing puts the previous theme back."""

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.previous = style.theme()

    def render(self, columns, rows):
        focused = self.focused()
        style.use_theme(focused[len("theme:"):] if focused and focused.startswith("theme:") else self.previous)
        return super().render(columns, rows)

    def finish(self, value=None):
        if not (value or "").startswith("theme:"):
            style.use_theme(self.previous)
        super().finish(value)


def choose_theme():
    names = style.available_themes()
    rows = [Entry(key=f"theme:{n}", label=theme_name(n), number=str(i), extra=swatch(n),
                  keywords=t(f"themes.{n}_about") if i18n.has(f"themes.{n}_about") else "")
            for i, n in enumerate(names, 1)]
    rows.append(item("0", t("common.back"), keep=True))
    header = [style.title(t("main.theme_title")), style.gray(t("main.theme_intro")), ""]
    previous = style.theme()
    choice = ui.menu(rows, header=header, screen_class=ThemePicker)
    if not choice.startswith("theme:"):
        style.use_theme(previous)
        return
    name = choice[len("theme:"):]
    style.use_theme(name)
    _save("tema", name)


def language_name(code):
    return i18n.read_language(code).get("common.language_name", code)


def choose_language():
    codes = i18n.available_languages()
    labels = [language_name(c) for c in codes]
    index = ui.choose(t("main.language_question"), labels, initial=codes.index(i18n.language()))
    if index is None:
        return
    i18n.load(codes[index])
    _save("idioma", codes[index])


def toggle_animation():
    _save("inicio_animado", not preferences.get("inicio_animado"))


def toggle_transitions():
    value = not preferences.get("transiciones")
    _save("transiciones", value)
    ui.current().slides = value and ui.current().full_screen


def _save(key, value):
    try:
        preferences.set(key, value)
    except OSError as error:
        ui.say(style.red(t("main.preference_failed", error=error)))
        ui.pause()


def open_folder(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)  # it may not exist yet (no backups yet)
    except OSError as error:
        ui.say(style.red(t("main.folder_create_failed", error=error)))
        ui.pause()
        return
    if not open_in_explorer(folder):
        ui.pause()


def yes_no(value):
    return style.green(t("common.yes")) if value else style.red(t("common.no"))


def app_settings():
    while True:
        ui.clear()
        header = [style.title(t("main.app_settings_title")), style.gray(t("main.app_settings_intro")), ""]
        rows = [section(t("main.group_look")),
                item("1", t("main.theme"), style.gray(theme_name(style.theme()))),
                item("2", t("main.language"), style.gray(language_name(i18n.language()))),
                item("3", t("main.opening_animation"), yes_no(preferences.get("inicio_animado"))),
                item("4", t("main.transitions"), yes_no(preferences.get("transiciones"))),
                section(t("main.group_data")),
                item("5", t("main.open_data_folder"), style.gray(str(store.data_folder()))),
                item("6", t("main.open_backups_folder"), style.gray(str(store.backups_folder()))),
                item("7", t("main.open_trash_folder"), style.gray(str(trash.folder()))),
                item("0", t("main.back_to_list"), keep=True)]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        {"1": choose_theme, "2": choose_language, "3": toggle_animation, "4": toggle_transitions,
         "5": lambda: open_folder(store.data_folder()), "6": lambda: open_folder(store.backups_folder()),
         "7": lambda: open_folder(trash.folder())}[choice]()
