"""Branches, merges and the Git menu."""

import os
import unittest
from unittest import mock

from support import GitTestCase, assert_on_screen, char, enter, esc, text

from orbit import ui
from orbit.core import project as P
from orbit.git import branches, repo, trash_menu, versions
from orbit.git import menu as git_menu
from orbit.git.runner import run
from orbit.ui.session import Session


class BranchTests(GitTestCase):
    def test_create_switch_merge_and_delete(self):
        self.act(branches.create_branch, *text("feature"), enter())
        self.assertEqual(repo.current_branch(), "feature")
        self.repo.commit("b.txt", "b", "rama b")
        self.act(branches.switch_branch, char("1"), enter())
        self.assertEqual(repo.current_branch(), "main")
        said = self.act(branches.merge_branch, char("1"), enter(), assert_on_screen("rama b"), char("s"))
        self.assertTrue((self.repo.path / "b.txt").exists())
        self.assertIn("ahora incluye lo de 'feature'", said)
        said = self.act(branches.delete_branch, char("1"), enter())
        self.assertNotIn("feature", repo.list_branches())
        self.assertIn("no se perdió nada", said)

    def test_invalid_branch_name(self):
        said = self.act(
            branches.create_branch, *text("con espacio"), enter(), assert_on_screen("Nombre no válido"), enter()
        )
        self.assertEqual(repo.current_branch(), "main")
        self.assertEqual(said.strip(), "")

    def test_merge_with_conflict_keeping_the_incoming_version(self):
        self.repo.git("switch", "-q", "-c", "otra")
        self.repo.commit("a.txt", "de otra\n", "otra cambia a")
        self.repo.git("switch", "-q", "main")
        self.repo.commit("a.txt", "de main\n", "main cambia a")
        said = self.act(
            branches.merge_branch, char("1"), enter(), char("s"), assert_on_screen("¿qué versión?"), char("2"), enter()
        )
        self.assertEqual((self.repo.path / "a.txt").read_text(), "de otra\n")
        self.assertIn("se queda la versión de 'otra'", said)

    def test_leaving_in_the_middle_of_a_merge_cancels_it(self):
        """Old: Ctrl+C in plain text left the repository with the merge half done."""
        self.repo.half_merge(start=False)
        answers = iter(["1", "s"])

        def answer(_=""):
            try:
                return next(answers)
            except StopIteration:
                raise KeyboardInterrupt from None

        previous = ui.current()
        self.addCleanup(ui.use, previous)
        ui.use(Session(None, input_function=answer, output=lambda *_, **__: None))
        with self.assertRaises(KeyboardInterrupt):
            branches.merge_branch()
        self.assertFalse(repo.merging())
        self.assertEqual(self.repo.git("status", "--porcelain"), "")

    def test_the_age_of_the_branches_orders_them(self):
        for name in ("b", "a", "c"):
            self.repo.git("branch", name)
        for name, when in (("b", 100), ("a", 300), ("c", 200)):
            self.repo.git("config", f"branch.{name}.creado", str(when))
        self.assertEqual(repo.list_branches()[1:], ["a", "c", "b"])  # main has no mark: its reflog says just now

    def test_a_deleted_branch_that_was_not_merged_comes_back_from_the_trash(self):
        self.repo.git("switch", "-q", "-c", "suelta")
        self.repo.commit("c.txt", "c", "solo en suelta")
        self.repo.git("switch", "-q", "main")
        self.act(
            branches.delete_branch, char("1"), enter(), assert_on_screen("solo en suelta"), *text("BORRAR"), enter()
        )
        self.assertNotIn("suelta", repo.list_branches())
        self.act(
            trash_menu.trash_menu,
            assert_on_screen("1 commit de la rama suelta"),
            char("1"),
            enter(),
            char("1"),
            enter(),
            enter(),
            assert_on_screen("están en la rama «suelta»"),
            enter(),
        )
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "suelta"), "solo en suelta")

    def test_a_branch_stays_if_the_trash_cannot_keep_it(self):
        self.repo.git("switch", "-q", "-c", "suelta")
        self.repo.commit("c.txt", "c", "solo en suelta")
        self.repo.git("switch", "-q", "main")
        with mock.patch("orbit.core.trash.save_commits", side_effect=OSError("disco lleno")):
            said = self.act(branches.delete_branch, char("1"), enter(), *text("BORRAR"), enter())
        self.assertIn("no se borró nada", said)
        self.assertIn("suelta", repo.list_branches())

    def test_delete_repository(self):
        self.act(branches.delete_repository, *text("BORRAR"), enter())
        self.assertFalse((self.repo.path / ".git").exists())
        self.assertTrue((self.repo.path / "a.txt").exists())


class GitMenuTests(GitTestCase):
    rows = 40

    def test_menu_runs_an_option_pauses_and_goes_back(self):
        self.act(
            git_menu.git_menu,
            assert_on_screen("Menú de Git"),
            assert_on_screen("main"),
            char("1"),
            enter(),
            assert_on_screen("No hay cambios que guardar."),
            enter(),
            assert_on_screen("Menú de Git"),
            esc(),
        )

    def test_menu_search_finds_an_option(self):
        self.act(git_menu.git_menu, *text("historial"), enter(), assert_on_screen("primero"), esc(), esc())

    def test_menu_leaves_when_the_repository_is_deleted(self):
        said = self.act(git_menu.git_menu, *text("borrar el repo"), enter(), *text("BORRAR"), enter(), enter(), enter())
        self.assertIn("Ya no hay repositorio", said)

    def test_a_half_done_merge_is_said_on_top(self):
        self.repo.half_merge()
        self.act(git_menu.git_menu, assert_on_screen("Hay una fusión a medias"), esc())

    def test_a_commit_does_not_show_gits_english_warning_about_ignored_folders(self):
        """Old: with a virtual environment, every commit said «The following paths are ignored...» in English."""
        P.current.set("environments", [{"nombre": "Python", "carpeta": ".venv", "binding": ""}])
        self.repo.write(".venv/x", "x")
        self.repo.write(".gitignore", ".venv/\n")
        self.assertNotIn("ignored", self.act(versions.make_commit, *text("con gitignore"), enter()))
        self.assertEqual(self.log()[0], "con gitignore")

    def test_git_is_read_in_english_whatever_the_computer_speaks(self):
        """Old: with a computer in Spanish, Orbit did not understand what Git said (nor find lost commits)."""
        self.addCleanup(os.environ.update, {k: os.environ.get(k, "") for k in ("LANG", "LC_ALL", "LANGUAGE")})
        os.environ.update(LANG="es_AR.UTF-8", LC_ALL="es_AR.UTF-8", LANGUAGE="es")
        self.assertEqual(run("log", "no-existe").error, "No encuentro ese commit.")


if __name__ == "__main__":
    unittest.main()
