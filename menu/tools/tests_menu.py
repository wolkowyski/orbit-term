"""Herramientas: running the menu's own tests (all of them, one group, or only those that failed) and showing
the results in plain words. The tests run as a separate program, so the menu's screen, mouse and colors are
exactly as they were when they finish."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from menu import actions, constants as C, ui
from menu.i18n import t
from menu.system import open_at_line
from menu.tools import live_tests
from menu.tools import test_report as R
from menu.ui import style
from menu.ui.menu_screen import item

RUNNER = C.MENU_ROOT / "tools" / "tests" / "run_tests.py"
AREA = "tools.title"


def run_tests(arguments, title):
    """Runs the test program with `arguments`, live: a row of dots per group, the failure in view, and the
    results screen when asked."""
    while True:
        ui.clear()
        if not RUNNER.is_file():
            ui.say(style.red(t("tools.runner_missing", path=RUNNER)))
            ui.pause()
            return
        with tempfile.TemporaryDirectory(prefix="orbit_tests_") as folder:
            report_path = Path(folder) / "report.json"
            command = [sys.executable, str(RUNNER), *arguments, "--events", "--json", str(report_path),
                       "--no-color"]
            try:
                process = subprocess.Popen(command, cwd=C.MENU_ROOT, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            except OSError as error:
                ui.say(style.red(t("tools.could_not_start", error=error)))
                ui.pause()
                return
            try:
                (action, value), _ = live_tests.watch(process, title, open_failure=_open_failure)
                process.wait()
            except KeyboardInterrupt:
                from menu.ui.session import stop_process
                stop_process(process)
                action, value = "back", True
            if action == "back" and value:
                ui.say(style.yellow(t("tools.stopped")))
                ui.pause()
                return
            if action == "rerun":
                arguments, title = ["--ids", value], t("tools.running_one")
                continue
            if action != "details":
                return
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                ui.say(style.red(t("tools.no_report")))
                ui.pause()
                return
        ui.clear()
        ui.view(R.summary_lines(report), header=[style.title(t("tools.results_title")), style.gray(title)])
        return


def _open_failure(failure):
    """Opens the file of a failing test of Orbit (in VS Code at its line, if it is installed)."""
    try:
        open_at_line(C.MENU_ROOT / failure["file"], failure.get("line"), "code")
    except OSError as error:
        return t("live.open_failed", error=error)
    return t("live.opened", file=failure["file"])


def run_all():
    run_tests([], t("tools.running_all"))


def run_group():
    while True:
        ui.clear()
        rows = [item(str(i), t(name), style.gray(key)) for i, (key, name, _) in enumerate(R.GROUPS, 1)]
        rows.append(item("0", t("common.back"), keep=True))
        choice = ui.menu(rows, header=[style.title(t("tools.groups_title")), style.gray(t("tools.groups_hint")), ""])
        if choice == "0":
            return
        key, name, _ = R.GROUPS[int(choice) - 1]
        run_tests(["--group", key], t("tools.running_group", name=t(name)))


def run_failed():
    failed = R.read_last_failures()
    if not failed:
        ui.say(style.green(t("tools.no_failures")))
        return
    run_tests(["--failed"], t("tools.running_failed", count=len(failed)))


def tools_menu():
    while True:
        ui.clear()
        failed = R.read_last_failures()
        failed_extra = style.yellow(t("tools.failed_count", count=len(failed))) if failed else \
            style.gray(t("tools.no_failures_short"))
        header = [style.title(t(AREA)), style.gray(t("tools.intro")), ""]
        rows = [item("1", t("tools.run_all")), item("2", t("tools.run_group")),
                item("3", t("tools.run_failed"), failed_extra),
                item("4", t("tools.terminal_command"), style.gray("python tools/tests/run_tests.py")),
                item("0", t("main.back_to_list"), keep=True)]
        choice = ui.menu(rows, header=header)
        if choice == "0":
            return
        ui.clear()
        if choice == "4":
            for line in t("tools.terminal_help").split("\n"):
                ui.say(line)
            ui.pause()
            continue
        actions.run({"1": "tools:all", "2": "tools:group", "3": "tools:failed"}[choice])


actions.register("tools:all", "tools.run_all", run_all, path=(AREA,), remember=False)
actions.register("tools:group", "tools.run_group", run_group, path=(AREA,), remember=False)
actions.register("tools:failed", "tools.run_failed", run_failed, path=(AREA,), remember=False)
