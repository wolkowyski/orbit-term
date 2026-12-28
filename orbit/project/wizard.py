"""Adding projects (one, all the ones of a folder, or one from GitHub), moving one and removing it from the list.
Orbit finds out by itself what each project is made with, so only the folder has to be said; who prefers to decide
everything is asked step by step."""

import os
import shutil
from pathlib import Path

from orbit import constants as C
from orbit import stacks, ui
from orbit.core import project as P
from orbit.core import store
from orbit.core import validators as V
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.dialogs import Button
from orbit.ui.menu_screen import back, item
from orbit.ui.text import pad, width

EDITORS = {
    "code": "Visual Studio Code",
    "cursor": "Cursor",
    "windsurf": "Windsurf",
    "codium": "VSCodium",
    "zed": "Zed",
    "subl": "Sublime Text",
    "idea": "IntelliJ IDEA",
    "kate": "Kate",
    "nvim": "Neovim",
    "vim": "Vim",
    "hx": "Helix",
    "micro": "Micro",
    "nano": "nano",
}
NEXT, BACK = 1, -1
DEEPEST = 3  # levels a folder is searched
MOST_FOUND = 200


def named(folder, others=()):
    """A new project with its folder's name, or that name and a number if another project has it."""
    taken = {p["name"].casefold() for p in [*P.projects, *others]}
    name = Path(folder).name or str(folder)
    names = (name if n == 1 else f"{name} {n}" for n in range(1, 10_000))
    return store.new_project(next(n for n in names if n.casefold() not in taken), folder)


def _save(new, done):
    """Adds the projects to the list, and says `done`. True if they could be saved."""
    P.projects.extend(new)
    try:
        P.save()
        ui.current().tell(done)
        return True
    except OSError as error:
        del P.projects[-len(new) :]
        ui.say(style.red(t("wizard.save_failed", error=error)))
        return False


def suggested_folder():
    """Where to start looking: beside the last project, or beside Orbit, or the user's own folder."""
    if P.projects:
        return str(Path(P.projects[-1]["folder"]).parent)
    parent = C.PROGRAM_ROOT.parent
    return str(parent if "site-packages" not in str(C.PROGRAM_ROOT) else Path.home())


