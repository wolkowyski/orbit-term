"""What changes the history: going back, deleting commits, recovering them and renaming them."""

import unittest

from support import GitTestCase, assert_on_screen, char, enter, esc, on_text, text

from orbit.core import project as P
from orbit.git import history, rename, sync

BACK = [enter(), esc()]  # what was said is read, and the menu where it began is there again


class HistoryTests(GitTestCase):
    def setUp(self):
        super().setUp()
        self.second = self.repo.commit("a.txt", "two\n", "second")

    def test_history_view(self):
        self.act(history.show_history, assert_on_screen("second"), assert_on_screen("first"), esc())

    def test_commits_are_found_by_message_code_and_author(self):
        found = [
            assert_on_screen("second"),
            assert_on_screen("1 commit"),
            enter(),
            assert_on_screen("-one"),
            esc(),
            esc(),
        ]
        self.act(history.search_commits, *text("SEGU"), enter(), *found)
        self.act(history.search_commits, *text("two"), on_text("In the code"), *found)
        self.act(history.search_commits, *text("orbit"), on_text("By person"), assert_on_screen("2 commits"), esc())
        self.assertIn("I did not find «nothing»", self.act(history.search_commits, *text("nothing"), enter()))

    def test_if_the_commit_of_the_way_back_fails_nothing_changes(self):
        """Old: it said «Listo» without having saved anything."""
        hook = self.repo.path / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        said = self.act(history.revert_to_commit, char("2"), enter(), esc(), char("y"))
        self.assertIn("everything stayed as it was", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "two\n")
        self.assertEqual(self.repo.git("status", "--porcelain"), "")

    def test_a_folder_left_out_keeps_its_unsaved_work_when_going_back(self):
        """Old: only files were kept, not the ones of a folder: their changes were lost."""
        self.repo.commit("docs/n.md", "v1\n", "docs")
        self.repo.commit("docs/n.md", "v2\n", "more docs")
        P.current.set("excluded", ["docs"])
        for action in (
            lambda: self.act(history.revert_to_commit, char("2"), enter(), esc(), char("y")),
            lambda: self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("DELETE"), enter()),
        ):
            self.repo.write("docs/n.md", "unsaved\n")
            action()
            self.assertEqual((self.repo.path / "docs" / "n.md").read_text(), "unsaved\n")

    def test_without_a_branch_nothing_is_deleted_nor_uploaded(self):
        self.repo.git("checkout", "-q", "--detach", "HEAD~1")
        for action in (history.delete_last_commits, sync.upload, rename.rename_one):
            self.assertIn("without being on any branch", self.act(action))

    def test_revert_to_commit_keeps_history(self):
        said = self.act(history.revert_to_commit, char("2"), enter(), esc(), char("y"))
        self.assertEqual((self.repo.path / "a.txt").read_text(), "one\n")
        self.assertEqual(len(self.log()), 3)
        self.assertIn("Back to the state of", self.log()[0])
        self.assertIn("Done. To come back", said)

    def test_delete_last_commits_and_recover_them(self):
        self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("DELETE"), enter())
        self.assertEqual(self.log(), ["first"])
        said = self.act(
            history.recover_commits,
            assert_on_screen("second"),
            char("1"),
            enter(),
            char("1"),
            enter(),
            *text("rescue"),
            enter(),
            *BACK,
        )
        self.assertIn("'rescue'", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "rescue"), "second")

    def test_a_commit_in_the_trash_is_deleted_from_there(self):
        self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("DELETE"), enter())
        self.assertIn(
            "is in Orbit's trash", self.act(history.recover_commits, char("1"), enter(), char("2"), enter(), *BACK)
        )


class RenameTests(GitTestCase):
    def test_rename_last_commit(self):
        self.act(
            rename.rename_commit, char("1"), enter(), char("1"), enter(), *text("FIRST"), enter(), char("y"), *BACK
        )
        self.assertEqual(self.log(), ["FIRST"])

    def test_rename_old_commit_moves_tags_and_can_be_undone(self):
        first = self.repo.git("rev-parse", "HEAD")
        self.repo.git("tag", "v0.1.0")
        self.repo.commit("a.txt", "two\n", "second")
        said = self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("one new"),
            enter(),
            *text("RENAME"),
            enter(),
            *BACK,
        )
        self.assertEqual(self.log(), ["second", "one new"])
        self.assertIn("Tags and branches moved: v0.1.0", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "v0.1.0"), "one new")
        self.act(rename.rename_commit, char("2"), enter(), char("1"), enter(), *text("UNDO"), enter(), *BACK)
        self.assertEqual(self.log(), ["second", "first"])
        self.assertEqual(self.repo.git("rev-parse", "v0.1.0"), first)

    def test_a_message_that_starts_with_a_hash(self):
        """Old: Git took it for a comment, the message ended up empty and nothing was renamed."""
        self.repo.commit("a.txt", "two\n", "second")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("#12 repair"),
            enter(),
            *text("RENAME"),
            enter(),
            *BACK,
        )
        self.assertEqual(self.log(), ["second", "#12 repair"])

    def test_the_users_git_settings_do_not_change_what_renaming_does(self):
        """Old: with rebase.autosquash the «fixup!» commits were joined, and with abbreviateCommands it said that it
        was renamed without doing it."""
        self.repo.commit("a.txt", "two\n", "second")
        self.repo.commit("a.txt", "three\n", "fixup! second")
        for setting in ("rebase.autosquash", "rebase.abbreviateCommands", "rebase.updateRefs"):
            self.repo.git("config", setting, "true")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("SECOND"),
            enter(),
            *text("RENAME"),
            enter(),
            *BACK,
        )
        self.assertEqual(self.log(), ["fixup! second", "SECOND", "first"])

    def test_renaming_keeps_the_rest_of_the_message(self):
        """Old: renaming a commit dropped every line of its message after the first."""
        self.repo.write("a.txt", "two\n")
        self.repo.git("commit", "-q", "-am", "second\n\nWhy: the teacher asked for it.")
        self.repo.commit("a.txt", "three\n", "third")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("SECOND"),
            enter(),
            assert_on_screen("The rest of the message"),
            *text("RENAME"),
            enter(),
            *BACK,
        )
        self.assertEqual(
            self.repo.git("log", "-1", "--format=%B", "HEAD~1"), "SECOND\n\nWhy: the teacher asked for it."
        )

    def test_renaming_a_commit_already_on_github_warns(self):
        self.repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("1"),
            enter(),
            *text("new"),
            enter(),
            assert_on_screen("already on GitHub (origin/main)"),
            esc(),
            *BACK,
        )


if __name__ == "__main__":
    unittest.main()
