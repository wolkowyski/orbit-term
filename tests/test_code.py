"""Looking at the code: files, texts, TODOs, statistics, what can be cleaned, commands, packages and the activity."""

import datetime
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
from unittest import mock

from support import (
    GIT,
    WAIT,
    GitTestCase,
    TempRepo,
    assert_on_screen,
    char,
    ctrl,
    enter,
    esc,
    key,
    on_text,
    text,
    wait_for,
)

from orbit import stacks
from orbit.core import project as P
from orbit.core import python, test_results
from orbit.project import (
    activity,
    clean,
    code,
    commands,
    files_screen,
    highlight,
    own_terminal,
    packages,
    runner,
    running,
    venvs,
)
from orbit.stacks import START, Task
from orbit.ui import style
from orbit.ui.text import strip_ansi


class CodeTests(GitTestCase):
    columns, rows = 120, 40

    def setUp(self):
        super().setUp()
        self.repo.write("src/app.js", "// TODO(ana): check the address\nconst one = 1;\nfunction addUp() {}\n")
        self.repo.write("src/util.py", "x = 'TODO in a text does not count'\n\n# FIXME: slow\n")
        self.repo.write("photo.png", "\0\0\0TODO: no\n")
        self.repo.write("node_modules/x/index.js", "// TODO: of another\n")
        self.repo.write(".gitignore", "node_modules/\n__pycache__/\ndist/\n")

    def test_files_are_the_ones_git_would_keep_or_the_own_ones_without_git(self):
        expected = [".gitignore", "a.txt", "photo.png", "src/app.js", "src/util.py"]
        self.assertEqual(sorted(code.files()), expected)
        (self.repo.path / ".git").rename(self.repo.path / "no git")
        self.assertEqual(sorted(f for f in code.files() if not f.startswith("no git")), expected)

    def test_the_colors_of_a_file_are_the_ones_of_its_language(self):
        """Old: from the «//» of an address on, everything was a comment."""

        def seen(name, *lines):
            gray, green = (style.color(color, "|").split("|")[0] for color in ("gray", "green"))
            rows = highlight.painted(lines, name)
            return [re.sub("\033\\[[0-9;]*m", "", r.replace(gray, "(").replace(green, "'")) for r in rows]

        address = "git+https://github.com/a/b.git@v1#egg=b"
        self.assertEqual(seen("requirements.txt", address, "# old", "x==1  # y"), [address, "(# old", "x==1  (# y"])
        self.assertEqual(
            seen("a.js", 'f("http://a") // b', "/* c", "d */ e"), ['f(\'"http://a") (// b', "(/* c", "(d */ e"]
        )
        self.assertEqual(seen("a.py", 'x = """a', "# b", 'c""" # d'), ["x = '" + '"""a', "'# b", "'" + 'c""" (# d'])
        self.assertEqual(seen("notes.txt", "it's http://a # 1"), ["it's http://a # 1"])
        self.assertEqual(seen("a.rs", "fn a<'b>(c: &'b str) { 'd' }"), ["fn a<'b>(c: &'b str) { ''d' }"])
        self.assertEqual(seen("a.sql", "select '--' -- no"), ["select ''--' (-- no"])

    def test_marks_left_in_the_code(self):
        self.act(
            code.show_marks,
            assert_on_screen("2 results"),
            assert_on_screen("TODO  check the address"),
            assert_on_screen("FIXME  slow"),
            esc(),
        )

    def test_searching_opens_the_file_at_the_line(self):
        with mock.patch.object(code, "open_in_editor") as editor:
            self.act(
                code.search_text,
                *text("addup"),
                enter(),
                assert_on_screen("function addUp() {}"),
                enter(),
                enter(),
                esc(),
            )
        self.assertEqual((editor.call_args[0][0].name, editor.call_args[0][1]), ("app.js", 3))
        self.assertIn("I did not find", self.act(code.search_text, *text("ADDUP"), enter()))  # with capitals, exact

    def test_what_the_project_is_made_of(self):
        self.assertEqual(code.languages(), [("JavaScript", 1, 3), ("Python", 1, 2)])
        said = self.act(code.show_statistics, assert_on_screen("JavaScript · 1"), esc())
        self.assertIn("Orbit Test", said)

    def test_any_file_with_a_few_letters(self):
        self.assertLess(files_screen.score("app", "src/app.js"), files_screen.score("app", "a/p/other_p.js"))
        self.assertIsNone(files_screen.score("xyz", "src/app.js"))
        with mock.patch.object(files_screen, "open_in_editor") as editor:
            self.act(
                files_screen.show,
                assert_on_screen("src/"),
                *text("util"),
                assert_on_screen("FIXME: slow"),
                enter(),
                esc(),
                esc(),
            )
        self.assertEqual(editor.call_args[0][0].name, "util.py")

    def test_going_through_the_folders(self):
        self.act(
            files_screen.show,
            assert_on_screen("src/"),
            enter(),
            assert_on_screen("./src/"),
            assert_on_screen("app.js ●"),
            key("left"),
            assert_on_screen("a.txt"),
            esc(),
        )


