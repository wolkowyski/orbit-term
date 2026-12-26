"""Orbit's trash: what «Undo unsaved changes» and «Delete the last commits» remove can come back."""

import time
import unittest
from unittest import mock

from support import GIT, GitTestCase, TempRepo, assert_on_screen, char, ctrl, enter, esc, text

from orbit.core import project as P
from orbit.core import trash
from orbit.git import changes, history, trash_menu


@unittest.skipIf(GIT is None, "Git is not installed")
class DiscardTests(GitTestCase):
    def test_a_new_file_already_added_is_asked_about_with_the_new_files(self):
        """Old: a new file after «git add» was listed with the changed ones and deleted without its question."""
        self.repo.write("new.txt", "n")
        self.repo.git("add", "new.txt")
        said = self.act(changes.discard_changes, assert_on_screen("Delete new files"), esc())
        self.assertTrue((self.repo.path / "new.txt").exists())
        self.assertIn("The new files weren't deleted.", said)
        self.assertNotIn("Changes undone.", said)

    def test_discarded_files_go_to_the_trash_and_come_back(self):
        self.repo.write("a.txt", "change\n")
        self.repo.write("new folder/new.txt", "n")
        self.repo.git("add", "--", "new folder/new.txt")
        said = self.act(changes.discard_changes, *text("YES"), enter(), *text("YES"), enter())
        self.assertIn("Orbit's trash", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "one\n")
        self.assertFalse((self.repo.path / "new folder" / "new.txt").exists())
        self.assertEqual(self.repo.git("status", "--porcelain"), "")
        kept = trash.entries(P.current.folder_text)
        self.assertEqual(sorted(n for e in kept for n in e.files), ["a.txt", "new folder/new.txt"])

        said = self.act(
            trash_menu.trash_menu,
            assert_on_screen("14 days left"),
            char("1"),
            enter(),
            char("1"),
            enter(),
            assert_on_screen("back in its place"),
            enter(),
            char("1"),
            enter(),
            char("1"),
            enter(),
            char("y"),
            enter(),
        )
        self.assertIn("is empty", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "change\n")
        self.assertEqual((self.repo.path / "new folder" / "new.txt").read_text(), "n")
        self.assertEqual(trash.entries(P.current.folder_text), [])

    def test_restoring_does_not_replace_files_unless_asked(self):
        self.repo.write("new.txt", "old")
        self.act(changes.discard_changes, *text("YES"), enter())
        self.repo.write("new.txt", "other")
        self.act(
            trash_menu.trash_menu,
            char("1"),
            enter(),
            char("1"),
            enter(),
            char("n"),
            assert_on_screen("new.txt"),
            enter(),
            esc(),
        )
        self.assertEqual((self.repo.path / "new.txt").read_text(), "other")
        self.assertEqual(len(trash.entries(P.current.folder_text)), 1)

    def test_nothing_is_removed_if_the_trash_cannot_keep_a_copy(self):
        self.repo.write("a.txt", "change\n")
        original = trash.save_files

        def broken(*args, **kwargs):
            raise OSError("disk full")

        trash.save_files = broken
        self.addCleanup(setattr, trash, "save_files", original)
        said = self.act(changes.discard_changes, *text("YES"), enter())
        self.assertIn("disk full", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "change\n")


@unittest.skipIf(GIT is None, "Git is not installed")
class DeletedCommitsTests(GitTestCase):
    def setUp(self):
        super().setUp()
        self.repo.commit("a.txt", "two\n", "second")
        self.repo.commit("a.txt", "three\n", "third")

    def delete_two(self):
        self.act(history.delete_last_commits, char("3"), enter(), esc(), *text("DELETE"), enter())
        self.assertEqual(self.log(), ["first"])

    def test_deleted_commits_are_kept_by_a_reference_and_come_back_on_a_branch(self):
        self.delete_two()
        [entry] = trash.entries(P.current.folder_text)
        self.assertEqual(entry.branch, "main")
        self.assertEqual([c.split("  ", 1)[1] for c in entry.commits], ["third", "second"])
        self.assertTrue(self.repo.git("rev-parse", entry.ref))
        self.repo.git("reflog", "expire", "--expire-unreachable=now", "--all")
        self.repo.git("gc", "--prune=now", "-q")
        said = self.act(
            trash_menu.trash_menu,
            assert_on_screen("2 commits from the branch main"),
            char("1"),
            enter(),
            char("1"),
            enter(),
            ctrl("a"),
            *text("rescue"),
            enter(),
            assert_on_screen("on the branch «rescue»"),
            enter(),
        )
        self.assertIn("is empty", said)
        self.assertEqual(self.repo.git("log", "--format=%s", "rescue").splitlines(), ["third", "second", "first"])
        self.assertEqual(self.repo.git("for-each-ref", "refs/orbit"), "")

    def test_commits_stay_if_the_trash_cannot_keep_them(self):
        with mock.patch.object(trash, "save_commits", side_effect=OSError("disk full")):
            said = self.act(history.delete_last_commits, char("3"), enter(), esc(), *text("DELETE"), enter())
        self.assertIn("nothing was removed", said)
        self.assertEqual(self.log(), ["third", "second", "first"])

    def test_delete_forever_removes_the_reference(self):
        self.delete_two()
        self.act(trash_menu.trash_menu, char("1"), enter(), char("2"), enter(), *text("DELETE"), enter(), esc())
        self.assertEqual(trash.entries(P.current.folder_text), [])
        self.assertEqual(self.repo.git("for-each-ref", "refs/orbit"), "")

    def test_old_entries_are_cleaned_up_when_orbit_opens(self):
        self.delete_two()
        [entry] = trash.entries(P.current.folder_text)
        trash_menu.clean_up(now=time.time() + (trash.KEEP_DAYS + 1) * 86400)
        self.assertFalse(entry.folder.exists())
        self.assertEqual(self.repo.git("for-each-ref", "refs/orbit"), "")

    def test_an_empty_trash_says_so(self):
        self.assertIn("is empty", self.act(trash_menu.trash_menu))


class TrashFolderTests(unittest.TestCase):
    def test_entries_of_other_projects_and_old_ones_are_not_listed(self):
        folder = TempRepo(init=False)
        self.addCleanup(folder.cleanup)
        folder.write("x.txt", "x")
        mine = trash.save_files("/proyectos/mio", "Mine", folder.path, ["x.txt"])
        other = trash.save_files("/projects/other", "Other", folder.path, ["x.txt"])
        old = trash.save_files("/proyectos/mio", "Mine", folder.path, ["x.txt"], now=time.time() - 30 * 86400)
        for entry in (mine, other, old):
            self.addCleanup(trash.remove, entry)
        self.assertEqual([e.id for e in trash.entries("/proyectos/mio")], [mine.id])
        self.assertIn(old.id, [e.id for e in trash.expired()])


if __name__ == "__main__":
    unittest.main()
