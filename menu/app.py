"""The program: the list of projects, each project's menu, the general search and the menu's own settings."""
from pathlib import Path

from menu import actions, i18n, ui
from menu.core import project as P
from menu.core import recents, store
from menu.git import menu as git_menu_module
from menu.git import repo
from menu.i18n import t
from menu.project import runner, settings_menu, wizard  # noqa: F401  (settings_menu registers its actions)
from menu.project.list_screen import ProjectListScreen, plain_project_list
from menu.system import open_in_explorer
from menu.tools import tests_menu
from menu.ui import style
from menu.ui.menu_screen import Entry, item, section

PROJECT_AREA = "main.area"


def open_search():
    """Ctrl+K: every action of the project in one list. Typing filters it; Enter runs the marked one."""
    while True:
        ui.clear()
        groups = {}
        for action in actions.all_actions():
            groups.setdefault(action.where(), []).append(action)
        rows, numbered = [], []
        for where, group in groups.items():
            rows.append(section(where))
            for action in group:
                numbered.append(action.id)
                rows.append(item(str(len(numbered)), action.name(), danger=action.danger,
                                 keywords=action.search_words()))
        rows.append(item("0", t("common.back"), keep=True))
        header = [style.title(t("main.search_title")), style.gray(t("main.search_hint")), ""]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        ui.clear()
        actions.run(numbered[int(choice) - 1])
        return


def _git_menu():
    git_menu_module.git_menu(open_search=open_search)


actions.register("run:start", "main.option_start", runner.start_program, path=(PROJECT_AREA,))
actions.register("run:tests", "main.option_tests", runner.run_project_tests, path=(PROJECT_AREA,))
actions.register("git:menu", "main.option_git", _git_menu, path=(PROJECT_AREA,), remember=False)


def project_entries():
    """The project's menu: what was used last first, then the usual options with the same numbers as always."""
    project = P.current
    rows = []
    recent = [actions.get(a) for a in recents.get(project.folder_text)]
    recent = [a for a in recent if a is not None][:3]
    if recent:
        rows.append(section(t("main.recent")))
        rows += [Entry(key=f"recent:{a.id}", label=a.name(), extra=style.gray(a.where()), keywords=a.where())
                 for a in recent]
        rows.append(section(t("main.options")))
    tests = P.folder() / project.tests_folder
    tests_extra = style.gray(str(tests)) if tests.is_dir() else style.red(t("main.missing_folder", path=tests))
    rows += [item("1", t("main.option_start")),
             item("2", t("main.option_tests"), tests_extra),
             item("3", t("main.option_git"), _git_summary()),
             item("4", t("main.option_settings")),
             item("5", t("main.option_search"), style.gray(t("main.search_key"))),
             item("0", t("main.back_to_list"), keep=True)]
    return rows


def _git_summary():
    """A hint of where the project's Git is (branch and unsaved changes) without opening the menu."""
    if not (P.folder() / ".git").exists() or not git_menu_module.shutil.which("git"):
        return ""
    branch = repo.current_branch()
    if repo.has_changes():
        return style.gray(t("main.git_branch_changes", branch=branch))
    return style.gray(t("main.git_branch", branch=branch))


OPTIONS = {"1": "run:start", "2": "run:tests", "3": "git:menu", "4": "settings:menu"}


def project_menu(data):
    """A project's menu, with its own settings (colors, editor, folders, environments...)."""
    project = P.activate(data)
    style.set_enabled(project.use_colors and ui.current().interactive)
    try:
        while True:
            ui.clear()
            header = [style.title(project.name), style.gray(t("main.where", menu=t("common.menu_name"),
                                                               folder=P.folder())), ""]
            choice = ui.menu(project_entries(), header=header, shortcuts={"ctrl+k": "@search"})
            if choice == "0":
                break
            ui.clear()
            if choice == "@search" or choice == "5":
                open_search()
            elif choice.startswith("recent:"):
                actions.run(choice.split(":", 1)[1])
            else:
                actions.run(OPTIONS[choice])
    finally:
        P.deactivate()
        style.set_enabled(ui.current().interactive)


def app_settings():
    """Settings of Pykito Menu itself (not of a project): where it keeps its data and its backups."""
    while True:
        ui.clear()
        header = [style.title(t("main.app_settings_title")), style.gray(t("main.app_settings_intro")), ""]
        rows = [item("1", t("main.open_data_folder"), style.gray(str(store.data_folder()))),
                item("2", t("main.open_backups_folder"), style.gray(str(store.backups_folder()))),
                item("0", t("main.back_to_list"), keep=True)]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        folder = store.data_folder() if choice == "1" else store.backups_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)  # it may not exist yet (no backups yet)
        except OSError as error:
            ui.say(style.red(t("main.folder_create_failed", error=error)))
            ui.pause()
            continue
        if not open_in_explorer(folder):
            ui.pause()


def choose_project():
    """The list of projects. Returns a project, ("remove", project), "new", "tools", "app_settings" or "exit"."""
    ui.clear()
    screen = ProjectListScreen(P.projects)
    if ui.current().full_screen:
        return ui.run(screen)
    return plain_project_list(screen)


def main_loop():
    warning = P.load()
    if warning:
        ui.say(style.yellow(warning))
        ui.pause(t("common.press_enter_continue"))
    while True:
        while not P.projects:  # the first time (or after removing all): welcome and first project
            if wizard.add_project(first=True) == "exit":
                return
        choice = choose_project()
        if choice == "exit":
            return
        if choice == "new":
            wizard.add_project(first=False)
        elif choice == "app_settings":
            app_settings()
        elif choice == "tools":
            tests_menu.tools_menu()
        elif isinstance(choice, tuple):
            wizard.remove(choice[1])
        else:
            if not Path(choice["carpeta"]).is_dir() and not wizard.relocate(choice):
                continue
            project_menu(choice)


def main(terminal_factory=None):
    """Opens the menu: a full screen with the mouse when the console allows it, plain text otherwise. The
    terminal is left exactly as it was when the program ends, also after an error or Ctrl+C."""
    from menu.term.factory import open_terminal
    from menu.ui.session import Session
    i18n.load()
    terminal = (terminal_factory or open_terminal)()
    session = Session(terminal)
    ui.use(session)
    style.set_enabled(session.interactive)
    if terminal is not None:
        terminal.start()
    try:
        main_loop()
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        if terminal is not None:
            terminal.stop()
    print(t("common.goodbye"))