class CleanTests(GitTestCase):
    columns, rows = 110, 40

    def test_only_what_can_be_made_again_is_offered(self):
        for name in (
            "src/__pycache__/a.pyc",
            "node_modules/x/a.js",
            "dist/app.js",
            "build/mio.txt",
            "docs/bin/tool.sh",
            "target/leeme.md",
        ):
            self.repo.write(name, "x" * 2000)
        self.repo.write(".gitignore", "dist/\ntarget/\n__pycache__/\n")
        self.repo.git("add", "-f", "target/leeme.md", "docs")  # somebody's own work, with the name of a cache
        self.repo.git("commit", "-qm", "own")
        found = [path.relative_to(self.repo.path).as_posix() for path in clean.candidates()]
        self.assertEqual(found, ["dist", "node_modules", "src/__pycache__"])  # «build» is not ignored by Git

    def test_the_marked_ones_are_deleted(self):
        self.repo.write("__pycache__/a.pyc", "x" * 3000)
        self.repo.write("node_modules/a.js", "x" * 1500)
        said = self.act(
            clean.clean, assert_on_screen("node_modules/"), assert_on_screen("Delete what is marked (1)"), enter()
        )
        self.assertIn("3.0 KB", said)
        self.assertFalse((self.repo.path / "__pycache__").exists())
        self.assertTrue((self.repo.path / "node_modules").exists())

    def test_all_of_them_can_be_marked_with_a_button(self):
        """There was only a key for it, and nothing in view said it."""
        self.repo.write("__pycache__/a.pyc", "x" * 3000)
        self.repo.write("node_modules/a.js", "x" * 1500)
        self.act(
            clean.clean,
            on_text("Mark all"),
            assert_on_screen("Delete what is marked (2)"),
            on_text("Unmark all"),
            assert_on_screen("Delete what is marked (0)"),
            on_text("Mark all"),
            on_text("Delete what is marked"),
        )
        self.assertEqual(clean.candidates(), [])


