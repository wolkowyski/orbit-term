"""Python's virtual environments: the ones the project has, creating one, and which one a task uses."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from orbit import constants as C
from orbit import stacks, ui
from orbit.core import project as P
from orbit.core import python as interpreter
from orbit.core import validators as V
from orbit.git.repo import ensure_gitignore
from orbit.i18n import t
from orbit.ui import programs, style
from orbit.ui.dialogs import Button
from orbit.ui.menu_screen import back, item, numbered

USUAL_FOLDERS = (".venv", "venv", "env")
CANCELLED = object()  # the user did not want to choose an environment


def folder_of(environment):
    return P.folder() / environment["folder"]  # a full path is used as it is


def programs_of(folder):
    return Path(folder) / ("Scripts" if os.name == "nt" else "bin")


def python_of(folder):
    return programs_of(folder) / ("python.exe" if os.name == "nt" else "python")


def environments(inside=""):
    """The project's environments that exist: the ones in its settings, or the ones in the usual folders (also of the
    folder a task runs in)."""
    saved = [e for e in P.current.environments if python_of(folder_of(e)).is_file()]
    if saved:
        return saved
    places = [f"{inside}/{name}" for name in USUAL_FOLDERS] if inside else []
    return [
        {"name": place, "folder": place, "binding": ""}
        for place in [*places, *USUAL_FOLDERS]
        if python_of(P.folder() / place).is_file()
    ]


def for_task(task):
    """The environment a task runs with, None (the computer's own programs) or CANCELLED."""
    found = environments(task.folder)
    if len(found) < 2 or task.kind not in (stacks.START, stacks.TEST):
        return found[0] if found else None
    rows = [*numbered((e["name"], e["folder"]) for e in found), back(t("common.cancel"))]
    choice = ui.menu(rows, header=[style.head(P.current.name, t("venv.which"))], numbers=True)
    ui.clear()
    return CANCELLED if choice == "0" else found[int(choice) - 1]


# --------------------------------------------------------------------------- creating one


def installed_pythons():
    """{version: command} of the Pythons of this computer, the newest first."""
    found = {}
    if not interpreter.STANDALONE:
        found[f"{sys.version_info.major}.{sys.version_info.minor}"] = [sys.executable]
    if os.name == "nt" and shutil.which("py"):
        listing = subprocess.run(["py", "-0"], capture_output=True, text=True, errors="replace").stdout
        for version in re.findall(r"-(?:V:)?(3\.\d+)(?:-64)?\s", listing + " "):
            found.setdefault(version, ["py", f"-{version}"])
    for minor in range(6, 30):
        path = shutil.which(f"python3.{minor}")
        if path:
            found.setdefault(f"3.{minor}", [path])
    return dict(sorted(found.items(), key=lambda pair: -int(pair[0].split(".")[1])))


def create_and_register():
    """Creates an environment in the open project and adds it to its settings. Returns it, or None."""
    used = {e["folder"] for e in P.current.environments}
    free = next(
        name
        for name in (".venv", *(f".venv{n}" for n in range(2, 100)))
        if name not in used and not (P.folder() / name).exists()
    )
    key, folder = ui.dialog(
        t("venv.create_new"),
        [t("venv.folder_question")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("venv.folder_field"),
        value=free,
        esc="no",
        validate=lambda value: V.environment_folder_name(value, used),
    )
    if key != "ok":
        return None
    pythons = installed_pythons()
    choice = ui.menu(
        [*numbered(f"Python {version}" for version in pythons), back(t("common.cancel"))],
        header=[style.head(P.current.name, t("venv.which_python"))],
        numbers=True,
    )
    if choice == "0":
        return None
    version = list(pythons)[int(choice) - 1]
    key, packages = ui.dialog(
        t("venv.create_new"),
        [t("venv.packages_question"), (t("venv.packages_hint"), "gray")],
        [Button(t("venv.create"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("venv.packages_field"),
        esc="no",
    )
    if key != "ok":
        return None
    packages = packages.replace(",", " ").split()
    ui.clear()
    created = _create(folder, pythons[version], packages)
    if created:
        binding = next((qt for qt, name in C.QT_BINDINGS.items() if name.lower() in map(str.lower, packages)), "")
        environment = {
            "name": f"Python {version}" + (f" · {C.QT_BINDINGS[binding]}" if binding else ""),
            "folder": folder,
            "binding": binding,
        }
        _keep_out_of_git(environment)
        try:
            P.current.set("environments", [*P.current.environments, environment])
            return environment
        except OSError as error:
            ui.say(style.red(t("settings.save_failed", error=error)))
    return None


def _create(folder, python, packages):
    """True if the environment is there at the end, even if some package could not be installed."""
    if not _run([*python, "-m", "venv", folder]):
        ui.say(style.red(t("venv.create_failed")))
        return False
    pip = [str(python_of(P.folder() / folder)), "-m", "pip", "install"]
    if (P.folder() / "requirements.txt").is_file() and not _run([*pip, "-r", "requirements.txt"]):
        ui.say(style.yellow(t("venv.requirements_failed")))
    if packages and not _run([*pip, *packages]):
        ui.say(style.yellow(t("venv.package_failed", package=", ".join(packages))))
    ui.say(style.green(t("venv.created", folder=folder)))
    return True


def _run(command):
    try:
        process = programs.start(command, P.folder())
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
        return False
    header = [style.gray("$ " + subprocess.list2cmdline(command))]
    stopped = ui.watch_process(process, header=header, close_when_done=True)
    return process.wait() == 0 and not stopped


def _keep_out_of_git(environment):
    added, warning = ensure_gitignore(P.folder(), [environment])
    if added:
        ui.say(style.gray(t("venv.gitignore_added", names=", ".join(added))))
    if warning:
        ui.say(style.yellow(warning))


# --------------------------------------------------------------------------- the list in the settings


def environments_menu():
    """The project's environments: create one, change its folder or take it out of the list (the folder on disk is
    not deleted)."""
    while True:
        ui.clear()
        saved = [dict(e) for e in P.current.environments]
        rows = [*numbered((e["name"], _state(e)) for e in saved), item("+", t("venv.create_new"), foot=True), back()]
        header = [style.head(P.current.name, t("settings.environments")), style.gray(t("venv.menu_intro")), ""]
        choice = ui.menu(rows, header=header, numbers=True)
        if choice == "0":
            return
        ui.clear()
        if choice == "+":
            create_and_register()
            ui.pause_if_unseen()
            continue
        chosen = saved[int(choice) - 1]
        what = ui.choose(
            f"{chosen['name']}  ({chosen['folder']})",
            [t("venv.change_folder"), t("venv.take_out"), t("common.back")],
            initial=2,
        )
        if what == 0:
            folder = ui.ask(t("venv.new_folder_question"), V.simple_name, value=chosen["folder"])
            if not folder:
                continue
            chosen["folder"] = folder
        elif what == 1:
            saved.remove(chosen)
        else:
            continue
        try:
            P.current.set("environments", saved)
        except OSError as error:
            ui.say(style.red(t("settings.save_failed", error=error)))
            ui.pause()


def _state(environment):
    if python_of(folder_of(environment)).is_file():
        return environment["folder"]
    return style.red(t("venv.missing", folder=environment["folder"]))
