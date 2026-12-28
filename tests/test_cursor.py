"""The cursor of the text. Some terminals (kitty) draw it flying from where it was to where it is, so it never goes
anywhere that it is not going to be seen in, also while it is hidden."""

import unittest

from support import FakeTerminal, UITestCase, esc, key, on_text, text

from orbit.ui.menu_screen import back, item
from orbit.ui.render import PARK, Painter


class Watched(FakeTerminal):
    """Keeps where the cursor is after each time that something is drawn: (row, column, whether it is seen)."""

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.places = []

    def write(self, data):
        super().write(data)
        self.places.append((self.screen.row, self.screen.col, self.screen.cursor_visible))


class CursorTests(unittest.TestCase):
    def setUp(self):
        self.now, self.terminal = 0.0, Watched()
        self.painter = Painter(self.terminal, clock=lambda: self.now)

    def paint(self, first, **options):
        self.painter.paint([first, *["row"] * 9], **options)
        return self.terminal.places[-1]

    def test_drawing_does_not_take_it_away(self):
        """Old: hidden, it stayed at the end of the last row that was written, and came from there."""
        self.assertEqual(self.paint("a", rest=(7, 4)), (7, 4, False))
        self.assertEqual(self.paint("b", rest=(7, 4)), (7, 4, False))
        self.assertEqual(self.paint("c", cursor=(7, 4)), (7, 4, True))

    def test_when_it_is_hidden_it_waits_to_go_to_another_place(self):
        self.paint("a", cursor=(7, 4))
        self.assertEqual(self.paint("b", rest=(9, 2)), (7, 4, False))
        self.assertEqual(self.painter.parks_at, PARK)
        self.now = PARK
        self.assertEqual(self.paint("b", rest=(9, 2)), (9, 2, False))  # painted again only for this
        self.assertIsNone(self.painter.parks_at)

    def test_every_drawing_is_seen_at_once(self):
        written = []
        self.terminal.write = written.append
        self.paint("a") if self.terminal.places else self.painter.paint(["a"])
        self.assertTrue(written[0].startswith("\033[?2026h") and written[0].endswith("\033[?2026l"))


class MenuCursorTests(UITestCase):
    def test_it_is_only_seen_in_the_box(self):
        ui = self.session(key("down"), on_text("Type to search"), *text("on"), esc(), key("down"), esc())
        self.terminal = ui.terminal = ui.painter.terminal = Watched(self.terminal.script, 80, 30)
        ui.menu([item("1", "One"), item("2", "Two"), back()])
        box = self.terminal.screen.find("Type to search")
        seen = {(row, column) for row, column, visible in self.terminal.places if visible}
        self.assertEqual({row for row, _ in seen}, {box[1]})
        self.assertEqual({(row, column) for row, column, _ in self.terminal.places} - seen, set())


if __name__ == "__main__":
    unittest.main()
