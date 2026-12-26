"""Unsaved changes, commits, versions, zips and new repositories, on temporary repositories."""

import os
import unittest
import zipfile

from support import GitTestCase, TempRepo, assert_on_screen, char, ctrl, enter, esc, key, on_text, text

from orbit.core import files, trash
from orbit.core import project as P
from orbit.git import changes, changes_screen, repo, stash, versions
from orbit.project import status


class CommitAndVersionTests(GitTestCase):
    def test_commit_with_message(self):
        self.repo.write("a.txt", "two\n")
        said = self.act(versions.make_commit, assert_on_screen("a.txt"), *text("second"), enter())
        self.assertEqual(self.log()[0], "second")
        self.assertIn("1 file changed", said)

    def test_commit_without_changes(self):
        self.assertIn("There are no changes to save.", self.act(versions.make_commit))

    def test_commit_cancelled(self):
        self.repo.write("a.txt", "two\n")
        self.assertIn("Cancelled.", self.act(versions.make_commit, esc()))
        self.assertEqual(self.log(), ["first"])

    def test_add_to_the_last_commit_only_while_nobody_else_has_it(self):
        self.repo.write("forgotten.txt", "x")
        self.act(versions.make_commit, on_text("Add to the last commit"))
        self.assertEqual(self.log(), ["first"])
        self.assertIn("forgotten.txt", self.repo.git("show", "--stat", "--format="))
        self.repo.git("update-ref", "refs/remotes/origin/main", "HEAD")  # as if it were uploaded
        self.repo.write("other.txt", "x")
        seen = []
        self.act(versions.make_commit, lambda t: (seen.append(t.screen.text()), [esc()])[1])
        self.assertNotIn("Add to the last commit", seen[0])

    def test_a_half_done_merge_is_not_saved_with_the_marks_of_the_conflict(self):
        self.repo.half_merge()
        said = self.act(versions.make_commit)
        self.assertIn("conflict marks", said)
        self.assertEqual(self.log()[0], "main changes a")
        self.repo.write("a.txt", "both things\n")  # fixed by hand in the editor
        self.act(versions.make_commit, *text("joined"), enter())
        self.assertEqual(self.log()[0], "joined")
        self.assertEqual(len(self.repo.git("log", "-1", "--format=%P").split()), 2)

    def test_tag_version_and_duplicate(self):
        self.act(versions.tag_version, *text("1.0.0"), enter())
        self.assertEqual(self.repo.git("tag"), "1.0.0")
        said = self.act(
            versions.tag_version, *text("1.0.0"), enter(), assert_on_screen("There's already a tag"), enter()
        )
        self.assertNotIn("tagged", said)

    def test_zip_contains_only_the_last_commit_and_leaves_out_excluded(self):
        releases = TempRepo(init=False)
        self.addCleanup(releases.cleanup)
        P.current.set("releases", str(releases.path))
        P.current.set("excluded", ["secret.txt"])
        self.repo.commit("secret.txt", "x", "with a secret")
        self.repo.write("unsaved.txt", "y")
        said = self.act(versions.create_zip, char("y"), *text("0.2.1-dev"), enter(), on_text("Exit"))
        archive = releases.path / "Trial 0.2.1-dev.zip"
        self.assertTrue(archive.exists(), said)
        names = zipfile.ZipFile(archive).namelist()
        self.assertIn("Trial/a.txt", names)
        self.assertNotIn("Trial/secret.txt", names)
        self.assertNotIn("Trial/unsaved.txt", names)

    def test_zip_asks_for_the_releases_folder_and_can_keep_it(self):
        releases = TempRepo(init=False)
        self.addCleanup(releases.cleanup)
        self.act(
            versions.create_zip,
            ctrl("a"),
            *text(str(releases.path)),
            on_text("Set it as the releases"),
            *text("1.0.0"),
            enter(),
            on_text("Exit"),
        )
        self.assertEqual(P.current.releases, str(releases.path))
        self.assertTrue((releases.path / "Trial 1.0.0.zip").exists())

    def test_the_old_zip_stays_if_the_new_one_cannot_be_made(self):
        """Old: the zip was deleted before making the new one."""
        empty = TempRepo()
        self.addCleanup(empty.cleanup)
        empty.git("commit", "-q", "--allow-empty", "-m", "empty")
        P.current.data.update(folder=str(empty.path), releases=str(self.repo.path))
        old = self.repo.path / "Trial 1.0.0.zip"
        old.write_bytes(b"the one before")
        self.act(versions.create_zip, *text("1.0.0"), enter(), on_text("Overwrite"))
        self.assertEqual(old.read_bytes(), b"the one before")
        self.assertEqual([p.name for p in self.repo.path.glob("*.tmp")], [])

    def test_initialize_creates_repository_and_first_commit(self):
        fresh = TempRepo(init=False)
        self.addCleanup(fresh.cleanup)
        fresh.write("main.py", "print('hello')\n")
        P.current.data["folder"] = str(fresh.path)
        said = self.act(versions.initialize, char("y"), enter())
        self.assertIn("First commit created: First version", said)
        self.assertEqual(fresh.git("log", "--format=%s"), "First version")
        self.assertEqual(fresh.git("branch", "--show-current"), "main")

    def test_initialize_no_does_nothing(self):
        fresh = TempRepo(init=False)
        self.addCleanup(fresh.cleanup)
        P.current.data["folder"] = str(fresh.path)
        self.assertIsNone(self.install(char("n")) and versions.initialize())
        self.assertFalse((fresh.path / ".git").exists())


