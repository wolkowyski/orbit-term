"""The mouse: hover lights a button, a click chooses, dragging selects text, a double click picks a word."""

from support import (
    Mouse,
    UITestCase,
    assert_on_screen,
    char,
    click,
    ctrl,
    enter,
    esc,
    key,
    on_text,
    press,
    release,
    wheel,
)

from orbit.ui.menu_screen import item, section
from orbit.ui.selection import ClickTracker


class MenuMouseTests(UITestCase):
    def entries(self):
        return [section("Branches"), item("13", "See branches"), item("14", "Create a new branch"), item("0", "Back")]

    def test_click_chooses_the_button_under_the_mouse(self):
        ui = self.session(on_text("Create a new branch"))
        self.assertEqual(ui.menu(self.entries()), "14")

    def test_hover_lights_only_what_is_under_the_mouse(self):
        lit = []

        def look(terminal):
            lit.append([line for line in terminal.screen.lines() if "│▌" in line])
            return [enter()]

        ui = self.session(on_text("Create a new branch", "move"), look)
        self.assertEqual(ui.menu(self.entries()), "14")  # Enter picks what the mouse marked
        self.assertTrue(lit[0] and "Create a new branch" in lit[0][0])

    def test_the_option_under_the_mouse_lights_up_when_the_menu_opens(self):
        """Old: after a click, the menu that opened did not know where the mouse was until it moved."""
        other = [item(str(n), f"Option {n}") for n in range(9)]
        lit = []
        look = lambda t: lit.append([line for line in t.screen.lines() if "│▌" in line]) or []  # noqa: E731
        ui = self.session(on_text("Create a new branch", "press"), look, esc(), look, key("down"), esc())
        self.assertEqual(ui.menu(self.entries()), "14")
        ui.menu([*other, item("0", "Back", foot=True)])  # the mouse is still there
        self.assertRegex(lit[0][0], r"▌ Option \d")
        ui.menu(self.entries())  # Esc goes back, and the mouse is still what is being used
        self.assertIn("Create a new branch", lit[1][0])

    def test_with_the_keyboard_the_mouse_that_rests_somewhere_marks_nothing(self):
        ui = self.session(on_text("Create a new branch", "move"), enter(), assert_on_screen("▌ See branches"), enter())
        ui.menu(self.entries())
        self.assertEqual(ui.menu(self.entries()), "13")

    def test_the_wheel_marks_what_gets_under_the_mouse(self):
        """Old: the options moved and the mark went with them."""
        entries = [item(str(i), f"Option {i}") for i in range(1, 41)] + [item("0", "Back", foot=True)]
        under = []

        def look(terminal):
            line = terminal.screen.lines()[place[1]]
            under.append("▌" in line)
            return []

        place = [0, 0]

        def begin(terminal):
            place[:] = terminal.screen.find("Option 3")
            return [Mouse(*place, "move")]

        steps = [step for _ in range(4) for step in (lambda _: [wheel(-1, *place)], look)]
        ui = self.session(begin, look, *steps, esc(), rows=12)
        ui.menu(entries)
        self.assertEqual(under, [True] * 5)

    def test_click_outside_any_button_does_nothing(self):
        ui = self.session(click(0, 0), enter())
        self.assertEqual(ui.menu(self.entries()), "13")

    def test_long_label_slides_while_the_mouse_rests_on_it(self):
        from orbit.ui.menu_screen import MenuScreen
        from orbit.ui.screen import hit

        long_label = "Recover deleted commits (for a limited time) and some more text"
        screen = MenuScreen([item("1", long_label), item("2", "Other"), item("0", "Back")])
        frame = screen.render(40, 20)
        row = frame.zones["2"][0]
        self.assertIn("…", frame.lines[frame.zones["1"][0]])  # cut with dots while nobody looks at it
        line, start, _ = frame.zones["1"]
        screen.clock = lambda: 0.0
        screen.on_mouse(Mouse(start + 3, line, "move"), line, frame)
        first = screen.render(40, 20).lines[line]
        for step in range(1, 12):
            screen.marquee.tick(step * 0.2)
        later = screen.render(40, 20).lines[line]
        self.assertNotEqual(first, later)
        self.assertIn("limited", later)
        self.assertEqual(hit(frame.zones, row, frame.zones["2"][1]), "2")


class ClickTrackerTests(UITestCase):
    def test_double_click_by_time_or_by_flag(self):
        tracker = ClickTracker()
        self.assertFalse(tracker.press((1, 1), now=0.0))
        self.assertTrue(tracker.press((1, 1), now=0.2))
        self.assertFalse(tracker.press((1, 1), now=5.0))
        self.assertFalse(tracker.press((2, 1), now=5.1))
        self.assertTrue(tracker.press((9, 9), double=True))


class TextSelectionTests(UITestCase):
    def test_double_click_selects_a_word_and_copies_it(self):
        def double(terminal):
            x, y = terminal.screen.find("feature")
            return [press(x + 1, y), release(x + 1, y), press(x + 1, y, double=True), release(x + 1, y)]

        ui = self.session(double, ctrl("c"), enter())
        ui.say("New branch: feature list")
        ui.pause()
        self.assertEqual(self.clipboard.content, "feature")

    def test_select_all_and_copy_long_line_without_breaks(self):
        ui = self.session(ctrl("a"), ctrl("c"), enter(), columns=30)
        ui.say("a very long line that takes several rows of the window")
        ui.say("second")
        ui.pause()
        self.assertEqual(self.clipboard.content, "a very long line that takes several rows of the window\nsecond")

    def test_selection_follows_the_mouse_outside_the_text(self):
        def drag(terminal):
            x, y = terminal.screen.find("alpha")
            return [press(x, y), Mouse(x + 50, y + 5, "drag"), release(x + 50, y + 5)]

        ui = self.session(drag, ctrl("c"), enter())
        ui.say("alpha")
        ui.say("beta")
        ui.pause()
        self.assertEqual(self.clipboard.content, "alpha\nbeta")

    def test_nothing_selected_message(self):
        ui = self.session(ctrl("c"), assert_on_screen("Nothing selected"), on_text("Back to the menu"))
        ui.view(["one", "two"])


class FieldMouseTests(UITestCase):
    def test_drag_inside_dialog_box_selects(self):
        from orbit.ui.dialogs import Button

        def drag(terminal):
            x, y = terminal.screen.find("hello world")
            return [press(x, y), Mouse(x + 5, y, "drag"), release(x + 5, y)]

        ui = self.session(drag, char("X"), enter())
        result = ui.dialog("T", [], [Button("Ok", "ok", True)], field="f", value="hello world")
        self.assertEqual(result, ("ok", "X world"))
