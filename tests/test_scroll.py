"""Scrolling: the wheel, the keyboard following the chosen option, screens taller than the window."""

import unittest

from support import UITestCase, assert_on_screen, enter, esc, key, on_text, wheel

from orbit.ui.menu_screen import item
from orbit.ui.viewport import Viewport


class ViewportTests(unittest.TestCase):
    def test_follows_the_focused_line(self):
        view = Viewport(footer=2)
        lines = [str(i) for i in range(30)]
        visible, offset = view.visible(lines, 10, 20)
        self.assertEqual(len(visible), 10)
        self.assertEqual(visible[-2:], ["28", "29"])  # the footer always stays at the bottom
        self.assertEqual(view.line_at(0), offset)

    def test_wheel_never_goes_past_the_ends(self):
        view = Viewport()
        lines = [str(i) for i in range(12)]
        view.visible(lines, 10)
        for _ in range(10):
            view.wheel(-1)
        self.assertEqual(view.offset, 2)
        self.assertEqual(view.line_at(0), 2)
        for _ in range(10):
            view.wheel(1)
        self.assertEqual(view.offset, 0)

    def test_header_and_footer_stay(self):
        view = Viewport(header=1, footer=1)
        lines = ["H"] + [str(i) for i in range(20)] + ["F"]
        view.visible(lines, 6)
        view.wheel(-1)
        visible, _ = view.visible(lines, 6)
        self.assertEqual(visible[0], "H")
        self.assertEqual(visible[-1], "F")
        self.assertEqual(visible[1], "1")
        self.assertEqual(view.line_at(1), 2)

    def test_stick_to_end_follows_new_lines_until_the_wheel_moves_up(self):
        view = Viewport(stick_to_end=True)
        lines = [str(i) for i in range(20)]
        visible, _ = view.visible(lines, 5)
        self.assertEqual(visible[-1], "19")
        view.wheel(1)
        lines.append("20")
        visible, _ = view.visible(lines, 5)
        self.assertNotEqual(visible[-1], "20")


class MenuScrollTests(UITestCase):
    def long_menu(self):
        return [item(str(i), f"Opción {i}") for i in range(1, 41)] + [item("0", "Volver")]

    def test_keyboard_keeps_the_chosen_option_in_view(self):
        ui = self.session(*[key("down")] * 30, assert_on_screen("Opción 31"), enter(), rows=12)
        self.assertEqual(ui.menu(self.long_menu()), "31")

    def test_wheel_scrolls_and_click_hits_what_is_shown(self):
        ui = self.session(*[wheel(-1)] * 15, on_text("Opción 20"), rows=12)
        self.assertEqual(ui.menu(self.long_menu()), "20")

    def test_question_line_stays_visible_while_scrolling(self):
        ui = self.session(*[wheel(-1)] * 50, assert_on_screen("escribe para buscar"), esc(), rows=12)
        self.assertEqual(ui.menu(self.long_menu()), "0")


class ConsoleScrollTests(UITestCase):
    def test_long_output_starts_at_the_end_and_the_wheel_goes_up(self):
        ui = self.session(
            assert_on_screen("línea 99"),
            *[wheel(1)] * 95,
            assert_on_screen("línea 3"),
            on_text("Presiona Enter"),
            rows=10,
        )
        for i in range(100):
            ui.say(f"línea {i}")
        ui.pause()

    def test_view_starts_at_the_top(self):
        ui = self.session(
            assert_on_screen("fila 0"),
            *[wheel(-1)] * 60,
            assert_on_screen("fila 59"),
            on_text("Volver al menú"),
            rows=10,
        )
        ui.view([f"fila {i}" for i in range(60)])
