"""The programs that go on in their own terminals: the panel at the top of every screen, and what is said of the ones
that fail."""

import unittest
from unittest import mock

from support import (
    Mouse,
    UITestCase,
    assert_on_screen,
    enter,
    esc,
    key,
    on_text,
    wait_for,
)

from orbit.project import running
from orbit.ui.dock import Dock
from orbit.ui.menu_screen import back, item


class RunningTests(UITestCase):
    columns, rows = 90, 30

    def setUp(self):
        super().setUp()
        self.addCleanup(running.forget_everything)
        patch = mock.patch.object(running, "Launched", side_effect=lambda *_: self.launched())
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def launched(state="running", seconds=75.0):
        found = mock.Mock(asked=None)
        found.state.return_value, found.elapsed.return_value = state, seconds
        return found

    def start(self, name="Demo", state="running"):
        program = running.Program(f"/{name}", name, "python main.py", ["x"], ".", {})
        program.launched.state.return_value = state
        return program

    def menu(self, *script):
        ui = self.install(*script)
        ui.painter.dock = Dock(running.Source())
        return ui.menu([*(item(str(n), f"Option {n}") for n in range(8)), back()])

    def test_with_nothing_running_there_is_nothing(self):
        self.menu(lambda t: self.assertNotIn("●", t.screen.text()) or [], esc())

    def test_the_panel_comes_down_with_the_mouse_and_goes_when_it_leaves(self):
        self.start()
        self.start("Shop", "badly")
        self.menu(
            assert_on_screen("● 1 ✘ 1"),
            on_text("● 1", "move"),
            assert_on_screen("Running programs"),
            assert_on_screen("1:15"),
            assert_on_screen("ended with an error"),
            Mouse(3, 28, "move"),
            lambda t: self.assertNotIn("Running programs", t.screen.text()) or [],
            esc(),
        )

    def test_one_is_ended_and_a_warning_is_cleared_from_there(self):
        demo = self.start()
        self.start("Shop", "badly")
        self.menu(on_text("● 1", "move"), on_text("End it"), on_text("Clear"), esc())
        demo.launched.stop.assert_called_once_with()
        self.assertEqual([program.name for program in running.every()], ["Demo"])

    def test_with_the_keyboard(self):
        self.start("Shop", "badly")
        self.menu(key("f2"), assert_on_screen("Shop"), key("right"), enter(), esc())
        self.assertEqual(running.every(), [])

    def test_the_ones_that_end_are_forgotten(self):
        for state in ("well", "closed", "stopped"):
            program = self.start(state=state)
            self.assertEqual(running.every(), [])
            program.launched.forget.assert_called_once_with()

    def test_the_same_project_twice(self):
        self.start()
        self.start()
        self.assertEqual([name for _, name, *_ in running.Source().items()], ["Demo (1)", "Demo (2)"])
        self.assertEqual(len(running.of("/Demo")), 2)

    def test_its_name_opens_the_screen_that_says_how_it_goes(self):
        self.start()
        self.menu(
            on_text("● 1", "move"),
            on_text("● Demo", offset=3),
            wait_for("running  1:15"),
            esc(),
            assert_on_screen("Option 1"),
            esc(),
        )

    def test_the_time(self):
        self.assertEqual([running.clock(n) for n in (5, 75, 3909)], ["0:05", "1:15", "1:05:09"])


if __name__ == "__main__":
    unittest.main()
