"""The program: the list of projects, each project's menu and the general search."""

from orbit import actions, app_settings, catalog, i18n, ui
from orbit.constants import env
from orbit.core import preferences, recents, test_results
from orbit.core import project as P
from orbit.home import HomeScreen, Reader, in_order, plain_home
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import Entry, MenuScreen, back, item, section

NO_SPLASH = "NO_SPLASH"  # ORBIT_NO_SPLASH


def search_everything():
    """Ctrl+K: every action of the project. What was used last and what is used most are in view, and typing looks among
    all of them. It is one more screen: after an action one is here again, with what was typed."""
    typed = focus = ""
    while True:
        ui.clear()
        header = [style.head(P.current.name, t("main.search_title"))]
        choice, typed = _searched([*_actions_to_find(), back()], header, typed, focus)
        if choice == "0" or not P.folder().is_dir():
            return
        focus = choice
        ui.clear()
        actions.run(choice)


def _searched(rows, header, typed, focus):
    """(what was chosen, what was typed to find it)."""
    if not ui.current().full_screen:
        return ui.menu(rows, header=header), ""
    screen = MenuScreen(rows, header=header, focus=focus, typed=typed)
    return ui.current().show_menu(screen), screen.typed


def _actions_to_find():
    recent = [action.id for action in _recent()]
    rows = [section(t("main.recent"))] if recent else []
    rows += [_found(actions.get(action_id)) for action_id in recent]
    groups = {}
    for action in actions.offered():
        if action.id != "search:menu" and action.id not in recent:
            groups.setdefault(action.where(), []).append(action)
    for where, group in groups.items():
        hidden = where != t("main.area")
        rows += [section(where, hidden=hidden), *(_found(action, hidden) for action in group)]
    return rows


def _found(action, hidden=False):
    about, words = action.about(), action.search_words()
    return Entry(key=action.id, label=action.name(), danger=action.danger, keywords=words, about=about, hidden=hidden)


def _recent():
    found = map(actions.get, recents.get(P.current.folder_text))
    return [action for action in found if action is not None][:3]


def _options(status):
    """The menu of the project: [(title, [(action, its name here, what is said beside it)])]. What is done every day
    with Git is here too, next to how much there is to save, to upload and to bring."""
    from orbit.core import notes
    from orbit.project import runner, running

    pending = len(notes.pending(P.current.folder_text))
    git = []
    if status.has_git:
        git = [
            ("git:commit", "main.commit", style.yellow(f"● {status.changes}") if status.changes else ""),
            ("git:upload", "main.upload", style.cyan(f"↑{status.ahead}") if status.ahead else ""),
            ("git:download", "main.download", style.red(f"↓{status.behind}") if status.behind else ""),
            ("git:menu", "main.option_git", status.branch),
        ]
    commands = len(status.tasks) + len(P.current.commands)
    start = runner.beside(runner.start_task(status.tasks))
    if running.of(P.current.folder_text):
        start = style.green("● " + t("run.is_running"))
    cards = [
        (
            "main.section_work",
            [
                ("run:start", "main.option_start", start),
                ("run:tests", "main.option_tests", runner.beside(runner.tests_task(status.tasks))),
                ("run:commands", "main.option_commands", str(commands) if commands else ""),
                ("open:menu", "main.option_open", ""),
            ],
        ),
        ("git.menu_name", git),
        (
            "main.area",
            [
                ("code:menu", "main.option_code", ""),
                ("deps:menu", "main.option_deps", ""),
                ("notes:open", "main.option_notes", style.yellow(str(pending)) if pending else ""),
                ("settings:menu", "main.option_settings", ""),
            ],
        ),
    ]
    return [(title, options) for title, options in cards if options]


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
            rows = []
            for title, options in _options(status):
                rows.append(section(t(title)))
                for action_id, label, extra in options:
                    rows.append(item(action_id, t(label), extra, about=actions.get(action_id).about()))
            if not status.has_git:
                rows.append(Entry(key="git:menu", label=t("main.start_git"), foot=True))
            if status.tests and not status.tests[0]:
                rows.append(Entry(key="@forget", label=t("main.forget_tests"), foot=True))
            rows += [Entry(key="@search", label=t("main.search_title"), foot=True), back()]
            choice = ui.menu(
                rows,
                header=[style.head(project.name), panel.Board(status, P.folder())],
                focus=focus,
                shortcuts={"ctrl+k": "@search", "f5": "@again"},  # they are in the help
                keys_help=t("main.help_bar"),
                folds=True,
                numbers=True,
                values=True,
                beside=True,
            )
            if choice == "0":
                break
            focus = choice
            ui.clear()
            if choice == "@search":
                search_everything()
            elif choice == "@forget":
                test_results.forget(P.current.folder_text)
            elif choice != "@again":
                actions.run(choice)
    finally:
        P.deactivate()
        style.set_enabled(ui.current().colors)


