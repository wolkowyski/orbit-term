"""Tools: looking at whether the computer has what Orbit uses, and running Orbit's own tests, that are only there when
it runs from its code (the program that is downloaded does not carry them)."""

import os
import re
import shutil
import subprocess
from pathlib import Path

from orbit import __version__, ui
from orbit import constants as C
from orbit.core import project as P
from orbit.core import store, test_results
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import back, item, section

TESTS = C.PROGRAM_ROOT / "tests"
COMMAND = "python tests/run.py"
COLORS = {24: "tools.colors_24", 8: "tools.colors_8", 4: "tools.colors_4"}
ISSUES = "https://github.com/wolkowyski/orbit-term/issues"


def tools_menu():
    focus = None
    while True:
        ui.clear()
        there = (TESTS / "run.py").is_file()
        failed = test_results.failed(str(C.PROGRAM_ROOT)) if there else []
        extra = style.yellow(t("tools.failed_count", n=len(failed))) if failed else ""
        rows = [
            section(t("tools.computer")),
            item("1", t("tools.check"), about=t("tools.check_about")),
            section(t("tools.own_tests")),
            item("2", t("tools.run_all"), gray=not there, about=t("tools.run_all_about")),
            item("3", t("tools.run_group"), gray=not there, about=t("tools.run_group_about")),
            item("4", t("tools.run_failed"), extra, gray=not failed, about=t("tools.run_failed_about")),
            item("5", t("tools.terminal"), about=COMMAND),
            back(t("main.back_to_list")),
        ]
        header = [style.head(t("list.tools")), style.gray(t("tools.intro")), ""]
        choice = ui.menu(rows, header=header, focus=focus)
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice == "1":
            ui.current().place = (t("list.tools"), t("tools.check"))
            ui.view(checks())
            ui.current().place = ()
        elif choice == "5":
            for line in t("tools.terminal_help").split("\n"):
                ui.say(line)
        elif not there:
            ui.say(style.yellow(t("tools.no_tests")))
        elif choice == "4" and not failed:
            ui.say(style.green("✓ " + t("tools.no_failures")))
        else:
            names = choose_group() if choice == "3" else failed if choice == "4" else None
            if names != "0":
                run_tests(names)
        ui.pause_if_unseen()


def choose_group():
    """One of the files of tests, as the list of names that the runner takes. "0" to go back."""
    files = sorted(path.stem for path in TESTS.glob("test_*.py"))
    described = [(name.removeprefix("test_").capitalize(), _first_line(TESTS / f"{name}.py")) for name in files]
    rows = [item(str(n), name, about=about) for n, (name, about) in enumerate(described, 1)]
    choice = ui.menu([*rows, back()], header=[style.head(t("list.tools"), t("tools.groups_title"))])
    return choice if choice == "0" else [files[int(choice) - 1]]


def _first_line(path):
    """What the file says of itself: the start of its description."""
    found = re.match(r'"""([^.\n"]+)', path.read_text(encoding="utf-8"))
    return found.group(1) if found else ""


def run_tests(names):
    """Orbit's tests seen live, as the ones of any project: its folder is opened as one for a moment."""
    from orbit.project import runner

    ui.clear()
    P.activate(store.new_project(C.APP_NAME, C.PROGRAM_ROOT))
    try:
        runner.run_tests(names)
    finally:
        P.deactivate()


# --------------------------------------------------------------------------- what the computer has


def _version(*command):
    """What a program says of its version, or None if it is not there."""
    found = shutil.which(command[0])
    if not found:
        return None
    try:
        out = subprocess.run([found, *command[1:]], capture_output=True, text=True, errors="replace", timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    number = re.search(r"\d+(\.\d+)+", out)
    return number.group() if number else ""


def checks():
    """[a row for each thing Orbit uses]: whether it is there, its version, and what it is for."""
    from orbit.core import python
    from orbit.system import find_editor

    editor, of_projects = find_editor("code"), python.of_the_computer()
    found = [
        ("Git", _version("git", "--version"), "git", "https://git-scm.com"),
        ("GitHub CLI", _version("gh", "--version"), "gh", "https://cli.github.com"),
        ("Python", _version(*of_projects, "--version") if of_projects else None, "python", "https://python.org"),
        (t("tools.editor"), Path(editor).stem if editor else None, "editor", ""),
        (t("tools.colors"), t(COLORS[style.color_depth()]), "colors", ""),
        (t("tools.window"), "{} × {}".format(*_window()), "window", ""),
        ("Orbit", __version__, "orbit", ""),
    ]
    names = max(len(name) for name, *_ in found) + 3
    values = max(len(value or t("tools.missing")) for _, value, *_ in found) + 3
    rows = [""]
    for name, value, about, where in found:
        mark = style.green("✓") if value is not None else style.yellow("●")
        said = style.cyan((value or "").ljust(values)) if value is not None else t("tools.missing").ljust(values)
        rows.append(f"{mark} {name.ljust(names)}{said}{style.gray(t(f'tools.{about}_about'))}")
        if value is None and where:
            rows.append(" " * (names + 2) + style.yellow(where))
    folder = store.data_folder()
    there = folder if folder.is_dir() else folder.parent
    can_write = os.access(there, os.W_OK)
    mark = style.green("✓") if can_write else style.red("✘")
    rows.append(f"{mark} {t('tools.data').ljust(names)}{folder}")
    if not can_write:
        rows.append(" " * (names + 2) + style.red(t("tools.data_missing")))
    return [*rows, "", style.gray(t("tools.help_at", where=ISSUES))]


def _window():
    session = ui.current()
    return session.terminal.size() if session.full_screen else shutil.get_terminal_size()