def add_project():
    key, folder = ui.dialog(
        t("list.add"),
        [t("wizard.folder_question")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("wizard.folder_field"),
        value=suggested_folder(),
        validate=V.project_folder,
        esc="no",
    )
    return offer(folder) if key == "ok" else None


def offer(folder):
    """What was found in a folder. It can be added like that, or deciding each thing. Returns the project, or None."""
    project, look = named(folder), stacks.look(folder)
    while True:
        key, _ = ui.dialog(
            t("list.add"),
            _summary(project, look),
            [Button(t("wizard.add_so"), "ok"), Button(t("wizard.steps"), "steps"), Button(t("common.cancel"), "no")],
            esc="no",
        )
        if key == "ok" or (key == "steps" and decide(project, look)):
            return project if _save([project], t("wizard.added", name=project["name"])) else None
        if key == "no":
            return None


def _summary(project, look):
    """[«Starts with   npm run dev»]: a row for each thing that is known."""
    from orbit.project import runner

    said = [
        ("settings.name", project["name"]),
        ("panel.folder", project["folder"]),
        ("wizard.made_with", ", ".join(stack.name for stack in look.stacks)),
        ("panel.starts_with", project["start"] or runner.shown(look.first(stacks.START))),
        ("wizard.tested_with", project["tests_command"] or runner.shown(look.first(stacks.TEST))),
    ]
    names = max(width(t(name)) for name, _ in said) + 3
    return [
        style.gray(pad(t(name)[:1].upper() + t(name)[1:], names)) + (value or style.gray(t("settings.nothing_found")))
        for name, value in said
    ]


def add_folder(folder):
    """Adds a folder as a project and says what was found in it. Returns the project, or None."""
    project, look = named(folder), stacks.look(folder)
    if not _save([project], t("wizard.added", name=project["name"])):
        return None
    if look.stacks:
        ui.say(t("wizard.found", stacks=", ".join(s.name for s in look.stacks), n=len(look.tasks)))
    return project


# --------------------------------------------------------------------------- step by step


def decide(project, look):
    """Asks one thing after the other, each with what Orbit found as its answer. Going back returns to the one before.
    True if it got to the end."""
    steps, position = (
        (
            (_name, "wizard.ask_name"),
            (_start, "wizard.ask_start"),
            (_tests, "wizard.ask_tests"),
            (_editor, "wizard.ask_editor"),
            (_window, "wizard.ask_window"),
        ),
        0,
    )
    while 0 <= position < len(steps):
        ui.clear()
        step, question = steps[position]
        header = [style.head(t("list.add"), t("wizard.step", n=position + 1, total=len(steps))), t(question), ""]
        position += step(project, look, header)
    return position == len(steps)


def _name(project, _look, header):
    key, name = ui.dialog(
        " · ".join(header[0].crumbs),
        [header[1]],
        [Button(t("wizard.next"), "ok", True), Button(t("common.back"), "no")],
        field=t("settings.name"),
        value=project["name"],
        validate=V.project_name,
        esc="no",
    )
    project["name"] = name if key == "ok" else project["name"]
    return NEXT if key == "ok" else BACK


def _start(project, look, header):
    return _command(project, "start", look, stacks.START, header)


def _tests(project, look, header):
    return _command(project, "tests_command", look, stacks.TEST, header)


def _command(project, field, look, kind, header):
    from orbit.project.commands import pick_command

    command = pick_command(look.tasks, kind, header, project[field])
    if command is None:
        return BACK
    project[field] = command
    return NEXT


def _editor(project, _look, header):
    there = [name for name in EDITORS if shutil.which(name)]
    rows = [item(name, EDITORS[name]) for name in there]
    rows += [item("system", t("wizard.system_editor")), item("type", t("wizard.other_editor")), back()]
    choice = ui.menu(rows, header=header, focus=project["editor"] or "system")
    if choice == "type":
        choice = ui.ask_text(t("settings.editor"), t("settings.editor"), [(t("settings.editor_help"), "hint")]) or "0"
    if choice == "0":
        return BACK
    project["editor"] = "" if choice == "system" else choice
    return NEXT


def _window(project, _look, header):
    rows = [
        item("1", t("wizard.window_here")),
        item("2", t("wizard.window_other"), about=t("settings.separate_terminal_help")),
        back(),
    ]
    choice = ui.menu(rows, header=header, focus="2" if project["separate_terminal"] else "1")
    if choice == "0":
        return BACK
    project["separate_terminal"] = choice == "2"
    return NEXT


# --------------------------------------------------------------------------- several, or from GitHub


def find_projects(root):
    """The folders under `root` that look like a project and are not in the list yet. What is inside a project is
    not another one."""
    known = {os.path.normcase(p["folder"]) for p in P.projects}
    found, level = [], [Path(root)]
    for _ in range(DEEPEST):
        below = []
        for folder in level:
            try:
                inside = sorted(
                    (e for e in folder.iterdir() if e.is_dir() and not e.is_symlink()), key=lambda e: e.name.casefold()
                )
            except OSError:
                continue
            for entry in inside:
                if entry.name.startswith(".") or entry.name in stacks.NOT_OURS:
                    continue
                if not stacks.is_project(entry):
                    below.append(entry)
                elif os.path.normcase(str(entry)) not in known:
                    found.append(entry)
        level = below
    return sorted(found[:MOST_FOUND], key=lambda folder: str(folder).casefold())


def scan_folder():
    """Finds every project of a folder and lets the user choose which ones to add. Returns the first one, or None."""
    key, root = ui.dialog(
        t("list.scan"),
        [t("wizard.scan_question"), (t("wizard.scan_hint"), "hint")],
        [Button(t("wizard.scan"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("wizard.folder_field"),
        value=suggested_folder(),
        validate=V.plain_existing_folder,
        esc="no",
    )
    if key != "ok":
        return None
    looked = ui.wait(t("wizard.looking"), lambda: [(path, stacks.look(path).main()) for path in find_projects(root)])
    if not looked:
        if looked is not None:
            ui.say(t("wizard.nothing_found", folder=root))
        return None
    found, stack_names = [path for path, _ in looked], [stack.name if stack else "" for _, stack in looked]
    chosen = ui.check(
        [(folder.relative_to(root).as_posix(), stack) for folder, stack in zip(found, stack_names, strict=True)],
        lambda n: t("wizard.add_these", n=n),
        header=[style.head(t("list.scan"))],
    )
    if not chosen:
        return None
    new = []
    for i in chosen:
        new.append(named(found[i], new))
    return new[0] if _save(new, t("wizard.added_many", n=len(new))) else None


def clone_project():
    """Brings a project from GitHub (or any server) and adds it."""
    from orbit.git import sync

    folder = sync.clone(suggested_folder())
    return offer(folder) if folder else None


def relocate(project):
    """The project's folder no longer exists (moved?). Lets the user type the new one. True if fixed."""
    key, folder = ui.dialog(
        project["name"],
        [
            (t("wizard.folder_missing", name=project["name"]), "yellow"),
            (project["folder"], "gray"),
            "",
            t("wizard.moved_question"),
        ],
        [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "cancel")],
        field=t("wizard.folder_field"),
        validate=lambda value: V.project_folder(value, except_for=project),
        esc="cancel",
    )
    if key != "ok":
        return False
    try:
        P.Project(project).set("folder_text", str(folder))
        return True
    except OSError as error:
        ui.say(style.red(t("wizard.save_failed", error=error)))
        ui.pause()
        return False


def remove(project):
    """Asks and removes the project from the list. Only its entry in projects.json goes away: its files, Git
    repository and virtual environments are not touched."""
    if not ui.yes_no(
        t("list.remove"), [t("wizard.remove_question", name=project["name"]), "", (t("wizard.remove_note"), "gray")]
    ):
        return
    index = next(i for i, p in enumerate(P.projects) if p is project)
    P.projects.pop(index)
    try:
        P.save()
    except OSError as error:
        P.projects.insert(index, project)
        ui.say(style.red(t("wizard.save_failed", error=error)))
