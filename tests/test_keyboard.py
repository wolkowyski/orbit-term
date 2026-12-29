"""Moving with the keyboard or with the mouse: only one of them marks things, and changing from one to the other is seen
at once. The other tests are written for somebody who was already using the keyboard; these ones begin with nothing."""

import unittest
from unittest import mock

import support
from support import (
    FakeTerminal,
    Mouse,
    ProgramTestCase,
    UITestCase,
    assert_on_screen,
    char,
    enter,
    esc,
    key,
    on_text,
    text,
)

from orbit.ui import screen, style
from orbit.ui.menu_screen import MenuScreen, back, item, section
from orbit.ui.render import MOUSE, Painter


def nothing_marked(terminal):
    found = [line for line in terminal.screen.lines() if "▌" in line]
    if found:
        raise AssertionError(f"something is marked: {found}")
    return []


class Fresh:
    """Nobody has touched anything yet."""

    def setUp(self):
        super().setUp()
        for what, name, value in ((Painter, "hand", MOUSE), (screen._Shown, "_only_marks", support._only_marks)):
            patch = mock.patch.object(what, name, value)
            patch.start()
            self.addCleanup(patch.stop)


class MenuTests(Fresh, UITestCase):
    ENTRIES = [item("a", "First"), item("b", "Second"), item("c", "Third"), back()]

    def menu(self, *script, **options):
        return self.session(*script, rows=30).menu(self.ENTRIES, **options)

    def test_nothing_is_marked_until_something_is_used(self):
        """Old: for a moment the first option was lit, as if one was on it."""
        self.assertEqual(self.menu(nothing_marked, key("down"), assert_on_screen("▌ First"), enter()), "a")
        self.assertEqual(self.menu(nothing_marked, enter(), assert_on_screen("▌ First"), key("down"), enter()), "b")

    def test_esc_goes_back_to_the_mouse_and_only_then_leaves(self):
        self.assertEqual(self.menu(key("down"), assert_on_screen("▌ First"), esc(), nothing_marked, esc()), "0")

    def test_the_arrows_hide_the_mouse_until_it_moves(self):
        places = {}

        def on_third(terminal):
            places["third"] = terminal.screen.find("Third")
            return Mouse(*places["third"], "move")

        self.menu(
            on_third,
            assert_on_screen("▌ Third"),
            key("up"),
            assert_on_screen("▌ Second"),
            lambda _: Mouse(*places["third"], "move"),  # some consoles say it again when the screen changes
            assert_on_screen("▌ Second"),
            lambda _: Mouse(places["third"][0] + 1, places["third"][1], "move"),
            assert_on_screen("▌ Third"),
            esc(),
        )

    def test_leaving_the_window_leaves_nothing_marked(self):
        """Old: a button in the last row stayed lit after the mouse had gone out of the window."""
        self.menu(
            on_text("Second", "move"), assert_on_screen("▌ Second"), Mouse(-1, -1, "leave"), nothing_marked, esc()
        )

    def test_typing_marks_softly_what_enter_chooses(self):
        self.assertEqual(self.menu(*text("sec"), nothing_marked, assert_on_screen("▎ Second"), enter()), "b")

    def test_what_does_nothing_now_is_never_marked(self):
        entries = [item("a", "First"), item("b", "Second", off=True, about="Not yet"), item("c", "Third"), back()]
        ui = self.session(
            key("down"),
            key("down"),
            assert_on_screen("▌ Third"),
            on_text("Second", "move"),
            nothing_marked,
            assert_on_screen("Not yet"),
            on_text("Second"),
            esc(),
            rows=30,
        )
        self.assertEqual(ui.menu(entries), "0")

    def test_the_tab_in_view_is_not_a_button_any_more(self):
        shapes = []
        entries = [section("One"), item("a", "First"), section("Two"), item("b", "Second"), back()]
        with (
            mock.patch.object(FakeTerminal, "draws_shapes", True),
            mock.patch.object(FakeTerminal, "point", lambda _, shape: shapes.append(shape)),
        ):
            look = lambda _: shapes.append("|") or []  # noqa: E731
            script = on_text("Two", "move"), look, on_text("Two"), assert_on_screen("Second"), look, esc()
            self.session(*script, rows=30).menu(entries, tabs=True)
        before, after, _ = " ".join(shapes).split("|")
        self.assertEqual((before.split()[-1], after.split()[-1]), ("pointer", "default"))


class DialogTests(Fresh, UITestCase):
    def test_a_question_marks_its_button_when_the_keyboard_is_used(self):
        ui = self.session(enter(), enter(), rows=30)
        self.assertFalse(ui.yes_no("Sure?", ["Really"]))
        ui = self.session(char("y"))
        self.assertTrue(ui.yes_no("Sure?", ["Really"]))


class HomeTests(Fresh, ProgramTestCase):
    def test_esc_and_typing_do_not_go_to_the_projects(self):
        """Old: both lit up «Your projects», as if one had gone there."""
        self.add_project()
        lit = style.cyan("╭─")
        drawn = []

        def frames(terminal, data):
            drawn.append(data)
            FakeTerminal.screen_write(terminal, data)

        FakeTerminal.screen_write = FakeTerminal.write
        self.addCleanup(delattr, FakeTerminal, "screen_write")
        with mock.patch.object(FakeTerminal, "write", frames):
            self.run_program(
                esc(), nothing_marked, *text("dem"), nothing_marked, esc(), nothing_marked, on_text("Exit")
            )
        self.assertFalse([data for data in drawn if f"{lit} \033[1m{style.cyan('Your projects')}" in data])


class SlideTests(Fresh, UITestCase):
    def test_what_is_pressed_does_not_wait_for_the_slides(self):
        """Old: going fast through several screens, all of them slid in one after the other once one had stopped."""
        ui = self.session(rows=30)
        terminal, shifts = ui.terminal, []
        paint = Painter.paint

        def watch(painter, rows, cursor=None, shift=0, rest=None):
            shifts.append(shift)
            paint(painter, rows, cursor, shift, rest)

        ui.slides = True
        ui._direction(MenuScreen([item("x", "Before")]))
        waiting = [key("down"), key("down"), key("enter")]
        terminal.read = lambda timeout=None: waiting.pop(0) if waiting else None
        with mock.patch.object(Painter, "paint", watch):
            self.assertEqual(ui.menu(MenuTests.ENTRIES), "b")
        self.assertEqual([shift for shift in shifts if shift], [])

    def test_every_screen_slides_and_so_does_going_back(self):
        """Old: only the menus did."""
        from orbit.ui.dialogs import Dialog
        from orbit.ui.help_screen import HelpScreen

        ui = self.session()
        menu = MenuScreen([item("x", "Before")])
        ui._direction(menu)
        for other in (HelpScreen(), Dialog("Sure?", [], [("Yes", "y")])):
            self.assertEqual((ui._direction(other), ui._direction(menu)), (1, -1))


if __name__ == "__main__":
    unittest.main()
