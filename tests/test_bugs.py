"""One test for each bug of the old menu, so it cannot come back. Each docstring says what used to happen."""

import time
import unittest

from support import (
    GIT,
    WAIT,
    Mouse,
    TempRepo,
    UITestCase,
    assert_on_screen,
    char,
    ctrl,
    enter,
    on_text,
    press,
    release,
    resize,
    text,
    wheel,
)

from orbit.core import project as P
from orbit.core import store
from orbit.git import branches, changes, pickers, repo, versions
from orbit.ui.text import strip_ansi, width
from orbit.ui.textfield import TextField
from orbit.ui.viewport import Viewport


def wait(seconds):
    """A step that lets the screen run for a while (the sliding of long lines needs time)."""
    end = []

    def step(terminal):
        end.append(end[0] if end else time.monotonic() + seconds)
        if time.monotonic() < end[0]:
            terminal.script.insert(0, step)
            return WAIT
        return []

    return step


def drag(needle, columns):
    """Press on `needle`, drag `columns` to the right and release (the column of the release is not included)."""

    def step(terminal):
        place = terminal.screen.find(needle)
        if place is None:
            raise AssertionError(f"«{needle}» is not on screen:\n{terminal.screen.text()}")
        x, y = place
        return [press(x, y), *[Mouse(x + i, y, "drag") for i in range(1, columns + 1)], release(x + columns, y)]

    return step


class PromptAfterRedrawTests(UITestCase):
    def test_pause_is_still_clickable_after_a_lot_of_text(self):
        """Old: after enough lines the screen scrolled, the menu kept the old row of «Presiona Enter para
        continuar...» and a click on it did nothing."""
        ui = self.session(on_text("Press Enter"))
        for i in range(200):
            ui.say(f"line {i}")
        ui.pause()
        self.assertEqual(self.terminal.screen.scrolled, 0)
        self.assertFalse(ui.transcript.unseen())

    def test_pause_is_still_clickable_after_resizing_the_window(self):
        """Old: making the window smaller wrapped the lines and the click landed on the wrong row."""

        def smaller(terminal):
            terminal.resize(50, 12)
            return [resize()]

        ui = self.session(assert_on_screen("Press Enter"), smaller, on_text("Press Enter"))
        for i in range(40):
            ui.say(f"a rather long line, number {i}, that takes more than one row when the window gets smaller")
        ui.pause()
        self.assertEqual(self.terminal.screen.scrolled, 0)

    def test_the_text_above_a_question_is_not_erased(self):
        """Old: redrawing the question after a wrong key erased lines written before it."""
        ui = self.session(
            assert_on_screen("Current branch: main"),
            char("x"),
            char("z"),
            assert_on_screen("Current branch: main"),
            assert_on_screen("Changed file: a.txt"),
            char("y"),
        )
        ui.say("Current branch: main")
        ui.say("Changed file: a.txt")
        self.assertTrue(ui.confirm("Make a commit?"))
        said = [strip_ansi(line.text) for line in ui.transcript.lines]
        self.assertIn("Current branch: main", said)

    def test_questions_with_colors_and_line_breaks_are_measured_right(self):
        """Old: the length of the question counted color codes and line breaks, so the redraw went up the wrong
        number of rows and ate the line above."""
        ui = self.session(char("x"), assert_on_screen("Line above"), char("n"))
        ui.say("Line above")
        self.assertFalse(ui.confirm("\x1b[33mDelete it?\x1b[0m\nIt cannot be undone."))
        self.assertEqual(self.terminal.screen.scrolled, 0)


class ScrollAndSelectionTests(UITestCase):
    def test_wheel_scrolls_while_a_question_waits(self):
        """Old: each question switched the mouse mode on and off, and in Windows Terminal the wheel did nothing."""
        ui = self.session(
            assert_on_screen("line 199"), *[wheel(1) for _ in range(40)], assert_on_screen("line 150"), enter()
        )
        for i in range(200):
            ui.say(f"line {i}")
        ui.pause()

    def test_the_terminal_is_not_restarted_between_questions(self):
        """Old: the mouse mode was turned on and off for every prompt (losing the native selection and wheel)."""
        ui = self.session(char("y"), enter(), char("n"))
        ui.confirm("One?")
        ui.say("something")
        ui.pause()
        ui.confirm("Two?")
        self.assertEqual(self.terminal.log, [])

    def test_drag_selection_works_on_a_question_screen(self):
        """Old: after a redraw the drag selection stopped working."""
        ui = self.session(char("x"), drag("feature-login", 13), ctrl("c"), assert_on_screen("Copied"), char("y"))
        ui.say("New branch: feature-login")
        self.assertTrue(ui.confirm("Switch to that branch?"))
        self.assertEqual(self.clipboard.content, "feature-login")

    def test_selecting_a_long_line_that_was_sliding_copies_the_right_text(self):
        """Old: in the viewer, a long line kept sliding while the mouse selected it, so the copied text was not
        the one under the mouse."""
        line = "START " + "long text " * 12 + "FINAL"

        def select_start(terminal):
            _, row = terminal.screen.find("long text")
            x = terminal.screen.find("History")[0]  # where the text starts, whatever is on screen of the line
            return [press(x, row), *[Mouse(x + i, row, "drag") for i in range(1, 7)], release(x + 6, row)]

        ui = self.session(
            on_text("START", "move"), wait(1.6), select_start, ctrl("c"), on_text("Back to the menu"), columns=60
        )
        ui.view([line], header=["History", ""])
        self.assertEqual(self.clipboard.content, "START")