class CommandsTests(GitTestCase):
    columns, rows = 110, 40

    def setUp(self):
        super().setUp()
        self.repo.write("package.json", '{"scripts": {"dev": "vite", "lint": "eslint"}}')

    def test_the_ones_found_and_the_ones_of_the_user(self):
        self.act(
            commands.commands_menu,
            assert_on_screen("dev"),
            on_text("Add a command"),
            *text("echo hello"),
            enter(),
            ctrl("a"),
            *text("greet"),
            enter(),
            assert_on_screen("greet"),
            on_text("Change or delete"),
            char("1"),
            enter(),
            on_text("Delete it"),
            assert_on_screen("Add a command"),
            esc(),
        )
        self.assertEqual(P.current.commands, [])

    def test_a_command_runs_in_the_projects_folder_with_the_shell(self):
        P.current.set(
            "commands", [{"name": "version", "command": "git rev-parse --show-prefix && echo ready", "folder": ""}]
        )
        code = []
        said = self.act(
            lambda: code.append(runner.run_task(runner.all_tasks()[0])), wait_for("Back to the menu"), enter()
        )
        self.assertEqual(code, [0])
        self.assertIn("\nready", said)

    def test_a_program_that_is_not_installed_is_said(self):
        said = self.act(lambda: runner.run_task(Task("x", ["program-that-is-not-there"], START)))
        self.assertIn("«program-that-is-not-there» is not installed", said)

    def test_a_page_without_anything_to_start_it_is_served(self):
        (self.repo.path / "package.json").unlink()
        self.repo.write("index.html", "<h1>hello</h1>")
        pages = []

        def visit(terminal):
            """Waits for the browser to be opened and asks for the page, as it would."""
            if not browser.called:
                terminal.script.insert(0, visit)
                return WAIT
            pages.append(urllib.request.urlopen(browser.call_args[0][0], timeout=5).read())
            return [esc()]

        with mock.patch.object(runner, "open_page") as browser:
            self.act(runner.start_program, visit)
        self.assertEqual(pages, [b"<h1>hello</h1>"])

    def test_a_page_never_uses_a_port_that_is_taken(self):
        page = Task("index.html", ["python", "-m", "http.server", "8000", "--bind", "127.0.0.1"], START, source="Web")
        with socket.create_server(("127.0.0.1", 0)) as taken:
            command, _, _ = runner.prepare(page)
            self.assertNotIn(command[3], ("8000", str(taken.getsockname()[1])))

    def test_the_browser_waits_for_a_server_that_takes_long(self):
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        with mock.patch.object(runner, "open_page") as browser:
            opener = threading.Thread(target=runner._open_when_it_answers, args=(port, "address"), daemon=True)
            opener.start()
            opener.join(0.5)
            browser.assert_not_called()
            with socket.create_server(("127.0.0.1", port)):
                opener.join(10)
            browser.assert_called_once_with("address")

    def test_what_starts_can_be_the_users(self):
        self.assertEqual(runner.shown(runner.start_task()), "npm run dev")
        P.current.set("commands", [{"name": "start", "command": "git status", "folder": ""}])
        self.assertEqual(runner.shown(runner.start_task()), "git status")
        P.current.set("start", "npm run another")
        self.assertEqual(runner.shown(runner.start_task()), "npm run another")

    def test_a_task_that_ends_badly_is_remembered_as_failed_tests(self):
        P.current.set("tests_command", f'"{sys.executable}" -c "raise SystemExit(3)"')
        self.act(runner.run_tests, wait_for("Back to the menu"), enter())
        self.assertFalse(test_results.last(P.current.folder_text)[0])


class PythonEnvironmentTests(GitTestCase):
    columns, rows = 110, 30

    def test_the_details_of_the_tests_go_back_to_their_results(self):
        """Old: after reading them one was in the menu of the project, and the results were lost."""
        self.repo.write("main.py", "")
        self.repo.write(
            "tests/test_one.py", "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): 1 / 0\n"
        )
        self.act(
            runner.run_tests,
            wait_for("All the output"),
            on_text("All the output"),
            wait_for("ZeroDivisionError"),
            esc(),
            assert_on_screen("Run all again"),
            assert_on_screen("test_one"),
            on_text("Back"),
            rows=40,
            columns=120,
        )
        self.assertEqual(self.terminal.script, [])  # everything was there

    def make(self, folder):
        python = venvs.python_of(self.repo.path / folder)
        python.parent.mkdir(parents=True)
        python.write_text("")

    def test_the_environment_of_the_project_goes_first(self):
        self.assertIsNone(venvs.for_task(Task("x", ["python"], START)))
        self.make(".venv")
        found = venvs.for_task(Task("x", ["python"], START))
        self.assertEqual(found["folder"], ".venv")
        first = runner.environment_for(found)["PATH"].split(os.pathsep)[0]
        self.assertEqual(first, str(venvs.programs_of(self.repo.path / ".venv")))

    def test_with_several_it_asks_and_the_qt_one_is_told_to_the_program(self):
        self.make("seis")
        self.make("two")
        P.current.set(
            "environments",
            [
                {"name": "PySide6", "folder": "seis", "binding": "pyside6"},
                {"name": "PySide2", "folder": "two", "binding": "pyside2"},
            ],
        )
        chosen = []
        self.act(lambda: chosen.append(venvs.for_task(Task("x", ["python"], START))), on_text("PySide2"))
        self.assertEqual(runner.environment_for(chosen[0])[P.current.qt_variable], "pyside2")
        self.act(lambda: chosen.append(venvs.for_task(Task("x", ["python"], START))), esc())
        self.assertIs(chosen[1], venvs.CANCELLED)

    def test_creating_one(self):
        self.repo.write("main.py", "")
        real = subprocess.run([sys.executable, "-c", "import venv"], capture_output=True).returncode == 0
        if not real:
            self.skipTest("this Python cannot make environments")
        with (
            mock.patch.object(venvs, "installed_pythons", lambda: {"3.99": [sys.executable]}),
            mock.patch.object(venvs, "_run", side_effect=lambda command: self.made.append(command) or True),
        ):
            self.made = []
            said = self.act(venvs.create_and_register, enter(), on_text("Python 3.99"), *text("ruff PySide6"), enter())
        self.assertEqual(self.made[0][1:], ["-m", "venv", ".venv"])
        self.assertEqual(self.made[1][-2:], ["ruff", "PySide6"])
        self.assertEqual(
            P.current.environments, [{"name": "Python 3.99 · PySide6", "folder": ".venv", "binding": "pyside6"}]
        )
        self.assertIn(".venv", (self.repo.path / ".gitignore").read_text())
        self.assertIn("The environment is ready", said)


