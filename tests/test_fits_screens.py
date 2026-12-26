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
        script = [enter(), *text("4"), enter()]
        for number in ("2", "3", "6", "7", "16"):
            script += [*text(number), enter(), key("down"), esc()]
        script += [*text("1"), enter(), esc(), esc(), esc(), *text("5"), enter()]  # the second one closes «Cancelled»
        script += [*text("1"), enter(), key("down"), esc(), *text("4"), enter(), esc(), esc()]
        script += [*text("2"), enter(), wait_for("Run all again"), esc(), esc()]
        script += [*text("6"), enter(), key("left"), esc(), *text("10"), enter()]
        for columns in (60, 80, 100, 120, 200):
            for rows in (20, 30):
                with Inspector() as inspector:
                    terminal = FakeTerminal(list(script), columns, rows)
                    app.main(terminal_factory=lambda t=terminal: t)
                self.assertEqual(inspector.too_wide()[:1], [], (columns, rows))
                keys = [frame for _, frame in inspector.frames if "Esc" in strip_ansi("".join(frame[-3:]))]
                self.assertGreater(len(keys), 15, (columns, rows))  # what goes out of each screen is always said


if __name__ == "__main__":
    unittest.main()
