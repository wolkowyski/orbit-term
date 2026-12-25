"""Adding projects (one, all the ones of a folder, or one from GitHub), moving one and removing it from the list.
Orbit finds out by itself what each project is made with, so only the folder has to be said."""

import os
from pathlib import Path

from orbit import constants as C
from orbit import stacks, ui
from orbit.core import project as P
from orbit.core import store
from orbit.core import validators as V
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.dialogs import Button

DEEPEST = 3  # levels a folder is searched
MOST_FOUND = 200


def named(folder, others=()):
    """A new project with its folder's name, or that name and a number if another project has it."""
    taken = {p["nombre"].casefold() for p in [*P.projects, *others]}
    name = Path(folder).name or str(folder)
    names = (name if n == 1 else f"{name} {n}" for n in range(1, 10_000))
    return store.new_project(next(n for n in names if n.casefold() not in taken), folder)


def _save(new):
    """Adds the projects to the list. True if they could be saved."""
    P.projects.extend(new)
    try:
        P.save()
        return True
    except OSError as error:
        del P.projects[-len(new) :]
        ui.say(style.red(t("wizard.save_failed", error=error)))
        return False


def suggested_folder():
    """Where to start looking: beside the last project, or beside Orbit, or the user's own folder."""
    if P.projects:
        return str(Path(P.projects[-1]["carpeta"]).parent)
    parent = C.PROGRAM_ROOT.parent
    return str(parent if "site-packages" not in str(C.PROGRAM_ROOT) else Path.home())


def add_project():
    key, folder = ui.dialog(
        t("list.add"),
        [t("wizard.folder_question"), (t("wizard.finds_out"), "gray")],
        [Button(t("wizard.add"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("wizard.folder_field"),
        value=suggested_folder(),
        validate=V.project_folder,
        esc="no",
    )
    if key == "ok":
        add_folder(folder)


def add_folder(folder):
    """Adds a folder as a project and says what was found in it. Returns the project, or None."""
    project = named(folder)
    if not _save([project]):
        return None
    look = stacks.look(folder)
    ui.say(style.green(t("wizard.added", name=project["nombre"])))
    if look.stacks:
        ui.say(t("wizard.found", stacks=", ".join(s.name for s in look.stacks), n=len(look.tasks)))
    return project


def find_projects(root):
    """The folders under `root` that look like a project and are not in the list yet. What is inside a project is
    not another one."""
    known = {os.path.normcase(p["carpeta"]) for p in P.projects}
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
    """Finds every project of a folder and lets the user choose which ones to add."""
    key, root = ui.dialog(
        t("list.scan"),
        [t("wizard.scan_question"), (t("wizard.scan_hint"), "gray")],
        [Button(t("wizard.scan"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("wizard.folder_field"),
        value=suggested_folder(),
        validate=V.plain_existing_folder,
        esc="no",
    )
    if key != "ok":
        return
    found = find_projects(root)
    if not found:
        ui.say(t("wizard.nothing_found", folder=root))
        return
    stack_names = [look.main().name if look.main() else "" for look in map(stacks.look, found)]
    chosen = ui.check(
        [(folder.relative_to(root).as_posix(), stack) for folder, stack in zip(found, stack_names, strict=True)],
        lambda n: t("wizard.add_these", n=n),
        header=[style.head(t("list.scan"))],
    )
    if not chosen:
        return
    new = []
    for i in chosen:
        new.append(named(found[i], new))
    if _save(new):
        ui.say(style.green(t("wizard.added_many", n=len(new))))


def clone_project():
    """Brings a project from GitHub (or any server) and adds it."""
    from orbit.git import sync

    folder = sync.clone(suggested_folder())
    if folder:
        add_folder(folder)


def relocate(project):
    """The project's folder no longer exists (moved?). Lets the user type the new one. True if fixed."""
    key, folder = ui.dialog(
        project["nombre"],
        [
            (t("wizard.folder_missing", name=project["nombre"]), "yellow"),
            (project["carpeta"], "gray"),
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
    """Asks and removes the project from the list. Only its entry in proyectos.json goes away: its files, Git
    repository and virtual environments are not touched."""
    if not ui.yes_no(
        t("list.remove"), [t("wizard.remove_question", name=project["nombre"]), "", (t("wizard.remove_note"), "gray")]
    ):
        return
    index = next(i for i, p in enumerate(P.projects) if p is project)
    P.projects.pop(index)
    try:
        P.save()
    except OSError as error:
        P.projects.insert(index, project)
        ui.say(style.red(t("wizard.save_failed", error=error)))
