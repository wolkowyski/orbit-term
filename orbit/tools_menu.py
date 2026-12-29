"""Tools: what the computer has and which ports are in use, what is done with all the projects at once, the version of
Orbit and, when it runs from its code, its own tests."""

import os
import re
import shutil
import subprocess
from pathlib import Path

from orbit import __version__, ui
from orbit import constants as C
from orbit.core import ports, store, test_results
from orbit.core import project as P
from orbit.i18n import about, has, t
from orbit.ui import style
from orbit.ui.menu_screen import back, item, section
from orbit.ui.text import pad, width

TESTS = C.PROGRAM_ROOT / "tests"
ABOUT = 52  # columns for what each thing is for
COLORS = {24: "tools.colors_24", 8: "tools.colors_8", 4: "tools.colors_4"}
ISSUES = "https://github.com/wolkowyski/orbit-term/issues"


def show_checks():
    ui.current().place = (t("list.tools"), t("tools.check"))
    if found := ui.wait(t("tools.looking"), checks):
        ui.view(found)
    ui.current().place = ()


def _options():
    """[(title of the card, [(key, name, what is beside it, what it does)])]. The last card is only there when Orbit
    runs from its code: the program that is downloaded does not carry its tests."""
    from orbit import all_projects, report

    cards = [
        (
            "tools.computer",
            [("check", "tools.check", "", show_checks), ("ports", "tools.ports", "", show_ports)],
        ),
        (
            "tools.all_projects",
            [("news", "tools.news", "", all_projects.news), ("space", "tools.space", "", all_projects.space)],
        ),
        (
            "common.menu_name",
            [
                ("version", "tools.new_version", __version__, report.look_for_version),
                ("problem", "tools.problem", "", report.tell_a_problem),
            ],
        ),
    ]
    if (TESTS / "run.py").is_file():
        failed = test_results.failed(str(C.PROGRAM_ROOT))
        extra = style.yellow(t("tools.failed_count", n=len(failed))) if failed else ""
        cards.append(
            (
                "tools.own_tests",
                [
                    ("run_all", "tools.run_all", "", lambda: run_tests(None)),
                    ("run_group", "tools.run_group", "", run_groups),
                    ("run_failed", "tools.run_failed", extra, lambda: run_tests(failed) if failed else _no_failures()),
                    ("terminal", "tools.terminal", "", _how_to_run),
                ],
            )
        )
    return cards


def tools_menu():
    focus = None
    while True:
        ui.clear()
        cards = _options()
        rows = [
            row
            for title, options in cards
            for row in (
                section(t(title)),
                *(item(key, t(name), extra, about=about(f"tools:{key}")) for key, name, extra, _ in options),
            )
        ]
        choice = ui.menu(
            [*rows, back()], header=[style.head(t("list.tools"))], focus=focus, numbers=True, beside=True, values=True
        )
        if choice == "0":
            return
        focus = choice
        ui.clear()
        next(do for _, options in cards for key, _, _, do in options if key == choice)()
        ui.pause_if_unseen()


def _no_failures():
    ui.tell(t("tools.no_failures"))


def _how_to_run():
    for line in t("tools.terminal_help").split("\n"):
        ui.say(line)


def show_ports():
    """Which program has each port, and ending the one that is in the way."""
    while True:
        ui.clear()
        found = ui.wait(t("tools.looking_ports"), ports.in_use)
        if found is None:
            ui.say(style.yellow(t("tools.ports_unknown")))
            return
        found.sort(key=lambda port: not ports.can_be_ended(port))  # the ones of the system go last
        rows, last = [], None
        for number, port in enumerate(found):
            mine = ports.can_be_ended(port)
            if mine != last:
                rows.append(section(t("tools.ports_programs" if mine else "tools.ports_system")))
                last = mine
            name = f"{port.name or '—'}  {style.gray(str(port.pid))}" if port.pid else port.name or "—"
            rows.append(
                item(f"#{number}", str(port.number), name, off=not mine, about="" if mine else t("tools.not_yours"))
            )
        header = [style.head(t("list.tools"), t("tools.ports")), *ui.hint(t("tools.ports_hint"))]
        choice = ui.menu([*rows, item("@again", t("tools.look_again"), foot=True), back()], header=header)
        if choice == "0":
            return
        if choice != "@again":
            port = found[int(choice[1:])]
            question = t("tools.end_question", name=port.name, port=port.number)
            if ui.yes_no(t("tools.ports"), [question, "", (t("tools.end_warning"), "gray")]):
                ended = ports.end(port)
                ui.tell(t("tools.ended" if ended else "tools.not_ended", name=port.name), warn=not ended)


def run_groups():
    """The files of tests, to run one after the other."""
    focus = None
    files = sorted(path.stem for path in TESTS.glob("test_*.py"))
    names = [file.removeprefix("test_") for file in files]
    rows = [
        item(str(n), t(f"tests.{name}") if has(f"tests.{name}") else name, keywords=name)
        for n, name in enumerate(names, 1)
    ]
    while True:
        focus = ui.menu([*rows, back()], focus=focus, header=[style.head(t("list.tools"), t("tools.groups_title"))])
        if focus == "0":
            return
        run_tests([files[int(focus) - 1]])
        ui.pause_if_unseen()
        ui.clear()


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
    """Whether each thing that Orbit uses is there, its version and what it is for, in groups."""
    from orbit.core import python
    from orbit.system import find_editor

    editor, of_projects = find_editor("code"), python.of_the_computer()
    folder = store.data_folder()
    can_write = os.access(folder if folder.is_dir() else folder.parent, os.W_OK)
    groups = (
        (
            "tools.programs",
            [
                ("Git", _version("git", "--version"), "git", "https://git-scm.com"),
                ("GitHub CLI", _version("gh", "--version"), "gh", "https://cli.github.com"),
                (
                    "Python",
                    _version(*of_projects, "--version") if of_projects else None,
                    "python",
                    "https://python.org",
                ),
                (t("tools.editor"), Path(editor).stem if editor else None, "editor", ""),
            ],
        ),
        (
            "tools.screen",
            [
                (t("tools.colors"), t(COLORS[style.color_depth()]), "colors", ""),
                (t("tools.window"), "{} × {}".format(*_window()), "window", ""),
            ],
        ),
        ("common.menu_name", [(t("tools.version"), __version__, "orbit", "")]),
    )
    everything = [found for _, some in groups for found in some]
    names = max(width(name) for name, *_ in everything) + 3
    values = max(width(value or t("tools.missing")) for _, value, *_ in everything) + 3
    rows = []
    for title, some in groups:
        rows += [style.section(t(title), names + values + ABOUT), ""]
        rows += [row for found in some for row in _check(*found, names, values)]
        rows.append("")
    rows.insert(-1, f"  {_mark(can_write)} {pad(t('tools.data') + ':', names)}{folder}")
    if not can_write:
        rows.insert(-1, " " * (names + 4) + style.red(t("tools.data_missing")))
    return [*rows, style.gray(t("tools.help_at", where=ISSUES))]


def _mark(there):
    return style.green("✓") if there else style.yellow("●")


def _check(name, value, about, where, names, values):
    """«✓ Git:   2.51.0   For the history…», and where to get it if it is not there."""
    said = t("tools.missing") if value is None else style.cyan(value)
    about = style.gray(t(f"tools.{about}_about"))
    yield f"  {_mark(value is not None)} {pad(name + ':', names)}{pad(said, values)}{about}"
    if value is None and where:
        yield " " * (names + 4) + style.yellow(where)


def _window():
    session = ui.current()
    return session.terminal.size() if session.full_screen else shutil.get_terminal_size()