class OwnTerminalTests(GitTestCase):
    """A program that opens in a terminal of its own."""

    def run_there(self, command):
        """What is read in the new terminal, and how Orbit knows that it ended."""
        notes = self.repo.path / "it's here"
        notes.mkdir(exist_ok=True)
        if os.name == "nt":
            there = own_terminal._for_windows("it", command, notes / "end")
            options = {"creationflags": subprocess.CREATE_NO_WINDOW}
        else:
            there = ["sh", "-c", own_terminal._script("it", command, {**os.environ, "OWN": "a 'b'"}, notes)]
            options = {}
        done = subprocess.run(there, cwd=self.repo.path, input=b"\r\n", capture_output=True, **options)
        return done.stdout.decode("utf-8", "replace"), (notes / "end").read_text().strip()

    def test_it_waits_to_be_read_when_the_program_ends(self):
        """Old: the terminal closed at once, so the error of a program that failed could not be read."""
        self.repo.write("a b.py", "import sys; print(sys.argv[1:]); sys.exit(int(sys.argv[-1]))")
        said, ended = self.run_there([sys.executable, "a b.py", "x&y", "<z>", "0"])
        self.assertEqual(ended, "well")
        self.assertIn("['x&y', '<z>', '0']", said)
        self.assertIn("It ended. Enter closes", said)
        said, ended = self.run_there([sys.executable, "a b.py", "3"])
        self.assertEqual(ended, "badly")
        self.assertIn("It ended with an error. Enter closes", said)
        self.assertRegex(self.run_there("echo one && echo two")[0], r"one\s+two")

    @unittest.skipIf(os.name == "nt", "On Windows the variables go with the process")
    def test_the_variables_of_the_project_go_written(self):
        self.assertIn("a 'b'", self.run_there('echo "$OWN"')[0])

    @unittest.skipIf(os.name == "nt" or sys.platform == "darwin", "Only on Linux there are many terminals")
    def test_the_terminal_writes_nothing_on_the_screen_of_orbit(self):
        """Old: what each terminal says of itself, its fonts and its session, was drawn over Orbit."""
        P.current.set("separate_terminal", True)
        P.current.set("start", "echo hello")
        with (
            mock.patch.object(own_terminal, "of_the_system", return_value=["kitty"]),
            mock.patch.object(own_terminal, "start_quietly") as started,
        ):
            self.act(runner.start_program, assert_on_screen("It opened in a terminal of its own"), esc())
        [command, folder, _] = started.call_args[0]
        self.assertEqual((command[:3], folder), (["kitty", "sh", "-c"], self.repo.path))

    @unittest.skipIf(os.name == "nt", "On Windows its window is closed")
    def test_it_is_known_when_it_runs_and_it_can_be_stopped(self):
        """Old: it got what Ctrl+C sends, and a program with a window said a KeyboardInterrupt."""
        self.repo.write("wait.py", "import time\nprint('ready', flush=True)\ntime.sleep(60)\n")

        def terminal(folder, script, variables):
            options = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.PIPE)
            options |= {"cwd": folder, "env": variables, "start_new_session": True}
            self.opened = subprocess.Popen(["sh", "-c", script], **options)
            return True

        def wait_until(state):
            limit = time.monotonic() + 20
            while launched.state() != state:
                self.assertLess(time.monotonic(), limit, launched.state())
                time.sleep(0.02)

        with mock.patch.object(own_terminal, "open_terminal", terminal):
            launched = own_terminal.Launched("wait", [sys.executable, "wait.py"], self.repo.path, dict(os.environ))
        self.addCleanup(launched.forget)
        while not (launched.folder / "shell").exists():
            time.sleep(0.02)
        time.sleep(0.3)
        self.assertEqual(launched.state(), "running")
        launched.stop()
        wait_until("stopped")
        said, _ = self.opened.communicate(b"\n", timeout=20)  # the terminal stays, so what it said can be read
        self.assertIn(b"You stopped it from Orbit", said)
        self.assertNotIn(b"KeyboardInterrupt", said)

    @unittest.skipIf(os.name == "nt", "On Windows its window is closed")
    def test_a_program_that_does_not_want_to_end_is_closed(self):
        launched = mock.Mock(asked=0.0, ended="", closed=False, process=None, seconds=None, started=0.0)
        launched._read.return_value = ""
        for _ in range(2):
            launched.ended = ""
            self.assertEqual(own_terminal.Launched.state(launched), "stopped")
        launched._signal.assert_called_once_with(signal.SIGKILL)

    def test_the_screen_that_follows_says_how_it_goes(self):
        """Old: only a line at the bottom of the menu said that the program had opened."""
        P.current.set("separate_terminal", True)
        P.current.set("start", "git status")
        launched = mock.Mock()
        launched.state.return_value, launched.elapsed.return_value = "running", 65.0
        ends = lambda _: launched.state.configure_mock(return_value="badly") or []  # noqa: E731
        with mock.patch.object(running, "Launched", return_value=launched) as made:
            self.act(
                runner.start_program,
                assert_on_screen("git status"),
                assert_on_screen("running  1:05"),
                char("t"),
                ends,
                wait_for("ended with an error"),
                on_text("Start again"),
                assert_on_screen("ended with an error"),
                on_text("Back"),
            )
        launched.stop.assert_called_once_with()
        self.assertEqual((made.call_count, launched.forget.call_count), (2, 2))

    def test_a_command_that_is_not_there_does_not_become_the_one_to_start(self):
        """Old: a command that was only a letter was beside «Start», as if it could run."""
        self.repo.write("main.py", "print(1)")
        P.current.set("commands", [{"name": "run", "command": "qqzz", "folder": ""}])
        self.assertEqual(runner.shown(runner.start_task()), "python main.py")
        P.current.set("start", "qqzz --fast")
        self.assertIn("«qqzz» is not installed", strip_ansi(runner.beside(runner.start_task())))
        with mock.patch.object(runner, "run_task") as ran:
            self.act(runner.start_program, assert_on_screen("uses «qqzz»"), on_text("Use python main.py"))
        self.assertEqual((ran.call_args[0][0].name, P.current.start), ("main.py", ""))
        for command in ("cd src && make", "OWN=1 git status", '"C:/a b/x.exe" 1', "./own.sh"):
            self.assertEqual(stacks.missing(Task("x", command), P.current.data), "", command)

    def test_on_macos_everything_goes_in_one_command(self):
        """There the script is typed in the shell: what is left of it would be read by the program."""
        with (
            mock.patch.object(own_terminal.os, "name", "posix"),
            mock.patch.object(own_terminal.sys, "platform", "darwin"),
            mock.patch.object(own_terminal, "start_quietly") as started,
        ):
            own_terminal.open_terminal("/a b", "echo 'one'\nread -r _")
        typed = started.call_args[0][0][2].partition('do script "')[2].removesuffix('"')
        typed = typed.replace('\\"', '"').replace("\\\\", "\\")
        self.assertEqual(shlex.split(typed), ["cd", "/a b", "&&", "exec", "sh", "-c", "echo 'one'\nread -r _"])

    def test_the_terminal_that_is_being_used_goes_first(self):
        def found(installed, **variables):
            which = lambda name: f"/bin/{name}" if name in installed else None  # noqa: E731
            with mock.patch.dict(os.environ, variables, clear=True), mock.patch("shutil.which", which):
                return own_terminal.of_the_system()

        self.assertEqual(found(["konsole", "kitty"], KITTY_WINDOW_ID="1"), ["/bin/kitty"])
        self.assertEqual(found(["konsole", "kitty"], TERMINAL="st"), ["/bin/konsole", "-e"])
        self.assertEqual(found(["konsole", "st"], TERMINAL="st"), ["/bin/st", "-e"])
        self.assertIsNone(found([]))