def open_project(data):
    """Opens a project; if its folder is not there any more, asks where it is now."""
    from orbit.project import wizard

    if P.Project(data).folder.is_dir() or wizard.relocate(data):
        project_menu(data)


def main_loop(first=None, warning=""):
    """`first`: a project to open before showing the list. `warning`: what was found when reading the projects."""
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
        screen = HomeScreen(P.projects, focus, ui.current().take_notice())
        choice, project = ui.current().run_home(screen) if ui.current().full_screen else plain_home(screen)
        focus = project
        ui.clear()
        if choice == "exit":
            return
        if choice == "open":
            open_project(project)
        else:
            focus = _run_from_home(choice, project) or focus


def _run_from_home(choice, project):
    """Returns the project to mark afterwards, if it is another one."""
    from orbit import tools_menu
    from orbit.project import activity, wizard

    do = {
        "add": wizard.add_project,
        "scan": wizard.scan_folder,
        "clone": wizard.clone_project,
        "activity": activity.show,
        "tools": tools_menu.tools_menu,
        "settings": app_settings.app_settings,
        "search": search_from_home,
        "remove": lambda: wizard.remove(project),
        "favorite": lambda: P.Project(project).set("favorite", not project["favorite"]),
    }[choice]
    return actions.safely(do)


def search_from_home():
    """Ctrl+K in the list: any project, and what Orbit itself can do."""
    typed = focus = ""
    while True:
        rows = [section(t("list.your_projects"))]
        rows += [Entry(key=f"open:{n}", label=p["name"], extra=p["folder"]) for n, p in enumerate(P.projects)]
        rows.append(section(t("common.menu_name")))
        rows += [
            Entry(key=key, label=t(f"list.{key}"), about=i18n.about(f"home:{key}"))
            for key in ("add", "scan", "clone", "activity", "tools", "settings")
        ]
        choice, typed = _searched([*rows, back()], [style.head(t("main.search_title"))], typed, focus)
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice.startswith("open:"):
            open_project(P.projects[int(choice.partition(":")[2])])
        else:
            _run_from_home(choice, None)
        ui.clear()


def _clean_up_trash():
    from orbit.core import trash

    try:
        if trash.expired():
            from orbit.git import trash_menu

            trash_menu.clean_up()
    except OSError:
        pass  # an old entry stays one more day; nothing else depends on it


def _not_twice(instance):
    """Orbit is already open: both can be used, but one may only have forgotten the other. False if this one has to
    close."""
    from orbit.project.status import ago
    from orbit.ui.dialogs import Button

    others = instance.others()
    if not others or not ui.current().full_screen:
        return True
    said = [t("main.already_open", n=len(others), when=ago(others[0][1])), "", (t("main.already_open_hint"), "hint")]
    buttons = [
        Button(t("main.use_both"), "both"),
        Button(t("main.close_other", n=len(others)), "other"),
        Button(t("list.exit"), "exit"),
    ]
    key, _ = ui.dialog(t("main.already_open_title"), said, buttons, esc="both")
    if key == "other":
        for path, _ in others:
            instance.ask_to_close(path)
    return key != "exit"


def main(terminal_factory=None, first=None):
    """Opens Orbit: a full screen with the mouse when the console allows it, plain text otherwise. The terminal is
    left exactly as it was when the program ends, also after an error or Ctrl+C."""
    from orbit import report
    from orbit.core.instances import Instance
    from orbit.project import running
    from orbit.term.factory import open_terminal
    from orbit.ui.dock import Dock
    from orbit.ui.session import Session

    catalog.load()
    preferences.load()
    i18n.load(env("LANG") or preferences.get("language") or None)
    style.set_depth(style.color_depth())
    style.use_theme(preferences.get("theme") or None)
    terminal = (terminal_factory or open_terminal)()
    session = Session(terminal)
    ui.use(session)
    app_settings.apply()
    style.set_enabled(session.colors)
    if terminal is not None:
        session.painter.dock = Dock(running.Source())
        terminal.start()
        if found := terminal.colors():
            style.learn(*found)
    warning = P.load()
    instance = Instance()
    report.forget_old_error()
    try:
        if terminal is not None:
            session.painter.is_over = instance.was_asked_to_close
        if not _not_twice(instance):
            return
        opens = preferences.get("logo") and preferences.get("opening_animation") and not env(NO_SPLASH)
        if session.full_screen and opens:
            from orbit.ui.splash import Splash

            session.run(Splash(Reader(in_order(P.projects)), preferences.get("opening_waits")))
        main_loop(first, warning)
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        if terminal is not None:
            terminal.stop()
        running.forget_everything()
        instance.leave()
    print(t("common.goodbye"))
