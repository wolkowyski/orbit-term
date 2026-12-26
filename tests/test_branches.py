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
        self.repo.commit("b.txt", "b", "branch b")
        self.act(branches.switch_branch, char("1"), enter())
        self.assertEqual(repo.current_branch(), "main")
        said = self.act(branches.merge_branch, char("1"), enter(), assert_on_screen("branch b"), char("y"))
        self.assertTrue((self.repo.path / "b.txt").exists())
        self.assertIn("now includes what was in 'feature'", said)
        said = self.act(branches.delete_branch, char("1"), enter())
        self.assertNotIn("feature", repo.list_branches())
        self.assertIn("nothing was lost", said)

    def test_invalid_branch_name(self):
        said = self.act(branches.create_branch, *text("with space"), enter(), assert_on_screen("isn't valid"), enter())
        self.assertEqual(repo.current_branch(), "main")
        self.assertEqual(said.strip(), "")

    def test_merge_with_conflict_keeping_the_incoming_version(self):
        self.repo.git("switch", "-q", "-c", "other")
        self.repo.commit("a.txt", "from other\n", "other changes a")
        self.repo.git("switch", "-q", "main")
        self.repo.commit("a.txt", "from main\n", "main changes a")
        said = self.act(
            branches.merge_branch, char("1"), enter(), char("y"), assert_on_screen("which version?"), char("2"), enter()
        )
        self.assertEqual((self.repo.path / "a.txt").read_text(), "from other\n")
        self.assertIn("the version from 'other'", said)

    def test_leaving_in_the_middle_of_a_merge_cancels_it(self):
        """Old: Ctrl+C in plain text left the repository with the merge half done."""
        self.repo.half_merge(start=False)
        answers = iter(["1", "y"])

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
        self.repo.git("switch", "-q", "-c", "loose")
        self.repo.commit("c.txt", "c", "only in loose")
        self.repo.git("switch", "-q", "main")
        self.act(
            branches.delete_branch, char("1"), enter(), assert_on_screen("only in loose"), *text("DELETE"), enter()
        )
        self.assertNotIn("loose", repo.list_branches())
        self.act(
            trash_menu.trash_menu,
            assert_on_screen("1 commit from the branch loose"),
            char("1"),
            enter(),
            char("1"),
            enter(),
            enter(),
            assert_on_screen("on the branch «loose»"),
            enter(),
        )
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "loose"), "only in loose")

    def test_a_branch_stays_if_the_trash_cannot_keep_it(self):
        self.repo.git("switch", "-q", "-c", "loose")
        self.repo.commit("c.txt", "c", "only in loose")
        self.repo.git("switch", "-q", "main")
        with mock.patch("orbit.core.trash.save_commits", side_effect=OSError("disk full")):
            said = self.act(branches.delete_branch, char("1"), enter(), *text("DELETE"), enter())
        self.assertIn("nothing was removed", said)
        self.assertIn("loose", repo.list_branches())

    def test_delete_repository(self):
        self.act(branches.delete_repository, *text("DELETE"), enter())
        self.assertFalse((self.repo.path / ".git").exists())
        self.assertTrue((self.repo.path / "a.txt").exists())


class GitMenuTests(GitTestCase):
    rows = 40

    def test_menu_runs_an_option_pauses_and_goes_back(self):
        self.act(
            git_menu.git_menu,
            assert_on_screen("Git"),
            assert_on_screen("main"),
            char("1"),
            enter(),
            assert_on_screen("There are no changes to save."),
            enter(),
            assert_on_screen("Git"),
            esc(),
        )

    def test_menu_search_finds_an_option(self):
        self.act(git_menu.git_menu, *text("history"), enter(), assert_on_screen("first"), esc(), esc())

    def test_menu_leaves_when_the_repository_is_deleted(self):
        said = self.act(
            git_menu.git_menu, *text("delete the repo"), enter(), *text("DELETE"), enter(), enter(), enter()
        )
        self.assertIn("There's no repository", said)

    def test_a_half_done_merge_is_said_on_top(self):
        self.repo.half_merge()
        self.act(git_menu.git_menu, assert_on_screen("There is a merge half done"), esc())

    def test_a_commit_does_not_show_gits_english_warning_about_ignored_folders(self):
        """Old: with a virtual environment, every commit said «The following paths are ignored...» in English."""
        P.current.set("environments", [{"name": "Python", "folder": ".venv", "binding": ""}])
        self.repo.write(".venv/x", "x")
        self.repo.write(".gitignore", ".venv/\n")
        self.assertNotIn("ignored", self.act(versions.make_commit, *text("with gitignore"), enter()))
        self.assertEqual(self.log()[0], "with gitignore")

    def test_git_is_read_in_english_whatever_the_computer_speaks(self):
        """Old: with a computer in Spanish, Orbit did not understand what Git said (nor find lost commits)."""
        self.addCleanup(os.environ.update, {k: os.environ.get(k, "") for k in ("LANG", "LC_ALL", "LANGUAGE")})
        os.environ.update(LANG="es_AR.UTF-8", LC_ALL="es_AR.UTF-8", LANGUAGE="es")
        self.assertEqual(run("log", "not-there").error, "I can't find that commit.")


if __name__ == "__main__":
    unittest.main()
