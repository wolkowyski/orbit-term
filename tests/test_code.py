"""Looking at the code: files, texts, TODOs, statistics, what can be cleaned, commands, packages and the activity."""

import datetime
import os
import socket
import subprocess
import sys
import threading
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

from orbit.core import project as P
from orbit.core import python, test_results
from orbit.project import activity, clean, code, commands, files_screen, packages, runner, venvs
from orbit.stacks import START, Task


class CodeTests(GitTestCase):
    columns, rows = 120, 40

    def setUp(self):
        super().setUp()
        self.repo.write("src/app.js", "// TODO(ana): validar el correo\nconst uno = 1;\nfunction sumar() {}\n")
        self.repo.write("src/util.py", "x = 'TODO en un texto no cuenta'\n\n# FIXME: lento\n")
        self.repo.write("foto.png", "\0\0\0TODO: no\n")
        self.repo.write("node_modules/x/index.js", "// TODO: ajeno\n")
        self.repo.write(".gitignore", "node_modules/\n__pycache__/\ndist/\n")

    def test_files_are_the_ones_git_would_keep_or_the_own_ones_without_git(self):
        expected = [".gitignore", "a.txt", "foto.png", "src/app.js", "src/util.py"]
        self.assertEqual(sorted(code.files()), expected)
        (self.repo.path / ".git").rename(self.repo.path / "sin git")
        self.assertEqual(sorted(f for f in code.files() if not f.startswith("sin git")), expected)

    def test_marks_left_in_the_code(self):
        self.act(
            code.show_marks,
            assert_on_screen("2 resultados"),
            assert_on_screen("TODO  validar el correo"),
            assert_on_screen("FIXME  lento"),
            esc(),
        )

    def test_searching_opens_the_file_at_the_line(self):
        with mock.patch.object(code, "open_in_editor") as editor:
            self.act(
                code.search_text,
                *text("sumar"),
                enter(),
                assert_on_screen("function sumar() {}"),
                enter(),
                enter(),
                esc(),
            )
        self.assertEqual((editor.call_args[0][0].name, editor.call_args[0][1]), ("app.js", 3))
        self.assertIn("No encontré", self.act(code.search_text, *text("SUMAR"), enter()))  # with capitals, exact

    def test_what_the_project_is_made_of(self):
        self.assertEqual(code.languages(), [("JavaScript", 1, 3), ("Python", 1, 2)])
        said = self.act(code.show_statistics, assert_on_screen("JavaScript · 1"), esc())
        self.assertIn("Orbit Test", said)

    def test_any_file_with_a_few_letters(self):
        self.assertLess(files_screen.score("app", "src/app.js"), files_screen.score("app", "a/p/otro_p.js"))
        self.assertIsNone(files_screen.score("xyz", "src/app.js"))
        with mock.patch.object(files_screen, "open_in_editor") as editor:
            self.act(
                files_screen.show,
                assert_on_screen("src/"),
                *text("util"),
                assert_on_screen("FIXME: lento"),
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
        self.repo.git("commit", "-qm", "propio")
        found = [path.relative_to(self.repo.path).as_posix() for path in clean.candidates()]
        self.assertEqual(found, ["dist", "node_modules", "src/__pycache__"])  # «build» is not ignored by Git

    def test_the_marked_ones_are_deleted(self):
        self.repo.write("__pycache__/a.pyc", "x" * 3000)
        self.repo.write("node_modules/a.js", "x" * 1500)
        said = self.act(
            clean.clean, assert_on_screen("node_modules/"), assert_on_screen("Borrar lo marcado (1)"), enter()
        )
        self.assertIn("liberaste 3.0 KB", said)
        self.assertFalse((self.repo.path / "__pycache__").exists())
        self.assertTrue((self.repo.path / "node_modules").exists())


class CommandsTests(GitTestCase):
    columns, rows = 110, 40

    def setUp(self):
        super().setUp()
        self.repo.write("package.json", '{"scripts": {"dev": "vite", "lint": "eslint"}}')

    def test_the_ones_found_and_the_ones_of_the_user(self):
        self.act(
            commands.commands_menu,
            assert_on_screen("dev"),
            char("+"),
            enter(),
            *text("echo hola"),
            enter(),
            ctrl("a"),
            *text("saludar"),
            enter(),
            assert_on_screen("saludar"),
            on_text("Cambiar o borrar"),
            char("1"),
            enter(),
            on_text("Borrarlo"),
            assert_on_screen("Agregar un comando"),
            esc(),
        )
        self.assertEqual(P.current.commands, [])

    def test_a_command_runs_in_the_projects_folder_with_the_shell(self):
        P.current.set(
            "commands", [{"nombre": "ver", "comando": "git rev-parse --show-prefix && echo listo", "carpeta": ""}]
        )
        code = []
        said = self.act(
            lambda: code.append(runner.run_task(runner.own_tasks()[0])), wait_for("Volver al menú"), enter()
        )
        self.assertEqual(code, [0])
        self.assertIn("listo", said)

    def test_a_program_that_is_not_installed_is_said(self):
        said = self.act(lambda: runner.run_task(Task("x", ["programa-que-no-existe"], START)))
        self.assertIn("«programa-que-no-existe» no está instalado", said)

    def test_a_page_without_anything_to_start_it_is_served(self):
        (self.repo.path / "package.json").unlink()
        self.repo.write("index.html", "<h1>hola</h1>")
        pages = []

        def visit(terminal):
            """Waits for the browser to be opened and asks for the page, as it would."""
            if not browser.called:
                terminal.script.insert(0, visit)
                return WAIT
            pages.append(urllib.request.urlopen(browser.call_args[0][0], timeout=5).read())
            return [esc()]

        with mock.patch("webbrowser.open") as browser:
            self.act(runner.start_program, visit)
        self.assertEqual(pages, [b"<h1>hola</h1>"])

    def test_a_page_never_uses_a_port_that_is_taken(self):
        page = Task("index.html", ["python", "-m", "http.server", "8000", "--bind", "127.0.0.1"], START, source="Web")
        with socket.create_server(("127.0.0.1", 0)) as taken:
            command, _, _ = runner.prepare(page)
            self.assertNotIn(command[3], ("8000", str(taken.getsockname()[1])))

    def test_the_browser_waits_for_a_server_that_takes_long(self):
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        with mock.patch("webbrowser.open") as browser:
            opener = threading.Thread(target=runner._open_when_it_answers, args=(port, "address"), daemon=True)
            opener.start()
            opener.join(0.5)
            browser.assert_not_called()
            with socket.create_server(("127.0.0.1", port)):
                opener.join(10)
            browser.assert_called_once_with("address")

    def test_what_starts_can_be_the_users(self):
        self.assertEqual(runner.shown(runner.start_task()), "npm run dev")
        P.current.set("commands", [{"nombre": "start", "comando": "make", "carpeta": ""}])
        self.assertEqual(runner.shown(runner.start_task()), "make")
        P.current.set("start", "npm run otro")
        self.assertEqual(runner.shown(runner.start_task()), "npm run otro")

    def test_a_task_that_ends_badly_is_remembered_as_failed_tests(self):
        P.current.set("tests_command", f'"{sys.executable}" -c "raise SystemExit(3)"')
        self.act(runner.run_tests, wait_for("Volver al menú"), enter())
        self.assertFalse(test_results.last(P.current.folder_text)[0])


class PythonEnvironmentTests(GitTestCase):
    columns, rows = 110, 30

    def make(self, folder):
        python = venvs.python_of(self.repo.path / folder)
        python.parent.mkdir(parents=True)
        python.write_text("")

    def test_the_environment_of_the_project_goes_first(self):
        self.assertIsNone(venvs.for_task(Task("x", ["python"], START)))
        self.make(".venv")
        found = venvs.for_task(Task("x", ["python"], START))
        self.assertEqual(found["carpeta"], ".venv")
        first = runner.environment_for(found)["PATH"].split(os.pathsep)[0]
        self.assertEqual(first, str(venvs.programs_of(self.repo.path / ".venv")))

    def test_with_several_it_asks_and_the_qt_one_is_told_to_the_program(self):
        self.make("seis")
        self.make("dos")
        P.current.set(
            "environments",
            [
                {"nombre": "PySide6", "carpeta": "seis", "binding": "pyside6"},
                {"nombre": "PySide2", "carpeta": "dos", "binding": "pyside2"},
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
            P.current.environments, [{"nombre": "Python 3.99 · PySide6", "carpeta": ".venv", "binding": "pyside6"}]
        )
        self.assertIn(".venv", (self.repo.path / ".gitignore").read_text())
        self.assertIn("Entorno listo", said)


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
        answer = '{"vite": {"current": "1.0.0", "latest": "7.0.0"}, "igual": {"current": "2", "latest": "2"}}'
        fake = tool._replace(outdated=[sys.executable, "-c", f"print({answer!r})"])
        with mock.patch.object(packages, "_run") as ran:
            self.act(lambda: packages.outdated(fake, inside), assert_on_screen("1.0.0 → 7.0.0"), char(" "), enter())
        self.assertEqual(ran.call_args[0][0], ["npm", "install", "vite@latest"])

    def test_everything_up_to_date_and_a_tool_that_fails(self):
        tool = packages.TOOLS["python"](self.repo.path)
        ok = tool._replace(outdated=[sys.executable, "-c", "print('[]')"])
        self.assertIn("última versión", self.act(lambda: packages.outdated(ok, "")))
        bad = tool._replace(outdated=[sys.executable, "-c", "raise SystemExit('sin red')"], read=packages._npm)
        self.assertIn("última versión", self.act(lambda: packages.outdated(bad._replace(read=packages._npm), "")))
        broken = tool._replace(outdated=[sys.executable, "-c", "print('esto no es json')"])
        self.assertIn("no pudo responder", self.act(lambda: packages.outdated(broken, "")))

    def test_an_option_is_not_a_package(self):
        self.assertEqual(packages.package_names("vite, vue@3  ruff"), ["vite", "vue@3", "ruff"])
        for typed in ("", "--index-url http://malo", "vite -g"):
            with self.assertRaises(ValueError):
                packages.package_names(typed)


@unittest.skipIf(GIT is None, "Git is not installed")
class ActivityTests(GitTestCase):
    columns, rows = 120, 36

    def test_only_the_users_commits_of_every_project(self):
        self.repo.write("b.txt", "b")
        self.repo.git("add", "-A")
        self.repo.git("-c", "user.name=Otra", "-c", "user.email=otra@x.com", "commit", "-qm", "ajeno")
        copy = TempRepo(init=False)
        self.addCleanup(copy.cleanup)
        self.repo.git("clone", "-q", ".", str(copy.path / "copia"))  # the same commit in two folders counts once
        P.projects = [{**P.projects[0]}, {**P.projects[0], "nombre": "Copia", "carpeta": str(copy.path / "copia")}]
        self.install(
            wait_for("1 commit"),
            assert_on_screen("primero"),
            key("left"),
            assert_on_screen("no hiciste commits"),
            key("home"),
            assert_on_screen("primero"),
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