class WidthTests(UITestCase):
    def test_emoji_tabs_and_carriage_returns_never_overflow(self):
        """Old: lines were measured by number of characters, so emoji, tabs and «\\r» made rows wrap, the
        screen scroll and the top lines disappear."""
        ui = self.session(assert_on_screen("ABOVE"), assert_on_screen("progress 100%"), enter())
        ui.say("ABOVE")
        ui.say("🙂" * 70)
        ui.say("\twith\ttabs\t" * 6)
        ui.say("progress 10%\rprogress 100%")
        ui.say("\x1b]0;title\x07text with an odd code")
        ui.pause()
        screen = self.terminal.screen
        self.assertEqual(screen.scrolled, 0)
        self.assertIsNone(screen.find("progress 10%"))
        self.assertTrue(all(width(row) <= 80 for row in screen.lines()))

    def test_long_values_in_settings_show_their_end_and_the_cursor(self):
        """Old: the settings field cut long paths with «...» and the cursor was not visible."""
        box = TextField("D:/Projects of my brother/Orbit/releases/final versions/2026")
        drawn, cursor = box.render(40, boxed=True)
        self.assertIn("2026", strip_ansi(drawn))
        self.assertNotIn("...", strip_ansi(drawn))
        self.assertLess(cursor, 40)

    def test_the_wheel_does_not_go_past_the_end(self):
        """Old: the wheel kept counting past the last line, so the next turn up did nothing and the mouse
        pointed at the wrong row."""
        view = Viewport()
        lines = [str(i) for i in range(30)]
        view.visible(lines, 10)
        for _ in range(50):
            view.wheel(-1)
        bottom = view.offset
        self.assertEqual(bottom, 20)
        view.wheel(1)
        self.assertLess(view.offset, bottom)
        self.assertEqual(view.line_at(0), view.offset)


@unittest.skipIf(GIT is None, "Git is not installed")
class GitErrorsTests(UITestCase):
    def setUp(self):
        super().setUp()
        self.repo = TempRepo()
        self.addCleanup(self.repo.cleanup)
        data = store.new_project("Trial", self.repo.path)
        P.projects = [data]
        P.activate(data)
        self.addCleanup(P.deactivate)

    def said(self, session):
        return "\n".join(strip_ansi(line.text) for line in session.transcript.lines)

    def test_discard_in_a_repository_without_commits(self):
        """Old: Git's error «I can't find that commit.» was shown as if it were a file to discard."""
        self.repo.write("new.txt", "n")
        session = self.install(assert_on_screen("new.txt"), *text("YES"), enter())
        changes.discard_changes()
        said = self.said(session)
        self.assertNotIn("I can't find that commit", said)
        self.assertFalse((self.repo.path / "new.txt").exists())

    def test_choose_commit_without_commits_offers_no_list(self):
        """Old: the same error appeared as a commit to choose."""
        session = self.install()
        self.assertIsNone(pickers.choose_commit("Choose a commit", branch_only=True))
        self.assertIn("no commits yet", self.said(session).lower())

    def test_tag_and_zip_without_commits_say_why(self):
        session = self.install()
        versions.tag_version()
        versions.create_zip()
        said = self.said(session).lower()
        self.assertEqual(said.count("no commits on this branch yet"), 2, said)

    def test_delete_branch_whose_commits_are_in_another_branch(self):
        """Old: «(they couldn't be listed)» and a demand to type DELETE, warning about losing commits that were safe
        in another branch."""
        self.repo.commit("a.txt", "one\n", "first")
        self.repo.git("switch", "-q", "-c", "other")
        self.repo.commit("b.txt", "b", "on another")
        self.repo.git("branch", "copy")
        self.repo.git("switch", "-q", "main")
        session = self.install(on_text("other"))
        branches.delete_branch()
        self.assertNotIn("other", repo.list_branches())
        said = self.said(session)
        self.assertNotIn("DELETE", said)
        self.assertNotIn("couldn't be listed", said)


if __name__ == "__main__":
    unittest.main()
