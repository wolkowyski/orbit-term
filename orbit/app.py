"""The program: the list of projects, each project's menu and the general search."""

from orbit import actions, catalog, i18n, ui
from orbit.constants import env
from orbit.core import preferences, recents
from orbit.core import project as P
from orbit.home import HomeScreen, plain_home
from orbit.i18n import t
from orbit.ui import logo, style
from orbit.ui.menu_screen import Entry, back, item, section

NO_SPLASH, NO_TRANSITIONS = "NO_SPLASH", "NO_TRANSITIONS"  # ORBIT_NO_SPLASH, ORBIT_NO_TRANSITIONS


def search_everything():
    """Ctrl+K: every action of the project in one list. Typing filters it; Enter runs the marked one."""
    ui.clear()
    groups = {}
    for action in actions.offered():
        if action.id == "search:menu":
            continue
        groups.setdefault(action.where(), []).append(action)
    rows = []
    for where, group in groups.items():
        rows.append(section(where))
        rows += [
            Entry(key=a.id, label=a.name(), danger=a.danger, keywords=a.search_words(), about=a.about()) for a in group
        ]
    rows.append(back())
    header = [style.head(P.current.name, t("main.search_title")), style.gray(t("main.search_hint")), ""]
    choice = ui.menu(rows, header=header)
    if choice != "0":
        ui.clear()
        actions.run(choice)


# The project's menu: (action, what to say beside it, a function of the project's state)
def _options(status):
    from orbit.core import notes
    from orbit.project import runner

    pending = len(notes.pending(P.current.folder_text))
    return [
        ("run:start", runner.shown(runner.start_task(status.tasks))),
        ("run:tests", runner.shown(runner.tests_task(status.tasks))),
        ("run:commands", t("main.commands_found", n=len(status.tasks) + len(P.current.commands))),
        ("git:menu", status.branch if status.has_git else t("main.no_git")),
        ("code:menu", ""),
        ("deps:menu", ""),
        ("notes:open", t("main.notes_pending", n=pending) if pending else ""),
        ("open:menu", ""),
        ("settings:menu", ""),
        ("search:menu", "Ctrl+K"),
    ]


def project_menu(data):
    """A project's menu, with its state on top."""
    from orbit.project import status as state
    from orbit.ui import panel

    project = P.activate(data)
    style.set_enabled(project.use_colors and ui.current().colors)
    recents.opened(project.folder_text)
    focus = None
    try:
        while P.folder().is_dir():  # moved or deleted while it was open: back to the list, that asks where it is
            ui.clear()
            status = state.read(data)
            options = _options(status)
            rows = [section(t("main.what_to_do"))]
            for n, (action_id, extra) in enumerate(options, 1):
                action = actions.get(action_id)
                rows.append(item(str(n), action.name(), extra, about=action.about()))
            recent = [a for a in map(actions.get, recents.get(project.folder_text)) if a is not None][:3]
            if recent:
                rows.append(section(t("main.recent")))
                rows += [
                    Entry(key=f"recent:{a.id}", label=a.name(), extra=a.where(), keywords=a.where()) for a in recent
                ]
            rows.append(back(t("main.back_to_list")))
            board = panel.Board(status, P.folder())
            choice = ui.menu(
                rows,
                header=[style.head(project.name, right=panel.about(status)), board],
                focus=focus,
                shortcuts={"ctrl+k": "@search", "f5": "@again"},
                help_bar=t("main.help_bar"),
                folds=True,
            )
            if choice == "0":
                break
            focus = choice
            ui.clear()
            if choice == "@search":
                search_everything()
            elif choice.startswith("recent:"):
                actions.run(choice.partition(":")[2])
            elif choice != "@again":
                actions.run(options[int(choice) - 1][0])
    finally:
        P.deactivate()
        style.set_enabled(ui.current().colors)


def open_project(data):
    """Opens a project; if its folder is not there any more, asks where it is now."""
    from orbit.project import wizard

    if P.Project(data).folder.is_dir() or wizard.relocate(data):
        project_menu(data)


def main_loop(first=None):
    """`first`: a project to open before showing the list."""
    warning = P.load()
    _clean_up_trash()
    if warning:
        ui.say(style.yellow(warning))
        ui.pause(t("common.press_enter_continue"))
    if first:
        open_project(first)
    focus = None
    while True:
        P.reload_if_changed()
        ui.clear()
        screen = HomeScreen(P.projects, focus)
        choice, project = ui.current().run_home(screen) if ui.current().full_screen else plain_home(screen)
        focus = project
        ui.clear()
        if choice == "exit":
            return
        if choice == "open":
            open_project(project)
        else:
            _run_from_home(choice, project)


def _run_from_home(choice, project):
    from orbit import app_settings, tools_menu
    from orbit.project import activity, wizard

    {
        "add": wizard.add_project,
        "scan": wizard.scan_folder,
        "clone": wizard.clone_project,
        "activity": activity.show,
        "tools": tools_menu.tools_menu,
        "settings": app_settings.app_settings,
        "search": search_from_home,
        "remove": lambda: wizard.remove(project),
        "favorite": lambda: P.Project(project).set("favorite", not project["favorito"]),
    }[choice]()
    ui.pause_if_unseen()


def search_from_home():
    """Ctrl+K in the list: any project, and what Orbit itself can do."""
    rows = [section(t("list.your_projects"))]
    rows += [Entry(key=f"open:{n}", label=p["nombre"], extra=p["carpeta"]) for n, p in enumerate(P.projects)]
    rows.append(section(t("common.menu_name")))
    rows += [
        Entry(key=key, label=t(f"list.{key}"), about=t(f"about.home:{key}"))
        for key in ("add", "scan", "clone", "activity", "tools", "settings")
    ]
    rows.append(back())
    header = [style.head(t("main.search_title")), style.gray(t("main.search_hint")), ""]
    choice = ui.menu(rows, header=header)
    ui.clear()
    if choice.startswith("open:"):
        open_project(P.projects[int(choice.partition(":")[2])])
    elif choice != "0":
        _run_from_home(choice, None)


def _clean_up_trash():
    from orbit.core import trash

    try:
        if trash.expired():
            from orbit.git import trash_menu

            trash_menu.clean_up()
    except OSError:
        pass  # an old entry stays one more day; nothing else depends on it


def main(terminal_factory=None, first=None):
    """Opens Orbit: a full screen with the mouse when the console allows it, plain text otherwise. The terminal is
    left exactly as it was when the program ends, also after an error or Ctrl+C."""
    from orbit.term.factory import open_terminal
    from orbit.ui.session import Session

    catalog.load()
    preferences.load()
    i18n.load(env("LANG") or preferences.get("idioma") or None)
    style.set_depth(style.color_depth())
    style.use_theme(preferences.get("tema") or style.first_theme())
    terminal = (terminal_factory or open_terminal)()
    session = Session(terminal)
    session.slides = preferences.get("transiciones") and not env(NO_TRANSITIONS)
    ui.use(session)
    style.set_enabled(session.colors)
    if terminal is not None:
        logo.plain = terminal.signs is not None
        terminal.start()
        if found := terminal.colors():
            style.learn(*found)
    try:
        if session.full_screen and preferences.get("inicio_animado") and not env(NO_SPLASH):
            from orbit.ui.splash import Splash

            session.run(Splash())
        main_loop(first)
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        if terminal is not None:
            terminal.stop()
    print(t("common.goodbye"))
