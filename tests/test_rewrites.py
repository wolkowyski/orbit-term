"""What changes the history: going back, deleting commits, recovering them and renaming them."""

import unittest

from support import GitTestCase, assert_on_screen, char, enter, esc, on_text, text

from orbit.core import project as P
from orbit.git import history, rename, sync


class HistoryTests(GitTestCase):
    def setUp(self):
        super().setUp()
        self.second = self.repo.commit("a.txt", "dos\n", "segundo")

    def test_history_view(self):
        self.act(history.show_history, assert_on_screen("segundo"), assert_on_screen("primero"), esc())

    def test_commits_are_found_by_message_code_and_author(self):
        found = [
            assert_on_screen("segundo"),
            assert_on_screen("1 commit"),
            enter(),
            assert_on_screen("-uno"),
            esc(),
            esc(),
        ]
        self.act(history.search_commits, *text("SEGU"), enter(), *found)
        self.act(history.search_commits, *text("dos"), on_text("En el código"), *found)
        self.act(history.search_commits, *text("orbit"), on_text("Por persona"), assert_on_screen("2 commits"), esc())
        self.assertIn("No encontré «nada»", self.act(history.search_commits, *text("nada"), enter()))

    def test_if_the_commit_of_the_way_back_fails_nothing_changes(self):
        """Old: it said «Listo» without having saved anything."""
        hook = self.repo.path / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        said = self.act(history.revert_to_commit, char("2"), enter(), esc(), char("s"))
        self.assertIn("todo quedó como estaba", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "dos\n")
        self.assertEqual(self.repo.git("status", "--porcelain"), "")

    def test_a_folder_left_out_keeps_its_unsaved_work_when_going_back(self):
        """Old: only files were kept, not the ones of a folder: their changes were lost."""
        self.repo.commit("docs/n.md", "v1\n", "docs")
        self.repo.commit("docs/n.md", "v2\n", "más docs")
        P.current.set("excluded", ["docs"])
        for action in (
            lambda: self.act(history.revert_to_commit, char("2"), enter(), esc(), char("s")),
            lambda: self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("BORRAR"), enter()),
        ):
            self.repo.write("docs/n.md", "sin guardar\n")
            action()
            self.assertEqual((self.repo.path / "docs" / "n.md").read_text(), "sin guardar\n")

    def test_without_a_branch_nothing_is_deleted_nor_uploaded(self):
        self.repo.git("checkout", "-q", "--detach", "HEAD~1")
        for action in (history.delete_last_commits, sync.upload, rename.rename_one):
            self.assertIn("sin estar en ninguna rama", self.act(action))

    def test_revert_to_commit_keeps_history(self):
        said = self.act(history.revert_to_commit, char("2"), enter(), esc(), char("s"))
        self.assertEqual((self.repo.path / "a.txt").read_text(), "uno\n")
        self.assertEqual(len(self.log()), 3)
        self.assertIn("Volver al estado de", self.log()[0])
        self.assertIn("Listo. Para regresar", said)

    def test_delete_last_commits_and_recover_them(self):
        self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("BORRAR"), enter())
        self.assertEqual(self.log(), ["primero"])
        said = self.act(
            history.recover_commits,
            assert_on_screen("segundo"),
            char("1"),
            enter(),
            char("1"),
            enter(),
            *text("rescate"),
            enter(),
        )
        self.assertIn("Se creó la rama 'rescate'", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "rescate"), "segundo")

    def test_a_commit_in_the_trash_is_deleted_from_there(self):
        self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("BORRAR"), enter())
        self.assertIn("está en la papelera", self.act(history.recover_commits, char("1"), enter(), char("2"), enter()))


class RenameTests(GitTestCase):
    def test_rename_last_commit(self):
        self.act(rename.rename_commit, char("1"), enter(), char("1"), enter(), *text("PRIMERO"), enter(), char("s"))
        self.assertEqual(self.log(), ["PRIMERO"])

    def test_rename_old_commit_moves_tags_and_can_be_undone(self):
        first = self.repo.git("rev-parse", "HEAD")
        self.repo.git("tag", "v0.1.0")
        self.repo.commit("a.txt", "dos\n", "segundo")
        said = self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("uno nuevo"),
            enter(),
            *text("RENOMBRAR"),
            enter(),
        )
        self.assertEqual(self.log(), ["segundo", "uno nuevo"])
        self.assertIn("Etiquetas y ramas movidas: v0.1.0", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "v0.1.0"), "uno nuevo")
        self.act(rename.rename_commit, char("2"), enter(), char("1"), enter(), *text("DESHACER"), enter())
        self.assertEqual(self.log(), ["segundo", "primero"])
        self.assertEqual(self.repo.git("rev-parse", "v0.1.0"), first)

    def test_a_message_that_starts_with_a_hash(self):
        """Old: Git took it for a comment, the message ended up empty and nothing was renamed."""
        self.repo.commit("a.txt", "dos\n", "segundo")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("#12 arreglo"),
            enter(),
            *text("RENOMBRAR"),
            enter(),
        )
        self.assertEqual(self.log(), ["segundo", "#12 arreglo"])

    def test_the_users_git_settings_do_not_change_what_renaming_does(self):
        """Old: with rebase.autosquash the «fixup!» commits were joined, and with abbreviateCommands it said that it
        was renamed without doing it."""
        self.repo.commit("a.txt", "dos\n", "segundo")
        self.repo.commit("a.txt", "tres\n", "fixup! segundo")
        for setting in ("rebase.autosquash", "rebase.abbreviateCommands", "rebase.updateRefs"):
            self.repo.git("config", setting, "true")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("SEGUNDO"),
            enter(),
            *text("RENOMBRAR"),
            enter(),
        )
        self.assertEqual(self.log(), ["fixup! segundo", "SEGUNDO", "primero"])

    def test_renaming_keeps_the_rest_of_the_message(self):
        """Old: renaming a commit dropped every line of its message after the first."""
        self.repo.write("a.txt", "dos\n")
        self.repo.git("commit", "-q", "-am", "segundo\n\nPor qué: lo pidió el profe.")
        self.repo.commit("a.txt", "tres\n", "tercero")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("2"),
            enter(),
            *text("SEGUNDO"),
            enter(),
            assert_on_screen("El resto del mensaje"),
            *text("RENOMBRAR"),
            enter(),
        )
        self.assertEqual(self.repo.git("log", "-1", "--format=%B", "HEAD~1"), "SEGUNDO\n\nPor qué: lo pidió el profe.")

    def test_renaming_a_commit_already_on_github_warns(self):
        self.repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.act(
            rename.rename_commit,
            char("1"),
            enter(),
            char("1"),
            enter(),
            *text("nuevo"),
            enter(),
            assert_on_screen("ya está subido a GitHub (origin/main)"),
            esc(),
        )


if __name__ == "__main__":
    unittest.main()