class DownloadedProgramTests(unittest.TestCase):
    """The program of Releases carries a Python that only Orbit can use (tools/standalone/check.py uses the real
    one)."""

    def find(self, **programs):
        with (
            mock.patch.object(python, "STANDALONE", True),
            mock.patch("shutil.which", lambda name, path=None: programs.get(name)),
        ):
            return python.of_the_computer()

    def test_the_projects_use_the_python_of_the_computer(self):
        other = "py" if os.name == "nt" else "python3"
        store = r"C:\Users\ana\AppData\Local\Microsoft\WindowsApps\python.exe"
        self.assertEqual(self.find(python="/usr/bin/python", **{other: "/other"}), ["/usr/bin/python"])
        self.assertEqual(self.find(python=store, **{other: "/other"}), ["/other"])
        self.assertEqual(self.find(python=store), [store])
        self.assertIsNone(self.find())

    def test_other_programs_get_the_libraries_of_the_system(self):
        with mock.patch.object(python, "STANDALONE", True):
            with mock.patch.dict(os.environ, {"LD_LIBRARY_PATH": "/orbit", "LD_LIBRARY_PATH_ORIG": "/mine"}):
                python.release_libraries()
                self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/mine")
            with mock.patch.dict(os.environ, {"LD_LIBRARY_PATH": "/orbit"}):
                python.release_libraries()
                self.assertNotIn("LD_LIBRARY_PATH", os.environ)


