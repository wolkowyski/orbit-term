"""One test for each problem found in the review of December 2026, so it cannot come back. Each docstring says
what used to happen."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import GIT, TempRepo, UITestCase, char, enter, esc, text, assert_on_screen
from test_git import GitTestCase
from menu import i18n, ui
from menu.core import store
from menu.core import project as P
from menu.git import rename, repo, versions
from menu.project.list_screen import ProjectListScreen
from menu.project.runner import discover_arguments
from menu.ui.menu_screen import item
from menu.ui.text import split_rows_by_words, strip_ansi


class TestsFolderTests(unittest.TestCase):
    def test_a_tests_folder_without_init_runs(self):
        """Old: «Iniciar tests» ended in an ImportError when the tests folder had no __init__.py."""
        project = TempRepo(init=False)
        self.addCleanup(project.cleanup)
        project.write("app.py", "VALOR = 3\n")
        project.write("tests/test_app.py", "import unittest\nimport app\n\n"
                      "class T(unittest.TestCase):\n    def test_valor(self):\n        self.assertEqual(app.VALOR, 3)\n")
        for with_init in (False, True):
            if with_init:
                project.write("tests/__init__.py", "")
            arguments = discover_arguments(project.path, Path("tests"))
            self.assertEqual(arguments[-1], "." if with_init else "tests")
            script = f"import sys, unittest; sys.argv = {arguments!r}; unittest.main(module=None)"
            result = subprocess.run([sys.executable, "-c", script], cwd=project.path, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Ran 1 test", result.stderr)


@unittest.skipIf(GIT is None, "Git is not installed")
class RenameReviewTests(GitTestCase):
    def test_renaming_keeps_the_rest_of_the_message(self):
        """Old: renaming a commit dropped every line of its message after the first."""
        self.repo.write("a.txt", "dos\n")
        self.repo.git("commit", "-q", "-am", "segundo\n\nPor qué: lo pidió el profe.")
        self.repo.commit("a.txt", "tres\n", "tercero")
        self.act(rename.rename_commit, char("1"), enter(), char("2"), enter(), *text("SEGUNDO"), enter(),
                 assert_on_screen("El resto del mensaje"), *text("RENOMBRAR"), enter())
        self.assertEqual(self.repo.git("log", "-1", "--format=%B", "HEAD~1"), "SEGUNDO\n\nPor qué: lo pidió el profe.")
        self.act(rename.rename_commit, char("1"), enter(), char("1"), enter(), *text("TERCERO"), enter(), char("s"))
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "HEAD"), "TERCERO")

    def test_renaming_a_commit_already_on_github_warns(self):
        """Old: nothing said that the commit was already uploaded and would need a forced upload."""
        remote = Path(tempfile.mkdtemp(prefix="remoto con espacio "))
        self.addCleanup(__import__("shutil").rmtree, remote, True)
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        self.repo.git("remote", "add", "origin", str(remote))
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.act(rename.rename_commit, char("1"), enter(), char("1"), enter(), *text("nuevo"), enter(),
                 assert_on_screen("ya está subido a GitHub (origin/main)"), esc())


@unittest.skipIf(GIT is None, "Git is not installed")
class GitTextsTests(GitTestCase):
    def test_a_commit_does_not_show_gits_english_warning_about_ignored_folders(self):
        """Old: with a virtual environment, every commit said «The following paths are ignored...» in English."""
        P.current.set("environments", [{"nombre": "Python", "carpeta": ".venv", "binding": ""}])
        (self.repo.path / ".venv").mkdir()
        (self.repo.path / ".venv" / "x").write_text("x")
        self.repo.write(".gitignore", ".venv/\n")
        said = self.act(versions.make_commit, *text("con gitignore"), enter())
        self.assertNotIn("ignored", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s"), "con gitignore")

    def test_a_new_repository_leaves_out_what_python_writes(self):
        """Old: the first commit (and later ones) uploaded __pycache__ folders and .pyc files."""
        fresh = TempRepo(init=False)
        self.addCleanup(fresh.cleanup)
        fresh.write("main.py", "print('hola')\n")
        fresh.write("__pycache__/main.cpython-313.pyc", "x")
        P.current.data["carpeta"] = str(fresh.path)
        self.act(versions.initialize, char("s"), enter())
        tracked = fresh.git("ls-files").splitlines()
        self.assertIn(".gitignore", tracked)
        self.assertNotIn("__pycache__/main.cpython-313.pyc", tracked)
        self.assertIn("__pycache__/", (fresh.path / ".gitignore").read_text(encoding="utf-8"))

    def test_the_gitignore_is_not_filled_twice(self):
        folder = TempRepo(init=False)
        self.addCleanup(folder.cleanup)
        self.assertEqual(repo.ensure_gitignore(folder.path)[0], ["__pycache__/", "*.py[cod]"])
        self.assertEqual(repo.ensure_gitignore(folder.path)[0], [])


class ScreenTextTests(UITestCase):
    def test_the_list_help_bar_mentions_remove_mode_only_in_remove_mode(self):
        """Old: the project list always said «Esc salir del modo quitar», also outside that mode."""
        project = store.new_project("Uno", tempfile.gettempdir())
        screen = ProjectListScreen([project])
        normal = "\n".join(screen.render(80, 24).lines)
        self.assertNotIn("modo quitar", normal.split("Elige una opción")[-1])
        screen.removing = True
        removing = "\n".join(screen.render(80, 24).lines)
        self.assertIn("Esc salir del modo quitar", removing)

    def test_the_english_opening_does_not_say_ready_twice(self):
        """Old: «getting the colors ready ready»."""
        english = i18n.read_language("en")
        self.assertFalse(english["splash.boot_ok"].lower() in english["splash.boot_theme"].lower().split())

    def test_lists_in_questions_are_centered_as_a_block(self):
        """Old: each file of a list was centered on its own, so the list looked like stairs."""
        self.install(enter())
        ui.dialog("Lista", ["   - a.txt", "   - una/carpeta/mucho/mas/larga/archivo.txt"], [("Ok", "ok")])
        lines = self.terminal.screen.lines()
        short = next(line for line in lines if line.strip() == "- a.txt")
        long = next(line for line in lines if "archivo.txt" in line)
        self.assertEqual(short.index("-"), long.index("-"))

    def test_menu_numbers_line_up_from_9_to_10(self):
        """Old: «9.» and «10.» started in the same column, so their texts were one column apart."""
        self.install(enter())
        ui.menu([item(str(n), f"opción {n}") for n in range(8, 12)])
        lines = self.terminal.screen.lines()
        nine = next(line for line in lines if "opción 9" in line)
        ten = next(line for line in lines if "opción 10" in line)
        self.assertEqual(nine.index("opción"), ten.index("opción"))

    def test_long_messages_break_between_words(self):
        """Old: a long message was cut in the middle of a word («hicist/e»)."""
        rows = [strip_ansi(r) for r in split_rows_by_words("para que no se mezclen con lo que hiciste después", 30)]
        self.assertTrue(all(len(r) <= 30 for r in rows))
        self.assertEqual("".join(rows), "para que no se mezclen con lo que hiciste después")
        self.assertTrue(all(r.endswith(" ") for r in rows[:-1]))


if __name__ == "__main__":
    unittest.main()