class ChangesTests(GitTestCase):
    columns, rows = 120, 30

    def test_the_screen_shows_each_file_with_what_changed(self):
        self.repo.write("a.txt", "change\n")
        self.repo.write("new.txt", "just made\n")
        self.repo.commit("b.txt", "b", "with b")
        (self.repo.path / "b.txt").unlink()
        self.assertEqual(changes.read(), [("a.txt", "changed"), ("b.txt", "deleted"), ("new.txt", "new")])
        self.act(
            changes_screen.show,
            assert_on_screen("■ ~ a.txt"),
            assert_on_screen("+change"),
            assert_on_screen("-one"),
            key("down"),
            key("down"),
            assert_on_screen("+just made"),
            esc(),
        )

    def test_only_the_marked_files_go_into_the_commit(self):
        self.repo.write("a.txt", "change\n")
        self.repo.write("new.txt", "n")
        self.act(
            changes_screen.show,
            char(" "),
            assert_on_screen("□ ~ a.txt"),
            assert_on_screen("Commit (1)"),
            char("c"),
            assert_on_screen("1 file"),
            *text("only the new one"),
            enter(),
            enter(),
            assert_on_screen("a.txt"),
            esc(),
        )
        self.assertEqual(
            self.repo.git("show", "--name-only", "--format=%s", "HEAD").split("\n\n"), ["only the new one", "new.txt"]
        )
        self.assertEqual(self.repo.git("status", "--porcelain"), "M a.txt")

    def test_nothing_marked_does_nothing(self):
        self.repo.write("a.txt", "change\n")
        self.act(changes_screen.show, char("a"), char("c"), assert_on_screen("Nothing is marked"), esc())
        self.act(
            changes_screen.show, on_text("Unmark all"), on_text("Mark all"), assert_on_screen("(1)"), on_text("Back")
        )
        self.assertEqual(self.log(), ["first"])

    def test_undo_only_the_marked_files(self):
        self.repo.write("a.txt", "change\n")
        self.repo.write("folder/new.txt", "n")
        self.act(
            changes_screen.show,
            char(" "),
            char("d"),
            assert_on_screen("folder/new.txt"),
            *text("YES"),
            enter(),
            enter(),
            esc(),
        )
        self.assertFalse((self.repo.path / "folder").exists())  # nor its folder, that ended up empty
        self.assertEqual((self.repo.path / "a.txt").read_text(), "change\n")

    def test_discard_restores_changed_and_deletes_new(self):
        self.repo.write("a.txt", "change\n")
        self.repo.write("new.txt", "n")
        said = self.act(changes.discard_changes, *text("YES"), enter(), *text("YES"), enter())
        self.assertEqual((self.repo.path / "a.txt").read_text(), "one\n")
        self.assertFalse((self.repo.path / "new.txt").exists())
        self.assertIn("Changes undone.", said)

    def test_discard_can_be_refused(self):
        self.repo.write("a.txt", "change\n")
        said = self.act(changes.discard_changes, esc())
        self.assertIn("No change was undone.", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "change\n")

    def test_more_files_than_fit_in_a_command(self):
        """Old: on Windows, undoing some 700 changed files failed because the command was too long."""
        names = [f"a folder with a rather long name/another/file_{n:04}.txt" for n in range(700)]
        for name in names:
            self.repo.write(name, "1\n")
        self.repo.git("add", "-A")
        self.repo.git("commit", "-qm", "many")
        for name in names:
            self.repo.write(name, "2\n")
        self.act(changes.discard_changes, *text("YES"), enter())
        self.assertEqual(self.repo.git("status", "--porcelain"), "")

    @unittest.skipIf(os.name == "nt", "Windows has no such names")
    def test_a_name_with_quotes_is_kept_in_the_trash_before_deleting_it(self):
        """Old: Git gave the name in disguise, the copy was not made and the file was deleted all the same."""
        name = 'sa"ys \\ so.txt'
        (self.repo.path / name).write_text("valuable")
        self.act(changes.discard_changes, *text("YES"), enter())
        [entry] = trash.entries(P.current.folder_text)
        self.assertEqual(entry.files, [name])
        self.assertEqual(trash.stored_path(entry, name).read_text(), "valuable")

    def test_undoing_a_half_done_merge_forgets_the_merge(self):
        """Old: the next commit said that it merged what had just been undone."""
        self.repo.half_merge()
        self.act(changes.discard_changes, *text("YES"), enter(), *text("YES"), enter())
        self.repo.commit("z.txt", "z", "another thing")
        self.assertEqual(len(self.repo.git("log", "-1", "--format=%P").split()), 1)

    def test_what_is_left_out_of_the_project_does_not_count(self):
        P.current.set("excluded", ["a.txt"])
        self.repo.write("a.txt", "mine")
        self.assertEqual(changes.read(), [])
        self.assertEqual(status.read(P.current.data).changes, 0)