class PackagesTests(GitTestCase):
    columns, rows = 110, 40

    def test_new_versions_are_marked_and_updated(self):
        self.repo.write("package.json", '{"dependencies": {"vite": "1"}}')
        [(tool, inside, install)] = packages.places()
        self.assertEqual((tool.name, inside, install.name), ("npm", "", "npm install"))
        answer = '{"vite": {"current": "1.0.0", "latest": "7.0.0"}, "same": {"current": "2", "latest": "2"}}'
        fake = tool._replace(outdated=[sys.executable, "-c", f"print({answer!r})"])
        with mock.patch.object(packages, "_run") as ran:
            self.act(lambda: packages.outdated(fake, inside), assert_on_screen("1.0.0 → 7.0.0"), char(" "), enter())
        self.assertEqual(ran.call_args[0][0], ["npm", "install", "vite@latest"])

    def test_everything_up_to_date_and_a_tool_that_fails(self):
        tool = packages.TOOLS["python"](self.repo.path)
        ok = tool._replace(outdated=[sys.executable, "-c", "print('[]')"])
        self.assertIn("latest version", self.act(lambda: packages.outdated(ok, "")))
        bad = tool._replace(outdated=[sys.executable, "-c", "raise SystemExit('no network')"], read=packages._npm)
        self.assertIn("latest version", self.act(lambda: packages.outdated(bad._replace(read=packages._npm), "")))
        broken = tool._replace(outdated=[sys.executable, "-c", "print('this is not json')"])
        self.assertIn("could not answer", self.act(lambda: packages.outdated(broken, "")))

    @staticmethod
    def says(text, code=0):
        return [sys.executable, "-c", f"import sys; print({text!r}); sys.exit({code})"]

    def test_with_everything_installed_nothing_is_installed_again(self):
        """Old: it installed everything again, also when there was nothing to do."""
        self.repo.write("requirements.txt", "rich\n")
        [(tool, inside, install)] = packages.places()
        report = json.dumps({"install": [{"metadata": {"name": "rich", "version": "14.0"}}]})
        with mock.patch.object(runner, "run_task") as ran:
            nothing = tool._replace(lacks=self.says('{"install": []}'))
            lacks = tool._replace(lacks=self.says(report))
            self.act(
                lambda: packages.install_what_lacks(nothing, inside, install), assert_on_screen("is installed"), esc()
            )
            ran.assert_not_called()
            self.act(lambda: packages.install_what_lacks(lacks, inside, install), assert_on_screen("- rich"), enter())
            ran.assert_called_once_with(install)

    def test_adding_one_says_what_it_is_and_writes_it_down(self):
        self.repo.write("requirements.txt", "rich==14.0\n")
        [(tool, inside, _)] = packages.places()
        there = json.dumps({"install": [{"metadata": {"name": "requests", "version": "2.32", "summary": "HTTP"}}]})
        tool = tool._replace(find=lambda name: self.says(there) if name == "requests" else self.says("", 1))
        with mock.patch.object(packages, "_run", return_value=True) as ran:
            self.act(
                lambda: packages.add(tool, inside),
                *text("requests reqqqests"),
                enter(),
                assert_on_screen("2.32  HTTP"),
                assert_on_screen("there is none with that name"),
                enter(),
                assert_on_screen("Write it in requirements.txt?"),
                enter(),
            )
        self.assertEqual(ran.call_args[0][0][-1:], ["requests"])
        self.assertEqual((self.repo.path / "requirements.txt").read_text(), "rich==14.0\nrequests\n")

    def test_the_ones_to_remove_are_chosen_from_a_list(self):
        self.repo.write("requirements.txt", "# mine\nrich==14.0\nRuff\n")
        [(tool, inside, _)] = packages.places()
        tool = tool._replace(has=self.says('[{"name": "pip", "version": "26"}, {"name": "ruff", "version": "0.17"}]'))
        with mock.patch.object(packages, "_run", return_value=True) as ran:
            self.act(lambda: packages.remove(tool, inside), char(" "), enter(), enter())
        self.assertEqual(ran.call_args[0][0][-1:], ["ruff"])
        self.assertEqual((self.repo.path / "requirements.txt").read_text(), "# mine\nrich==14.0\n")

    def test_what_each_tool_answers(self):
        self.assertEqual(
            packages._cargo_find(
                "serde", 0, 'serde_json = "1.1"    # JSON\nserde = "1.0"    # A framework\n... and 9 more'
            ),
            [("serde", "1.0", "A framework"), ("serde_json", "1.1", "JSON")],
        )
        tree = '{"dependencies": {"a": {"version": "1.0"}, "b": {"missing": true}}}'
        self.assertEqual((packages._npm_has(tree), packages._npm_lacks(tree)), ([("a", "1.0")], ["b"]))
        self.assertEqual(packages._npm_find("vue", 0, '{"name": "vue", "version": "3.5"}'), [("vue", "3.5", "")])
        for typed in ("vue@3", "@vue/core@3", "django>=5", "uvicorn[standard]", "a==1; python_version<'3'"):
            self.assertIn(packages._alone(typed), ("vue", "@vue/core", "django", "uvicorn", "a"))

    def test_an_option_is_not_a_package(self):
        self.assertEqual(packages.package_names("vite, vue@3  ruff"), ["vite", "vue@3", "ruff"])
        for typed in ("", "--index-url http://bad", "vite -g"):
            with self.assertRaises(ValueError):
                packages.package_names(typed)


