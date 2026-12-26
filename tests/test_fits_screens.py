"""The screens of a project fit in every usual window too: the changes, the history, the files, the tests..."""

import unittest

from support import FakeTerminal, Inspector, ProgramTestCase, TempRepo, enter, esc, key, text, wait_for

from orbit import app
from orbit.ui.text import strip_ansi


class ProjectScreensTests(ProgramTestCase):
    def test_the_screens_of_a_project_in_every_size(self):
        """The changes, the history, the files, the statistics, the tests, a commit, the year and a page of text."""
        repo = TempRepo(
            commits=[("main.py", "print(1)\n", "a commit message that is long enough so that it does not fit")]
        )
        self.addCleanup(repo.cleanup)
        repo.git("tag", "v1.0.0")
        repo.git("branch", "a-branch-with-a-name-that-does-not-fit-either-in-a-small-window")
        repo.write("a/folder/inside/of/another/with_a_file_of_a_long_name.txt", "x" * 300)
        repo.write(
            "test_one.py", "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): self.fail('x' * 200)\n"
        )
        self.add_project("With Git", repo.path)
        choose = lambda name: [*text(name), enter()]  # noqa: E731
        script = [enter(), *choose("git menu")]
        for name in ("pick the changes", "changes aside", "see the history", "earlier commit", "switch branch"):
            script += [*choose(name), key("down"), esc()]
        script += [*choose("everything"), esc(), esc(), esc(), *choose("code")]  # the second one closes «Cancelled»
        script += [*choose("browse"), key("down"), esc(), *choose("statistics"), esc(), esc()]
        script += [*choose("tests"), wait_for("Run all again"), esc(), esc()]
        script += [*choose("your activity"), key("left"), esc(), *choose("exit")]
        for columns in (60, 80, 100, 120, 200):
            for rows in (20, 30):
                with Inspector() as inspector:
                    terminal = FakeTerminal(list(script), columns, rows)
                    app.main(terminal_factory=lambda t=terminal: t)
                self.assertEqual(inspector.too_wide()[:1], [], (columns, rows))
                helps = [frame for _, frame in inspector.frames if "F1 help" in strip_ansi("".join(frame[-3:]))]
                self.assertGreater(len(helps), 15, (columns, rows))  # where the keys of each screen are is always said


if __name__ == "__main__":
    unittest.main()
