"""About Orbit itself: whether there is a newer version, and what helps to tell a problem."""

import os
import platform
import re
from pathlib import Path

from orbit import __version__, ui
from orbit.core import store
from orbit.git.runner import run
from orbit.i18n import t
from orbit.system import open_page
from orbit.ui import clip, style
from orbit.ui.dialogs import Button
from orbit.ui.text import strip_ansi

PAGE = "https://github.com/wolkowyski/orbit-term"
MOST = 12  # lines of the last error that are shown; copying it takes all of them


def _numbers(version):
    return tuple(map(int, re.findall(r"\d+", version)[:3]))


def newest():
    """The last version there is, or "" if it is not known. Git asks: the program that is downloaded has nothing to open
    secure connections with."""
    lines = run("ls-remote", "--tags", "--refs", PAGE, cwd=Path.home()).lines
    versions = [found.group(1) for line in lines if (found := re.search(r"refs/tags/v(\d+\.\d+\.\d+)$", line))]
    return max(versions, key=_numbers, default="")


def look_for_version():
    found = ui.wait(t("tools.asking"), newest)
    if found is None:
        return
    if not found:
        ui.tell(t("tools.version_unknown"), warn=True)
    elif _numbers(found) <= _numbers(__version__):
        ui.tell(t("tools.version_last", version=__version__))
    else:
        said = [t("tools.version_new", new=found, version=__version__), "", (t("tools.version_how"), "hint")]
        buttons = [Button(t("tools.version_open"), "open"), Button(t("common.back"), "no")]
        if ui.dialog(t("tools.new_version"), said, buttons, esc="no")[0] == "open":
            open_page(f"{PAGE}/releases/latest")


def _last_error():
    try:
        return (store.data_folder() / "last_error.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def forget_old_error():
    """The details of an error of another version say nothing of this one."""
    said = _last_error()
    if said and said.splitlines()[0] != f"Orbit {__version__}":
        (store.data_folder() / "last_error.txt").unlink(missing_ok=True)


def about_this_computer():
    """What somebody else needs to know, without the name of the user: it is in the path of every file."""
    session = ui.current()
    size = "{} × {}".format(*session.terminal.size()) if session.full_screen else "-"
    terminal = os.environ.get("TERM_PROGRAM") or ("Windows Terminal" if os.environ.get("WT_SESSION") else "")
    lines = [
        f"Orbit {__version__}",
        f"{platform.system()} {platform.release()} · {terminal or os.environ.get('TERM') or 'console'}",
        f"{size} · {style.color_depth()} bits · {style.theme()}",
    ]
    if error := _last_error():
        lines += ["", *error.splitlines()[1:]]
    home = str(Path.home())
    text = "\n".join(lines)
    for written in (home.replace("\\", "\\\\"), home, home.replace("\\", "/")):
        text = text.replace(written, "~")
    return text


def tell_a_problem():
    text = about_this_computer()
    error = "\n\n" in text
    said = "" if error else t("tools.no_error")
    while True:
        lines = text.splitlines()
        shown = [*lines[:4], "…", *lines[-MOST:]] if len(lines) > MOST + 5 else lines
        buttons = [Button(t("tools.copy"), "copy"), Button(t("tools.open_issues"), "open")]
        buttons += [Button(t("tools.forget_error"), "forget")] if error else []
        buttons.append(Button(t("common.back"), "no"))
        key, _ = ui.dialog(
            t("tools.problem"), [t("tools.problem_how"), "", *shown, "", (said, "ok")], buttons, esc="no"
        )
        if key == "copy":
            said = strip_ansi(clip.copy(text))
        elif key == "open":
            open_page(f"{PAGE}/issues/new")
            said = t("open.opened", name="GitHub")
        elif key == "forget":
            (store.data_folder() / "last_error.txt").unlink(missing_ok=True)
            text, error, said = about_this_computer(), False, t("tools.error_forgotten")
        else:
            return