class StashTests(GitTestCase):
    def test_changes_are_put_aside_and_come_back(self):
        self.repo.write("a.txt", "half done\n")
        self.repo.write("new.txt", "n")
        self.act(
            stash.stash_menu,
            on_text("Put the current", "move"),
            assert_on_screen("2 files"),
            enter(),
            ctrl("a"),
            *text("the idea"),
            enter(),
            enter(),
            assert_on_screen("the idea"),
            char("1"),
            enter(),
            on_text("See the changes"),
            assert_on_screen("half done"),
            esc(),
            esc(),
        )
        self.assertEqual(self.repo.git("status", "--porcelain"), "")
        self.act(stash.stash_menu, char("1"), enter(), on_text("Bring them back"), enter(), esc())
        self.assertEqual((self.repo.path / "a.txt").read_text(), "half done\n")
        self.assertTrue((self.repo.path / "new.txt").exists())
        self.assertEqual(stash.kept(), [])

    def test_changes_that_do_not_fit_anymore_stay_aside(self):
        self.repo.write("a.txt", "half done\n")
        self.repo.git("stash", "-q")
        self.repo.commit("a.txt", "another thing\n", "second")
        self.act(
            stash.stash_menu,
            char("1"),
            enter(),
            on_text("Bring them back"),
            assert_on_screen("They do not fit"),
            enter(),
            esc(),
        )
        self.assertEqual((self.repo.path / "a.txt").read_text(), "another thing\n")
        self.assertEqual(len(stash.kept()), 1)


class NewRepositoryTests(GitTestCase):
    def test_a_new_repository_leaves_out_what_python_writes(self):
        fresh = TempRepo(init=False)
        self.addCleanup(fresh.cleanup)
        fresh.write("main.py", "print('hello')\n")
        fresh.write("__pycache__/main.cpython-313.pyc", "x")
        P.current.data["folder"] = str(fresh.path)
        self.act(versions.initialize, char("y"), enter())
        self.assertEqual(fresh.git("ls-files").splitlines(), [".gitignore", "main.py"])

    def test_the_gitignore_is_not_filled_twice(self):
        folder = TempRepo(init=False)
        self.addCleanup(folder.cleanup)
        folder.write("main.py", "")
        self.assertEqual(repo.ensure_gitignore(folder.path)[0], ["__pycache__/", "*.py[cod]"])
        self.assertEqual(repo.ensure_gitignore(folder.path)[0], [])

    def test_read_only_files_are_deleted_too(self):
        objects = self.repo.path / ".git" / "objects"
        self.assertTrue(any(objects.rglob("*")))  # Git writes them read-only
        files.remove_tree(self.repo.path / ".git")
        self.assertFalse((self.repo.path / ".git").exists())


if __name__ == "__main__":
    unittest.main()
