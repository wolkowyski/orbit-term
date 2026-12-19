"""The project's version file and notes file: reading the version and opening both in the editor."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from menu import ui
from menu.core import project as P
from menu.i18n import t
from menu.ui import style


def read_version():
    """The version written in the project's version file, or None if it cannot be read."""
    project = P.current
    if not project.version_file:
        return None
    try:
        content = (P.folder() / project.version_file).read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(rf'^{re.escape(project.version_variable)}\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
    return match.group(1) if match else None


def open_in_editor(paths):
    """Opens the files in the editor of the settings without waiting for it to close (the menu goes on)."""
    editor_setting = P.current.editor
    editor = shutil.which(editor_setting) or (editor_setting if Path(editor_setting).is_file() else None)
    if editor:
        try:
            # The editor must not inherit the console: it could take the keys pressed in the menu.
            extra = {"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {}
            subprocess.Popen([editor, *map(str, paths)], cwd=P.folder(), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)
            return True
        except OSError as error:
            ui.say(style.red(t("notes.editor_failed", editor=editor_setting, error=error)))
    if editor_setting.lower() == "code":
        ui.say(style.yellow(t("notes.code_missing")))
        ui.say(style.gray(t("notes.code_hint")))
    ui.say(style.gray(t("notes.opening_default")))
    for path in paths:
        try:
            open_with_default_program(path)
        except OSError as error:
            ui.say(style.red(t("notes.open_failed", name=Path(path).name, error=error)))
            ui.say(style.red(t("notes.no_editor")))
            return False
    return True


def open_with_default_program(path):
    """Opens a file with the program the system uses for it (Windows, macOS or Linux)."""
    if os.name == "nt":
        os.startfile(path)
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if not shutil.which(opener):
        raise OSError(opener)
    subprocess.Popen([opener, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def edit_version_and_notes():
    """Opens the project's version file and notes file (the ones in Settings) in the editor."""
    project = P.current
    ui.clear()
    ui.say(style.title(t("notes.title")))
    version = read_version()
    if project.version_file:
        state = style.green(version) if version else style.red(
            t("notes.version_not_found", variable=project.version_variable, file=project.version_file))
        ui.say("")
        ui.say(t("notes.current_version", state=state))
    defined = [r for r in (project.version_file, project.notes_file) if r]
    if not defined:
        ui.say("")
        ui.say(style.yellow(t("notes.none_defined")))
        ui.say(style.gray(t("notes.choose_in_settings")))
        ui.pause()
        return
    ui.say(style.gray(t("notes.opening", files=t("notes.and").join(defined))))
    ui.say(style.gray(t("notes.come_back")))
    ui.say("")
    paths = [P.folder() / r for r in defined]
    existing = [p for p in paths if p.is_file()]
    for missing in (p for p in paths if p not in existing):
        ui.say(style.red(t("notes.not_found", path=missing)))
    if existing and open_in_editor(existing):
        ui.say(style.green(t("notes.opened")))
    ui.pause()
