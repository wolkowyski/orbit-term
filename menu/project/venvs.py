"""Virtual environments: planning which ones to create, creating them and choosing one."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.core import validators as V
from menu.git.repo import ensure_gitignore
from menu.i18n import t
from menu.ui import style
from menu.ui.dialogs import Button
from menu.ui.menu_screen import item


def python_of(folder, base=None):
    """The Python of an environment. If `folder` is a full path it is used as it is."""
    path = (Path(base) if base is not None else P.folder()) / folder
    return path / "Scripts" / "python.exe" if os.name == "nt" else path / "bin" / "python"


def free_folder(existing):
    """The first folder no environment of the project uses yet: .venv, .venv2, .venv3..."""
    used = {e["carpeta"] for e in existing}
    number = 1
    while True:
        name = ".venv" if number == 1 else f".venv{number}"
        if name not in used:
            return name
        number += 1


def python_command(version):
    """The command that starts Python `version` (for example 3.13) as a list, or None if it is not installed."""
    candidates = []
    if os.name == "nt" and shutil.which("py"):
        candidates.append(["py", f"-{version}"])  # the Python launcher for Windows
    if shutil.which(f"python{version}"):
        candidates.append([shutil.which(f"python{version}")])
    if f"{sys.version_info.major}.{sys.version_info.minor}" == version:
        candidates.append([sys.executable])
    for command in candidates:
        try:
            if subprocess.run([*command, "-c", "pass"], capture_output=True).returncode == 0:
                return command
        except OSError:
            continue
    return None


def run_shown(command, base):
    """Runs a command showing what it writes. Returns True if it ended well."""
    header = [style.gray("$ " + " ".join(str(x) for x in command)), ""]
    try:
        process = subprocess.Popen(command, cwd=base, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL)
    except OSError as error:
        ui.say(style.red(t("venv.could_not_run", error=error)))
        return False
    try:
        closed = ui.watch_process(process, header=header, close_when_done=True)
        process.wait()
    except KeyboardInterrupt:
        from menu.ui.session import stop_process
        stop_process(process)
        ui.say(style.red(t("venv.could_not_run", error=t("venv.interrupted"))))
        return False
    return not closed and process.returncode == 0


def create(base, folder, version, binding):
    """Creates an environment in base/folder with that Python. If the project brings its own
    tools/setup_env.py, that one is used (as always). Otherwise it is created with venv, and PySide (if chosen)
    and requirements.txt (if it exists) are installed. Returns True if the environment exists at the end."""
    base = Path(base)
    script = base / "tools" / "setup_env.py"
    if script.is_file() and binding:
        ui.say(style.gray(t("venv.using_setup_env")))
        ui.say("")
        run_shown([sys.executable, str(script), "--qt", binding, "--python", version, "--venv", folder], base)
    else:
        python = python_command(version)
        if python is None:
            ui.say(style.red(t("venv.python_missing", version=version)))
            ui.say(t("venv.python_install_hint"))
            return False
        if not run_shown([*python, "-m", "venv", folder], base):
            ui.say("")
            ui.say(style.red(t("venv.create_failed")))
            return False
        interpreter = str(python_of(folder, base))
        if binding:
            package = C.BINDINGS[binding][0]
            if not run_shown([interpreter, "-m", "pip", "install", package], base):
                ui.say("")
                ui.say(style.yellow(t("venv.package_failed", package=package)))
        requirements = base / "requirements.txt"
        if requirements.is_file() and not run_shown([interpreter, "-m", "pip", "install", "-r", str(requirements)],
                                                    base):
            ui.say("")
            ui.say(style.yellow(t("venv.requirements_failed")))
    if python_of(folder, base).is_file():
        ui.say("")
        ui.say(style.green(t("venv.created")))
        return True
    ui.say("")
    ui.say(style.red(t("venv.create_failed")))
    return False


def unique_name(binding, folder, used):
    """The name the environment shows in the lists (PySide6, PySide2, Python); the folder is added when another
    one already has that name."""
    name = C.BINDINGS[binding][0]
    return f"{name} ({folder})" if name in used else name


def plan(base, existing, no_label=None, intro=None):
    """Asks which environments to create, the folder name of each one and which Python (the recommended one is
    already typed). Creates nothing yet. Returns [(binding, folder, version), ...] (empty if none is wanted),
    or "back"."""
    no_label = no_label or t("venv.no_venv")
    intro = intro or t("venv.plan_intro")
    typed = {}  # what was typed on each screen (in case the user goes back and forward again)
    while True:
        key, _ = ui.dialog(
            t("common.menu_name"), [intro],
            [Button(t("venv.both"), "both"), Button("PySide6", "pyside6"), Button("PySide2", "pyside2"),
             Button(t("venv.without_pyside"), "none"), Button(no_label, "no"), Button(t("venv.back"), "back")],
            esc="back", rows=(3, 1, 2))
        if key == "back":
            return "back"
        if key == "no":
            return []
        bindings = {"both": ["pyside6", "pyside2"], "pyside6": ["pyside6"], "pyside2": ["pyside2"], "none": [""]}[key]
        folders, versions = [], []
        # Two screens per environment: its folder name and its Python. An existing environment is used as it
        # is and its Python is not asked.
        steps = [(k, kind) for k in range(len(bindings)) for kind in ("folder", "version")]
        i = 0
        while 0 <= i < len(steps):
            k, kind = steps[i]
            binding = bindings[k]
            name, recommended = C.BINDINGS[binding]
            if kind == "folder":
                used = [e["carpeta"] for e in existing] + folders[:k]
                default = typed.get((key, k, "folder")) or free_folder([{"carpeta": c} for c in used])
                action, value = ui.dialog(
                    t("common.menu_name"),
                    [t("venv.rename_question", name=name), (t("venv.rename_hint"), "gray")],
                    [Button(t("common.continue"), "ok", True), Button(t("venv.back"), "back")],
                    field=t("venv.folder_field"), value=default, esc="back",
                    validate=lambda text, used=used: V.environment_folder_name(text, used))
                if action == "ok":
                    typed[(key, k, "folder")] = value
                    folders[k:] = [value]
                    versions[k:] = []
            else:
                folder = folders[k]
                if python_of(folder, base).is_file():
                    action, value = "ok", ""
                else:
                    action, value = ui.dialog(
                        t("common.menu_name"),
                        [t("venv.name_will_be", name=name, folder=folder), "", t("venv.which_python"),
                         (t("venv.default_python", version=recommended), "gray")],
                        [Button(t("common.continue"), "ok", True), Button(t("venv.back"), "back")],
                        field=t("venv.python_field"), value=typed.get((key, k, "version"), recommended),
                        validate=V.python_version, esc="back")
                    if action == "ok":
                        typed[(key, k, "version")] = value
                if action == "ok":
                    versions[k:] = [value or recommended]
            if action == "ok":
                i += 1
                continue
            i -= 1
            while i >= 0 and steps[i][1] == "version" and python_of(folders[steps[i][0]], base).is_file():
                i -= 1  # that screen was not shown (the environment existed): it is skipped going back
        if i < 0:
            continue  # back from the first step: choose again which environments to create
        return list(zip(bindings, folders, versions))


def create_planned(base, planned, existing):
    """Creates the planned environments. Those already on disk are used as they are. If one cannot be created
    (for example that Python is not installed) another version can be tried. Returns the environments ready to
    save in the project, and adds them to .gitignore."""
    base, ready, said = Path(base), [], False
    for binding, folder, version in planned:
        name = unique_name(binding, folder, [e["nombre"] for e in [*existing, *ready]])
        environment = {"nombre": name, "carpeta": folder, "binding": binding}
        if python_of(folder, base).is_file():
            ready.append(environment)
            continue
        while True:
            ui.clear()
            said = True
            ui.say(style.cyan(t("venv.creating", name=name, folder=folder, version=version)))
            ui.say("")
            if create(base, folder, version, binding):
                ready.append(environment)
                break
            ui.pause(t("common.press_enter_continue"))
            key, new_version = ui.dialog(
                t("common.menu_name"),
                [t("venv.retry_intro", folder=folder, version=version), (t("venv.retry_hint"), "gray")],
                [Button(t("venv.retry"), "ok", True), Button(t("venv.skip"), "skip")],
                field=t("venv.python_field"), value=version, validate=V.python_version, esc="skip")
            if key != "ok":
                break
            version = new_version
    if ready:
        added, warning = ensure_gitignore(base, ready)
        if added:
            ui.say("")
            ui.say(style.gray(t("venv.gitignore_added", names=", ".join(added))))
        if warning:
            ui.say("")
            ui.say(style.yellow(warning))
        said = said or bool(added or warning)
    if said:
        ui.pause(t("common.press_enter_continue"))  # to read what happened before the screen comes back
    return ready


def create_and_register():
    """Creates new environments in the open project and adds them to its list. Returns the first one, or None."""
    project = P.current
    planned = plan(P.folder(), project.environments, no_label=t("common.cancel"), intro=t("venv.which_to_create"))
    if planned == "back" or not planned:
        return None
    new = create_planned(P.folder(), planned, project.environments)
    if new:
        save_or_warn("environments", [*project.environments, *new])
    return new[0] if new else None


def save_or_warn(field, value):
    try:
        P.current.set(field, value)
    except (OSError, ValueError) as error:
        ui.say(style.red(t("settings.save_failed", error=error)))
        ui.pause()


def status_of(environment):
    folder = environment["carpeta"]
    if python_of(folder).is_file():
        return style.gray(folder)
    return style.red(t("venv.missing", folder=folder))


def choose(title):
    """Chooses one of the project's environments (and creates it if it does not exist yet).
    Returns (name, binding, path of its Python) or None."""
    project = P.current
    if not project.environments:
        ui.say(style.yellow(t("venv.none_yet")))
        ui.pause(t("common.press_enter_continue"))
        environment = create_and_register()
        if environment is None:
            return None
    else:
        ui.clear()
        header = [style.title(title), style.gray(t("venv.change_in_settings")), ""]
        entries = [item(str(i), e["nombre"], status_of(e)) for i, e in enumerate(project.environments, 1)]
        entries += [item("+", t("venv.create_new")), item("0", t("main.back_to_project"), keep=True)]
        choice = ui.menu(entries, header=header)
        if choice == "0":
            return None
        if choice == "+":
            environment = create_and_register()
            if environment is None:
                return None
        else:
            environment = project.environments[int(choice) - 1]
    folder = environment["carpeta"]
    if not python_of(folder).is_file():  # on the list, but its folder does not exist (or was deleted)
        recommended = C.BINDINGS[environment["binding"]][1]
        key, version = ui.dialog(
            t("common.menu_name"),
            [t("venv.not_created_yet", folder=folder, name=environment["nombre"]), "", t("venv.create_now")],
            [Button(t("venv.create"), "ok", True), Button(t("common.cancel"), "cancel")],
            field=t("venv.python_field"), value=recommended, validate=V.python_version, esc="cancel")
        if key != "ok":
            return None
        ui.clear()
        if not create(P.folder(), folder, version, environment["binding"]):
            ui.pause()
            return None
    return environment["nombre"], environment["binding"], python_of(folder)