@unittest.skipIf(GIT is None, "Git is not installed")
class ActivityTests(GitTestCase):
    columns, rows = 120, 36

    def test_only_the_users_commits_of_every_project(self):
        self.repo.write("b.txt", "b")
        self.repo.git("add", "-A")
        self.repo.git("-c", "user.name=Other", "-c", "user.email=other@x.com", "commit", "-qm", "of another")
        copy = TempRepo(init=False)
        self.addCleanup(copy.cleanup)
        self.repo.git("clone", "-q", ".", str(copy.path / "copy"))  # the same commit in two folders counts once
        P.projects = [{**P.projects[0]}, {**P.projects[0], "name": "Copy", "folder": str(copy.path / "copy")}]
        self.install(
            wait_for("1 commit"),
            assert_on_screen("first"),
            key("left"),
            assert_on_screen("You made no commits"),
            key("home"),
            assert_on_screen("first"),
            esc(),
        )
        activity.show()

    def test_days_in_a_row(self):
        today = datetime.date(2026, 12, 25)
        days = {today - datetime.timedelta(days=n) for n in (1, 2, 3, 5)}
        self.assertEqual(activity.streak(days, today), 3)  # today still has none
        self.assertEqual(activity.streak(days | {today}, today), 4)
        self.assertEqual(activity.streak(set(), today), 0)


if __name__ == "__main__":
    unittest.main()
