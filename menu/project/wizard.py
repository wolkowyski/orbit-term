"""Adding a project (step by step, with a way back on every screen), moving it and removing it from the list."""
import os

from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.core import store
from menu.core import validators as V
from menu.i18n import t
from menu.project import venvs
from menu.ui import style
from menu.ui.dialogs import Button


def add_project(first):
    """The questions to add a project: name, folder, releases folder, tests folder, separate terminal and
    virtual environments. Every screen has a button to go back (on the first one, to cancel; Esc does the
    same). The environments are created at the end, when everything is answered, so going back never leaves
    anything half done. Returns the saved project; None if cancelled; or "exit" if the first screen of the
    very first time was cancelled (there are no projects yet, so there is nowhere to go back)."""
    data = {}
    name_title = t("common.menu_name")

    def step_name():
        if first:
            intro = [t("wizard.welcome"), (t("wizard.welcome_sub"), "gray"), "", t("wizard.first_question"),
                     (t("wizard.add_more_later"), "gray")]
        else:
            intro = [t("wizard.new_intro"), "", t("wizard.new_question")]
        key, name = ui.dialog(name_title, intro,
                              [Button(t("common.continue"), "ok", True),
                               Button(t("wizard.exit") if first else t("common.cancel"), "cancel"),
                               Button(t("wizard.from_github"), "clone")],
                              field=t("wizard.name_field"), value=data.get("name", ""), validate=V.project_name,
                              esc="cancel", rows=(2, 1))
        if key == "cancel":
            return "cancel"
        if key == "clone":
            from menu.git import sync
            cloned = sync.clone(C.MENU_ROOT.parent)
            if not cloned:
                return "again"
            data["name"], data["folder"] = cloned
            try:
                V.project_name(data["name"])
            except ValueError:
                return "again"   # another project has that name: this one is asked for, with the folder kept
            return "cloned"
        data["name"] = name
        return "ok"

    def step_folder():
        used = {os.path.normcase(os.path.abspath(p["carpeta"])) for p in P.projects}
        suggested = str(C.MENU_ROOT.parent)
        if os.path.normcase(suggested) in used:
            suggested = ""
        key, folder = ui.dialog(name_title,
                                [t("wizard.saved_as", name=data["name"]), "", t("wizard.folder_question"),
                                 (t("wizard.write_or_paste"), "gray")],
                                [Button(t("common.continue"), "ok", True), Button(t("venv.back"), "back")],
                                field=t("wizard.folder_field"), value=data.get("folder", suggested),
                                validate=V.project_folder, esc="back")
        if key == "back":
            return "back"
        data["folder"] = folder
        return "ok"

    def step_releases():
        key, releases = ui.dialog(name_title,
                                  [t("wizard.releases_question"), "", (t("wizard.releases_hint"), "gray")],
                                  [Button(t("common.continue"), "ok", True), Button(t("wizard.skip"), "skip"),
                                   Button(t("venv.back"), "back")],
                                  field=t("wizard.releases_field"), value=data.get("releases", ""),
                                  validate=V.required_releases_folder, esc="back")
        if key == "back":
            return "back"
        data["releases"] = "" if key == "skip" else releases
        return "ok"

    def step_tests():
        key, tests = ui.dialog(name_title,
                               [t("wizard.tests_question"), (t("wizard.tests_hint", default=C.DEFAULT_TESTS_FOLDER),
                                                             "gray")],
                               [Button(t("common.continue"), "ok", True), Button(t("venv.back"), "back")],
                               field=t("wizard.tests_field"), value=data.get("tests", C.DEFAULT_TESTS_FOLDER),
                               validate=lambda value: V.tests_folder(value, base=data["folder"]), esc="back")
        if key == "back":
            return "back"
        data["tests"] = tests
        return "ok"

    def step_terminal():
        key, _ = ui.dialog(name_title,
                           [t("wizard.terminal_question"), (t("wizard.terminal_hint"), "gray")],
                           [Button(t("common.yes"), "yes"), Button(t("common.no"), "no"),
                            Button(t("venv.back"), "back")],
                           esc="back", shortcuts={t("common.yes_key"): 0, t("common.no_key"): 1}, initial_focus=0 if data.get("terminal") else 1,
                           rows=(2, 1))
        if key == "back":
            return "back"
        data["terminal"] = key == "yes"
        return "ok"

    def step_environments():
        planned = venvs.plan(data["folder"], [])
        if planned == "back":
            return "back"
        data["plan"] = planned
        return "ok"

    steps = [step_name, step_folder, step_releases, step_tests, step_terminal, step_environments]
    i = 0
    while i < len(steps):
        result = steps[i]()
        if result == "ok":
            i += 1
        elif result == "again":
            continue
        elif result == "cloned":  # name and folder come from the cloned project
            i = steps.index(step_releases)
        elif result == "back":
            i -= 1
        else:  # "cancel" exists only on the first screen
            return "exit" if first else None
    environments = venvs.create_planned(data["folder"], data["plan"], [])
    project = store.new_project(data["name"], data["folder"], releases=data["releases"], tests=data["tests"],
                                environments=environments, separate=data["terminal"])
    P.projects.append(project)
    try:
        P.save()
    except OSError as error:
        P.projects.remove(project)
        ui.say(style.red(t("wizard.save_failed", error=error)))
        ui.pause()
        return None
    return project


def relocate(project):
    """The project's folder no longer exists (moved?). Lets the user type the new one. True if fixed."""
    key, folder = ui.dialog(t("common.menu_name"),
                            [(t("wizard.folder_missing", name=project["nombre"]), "yellow"), (project["carpeta"], "gray"),
                             "", t("wizard.moved_question")],
                            [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "cancel")],
                            field=t("wizard.folder_field"),
                            validate=lambda value: V.project_folder(value, except_for=project), esc="cancel")
    if key != "ok":
        return False
    try:
        P.Project(project).set("folder_text", str(folder))
    except OSError as error:
        ui.say(style.red(t("wizard.save_failed_short", error=error)))
        ui.pause()
        return False
    return True


def remove(project):
    """Asks and removes the project from the list. Only its entry in proyectos.json goes away: its files, Git
    repository and virtual environments are not touched."""
    if not ui.yes_no(t("common.menu_name"), [t("wizard.remove_question", name=project["nombre"]), "",
                                             (t("wizard.remove_note"), "gray"), (t("wizard.remove_again"), "gray")]):
        return
    index = next(i for i, p in enumerate(P.projects) if p is project)
    P.projects.pop(index)
    try:
        P.save()
    except OSError as error:
        P.projects.insert(index, project)
        ui.say(style.red(t("wizard.save_failed_short", error=error)))
        ui.pause()
