"""Questions and pauses: centered dialogs and the console screen with its prompts."""

import unittest
from unittest import mock

from support import (
    UITestCase,
    assert_on_screen,
    char,
    ctrl,
    enter,
    esc,
    key,
    move,
    on_text,
    paste,
    press,
    release,
    text,
    wheel,
)

from orbit import ui
from orbit.ui.dialogs import Button
from orbit.ui.marquee import fit
from orbit.ui.menu_screen import item
from orbit.ui.text import split_rows_by_words, strip_ansi


class DialogTests(UITestCase):
    def test_type_and_accept(self):
        ui = self.session(*text("abc"), enter())
        result = ui.dialog(
            "T",
            ["hello"],
            [Button("OK", "ok", True), Button("Cancel", "no")],
            field="Name",
            validate=lambda v: v.upper(),
            esc="no",
        )
        self.assertEqual(result, ("ok", "ABC"))

    def test_validation_message_stays_until_next_key(self):
        def check(terminal):
            self.assertIn("It has to be", terminal.screen.text())
            return []

        ui = self.session(char("1"), enter(), check, key("backspace"), *text("ok"), enter())

        def validate(value):
            if value[0].isdigit():
                raise ValueError("It has to be a name.")
            return value

        self.assertEqual(ui.dialog("T", [], [Button("Ok", "ok", True)], field="x", validate=validate), ("ok", "ok"))

    def test_click_button(self):
        ui = self.session(on_text("No"))
        self.assertFalse(ui.yes_no("Pregunta", ["Sure?"]))
        ui = self.session(on_text("Yes"))
        self.assertTrue(ui.yes_no("Pregunta", ["Sure?"]))

    def test_yes_no_letters_and_escape(self):
        self.assertTrue(self.session(char("y")).yes_no("T", ["?"]))
        self.assertFalse(self.session(esc()).yes_no("T", ["?"]))
        self.assertFalse(self.session(enter()).yes_no("T", ["?"]))  # starts on No

    def test_tab_moves_focus_between_box_and_buttons(self):
        ui = self.session(*text("x"), key("tab"), key("tab"), enter())
        result = ui.dialog("T", [], [Button("A", "a", True), Button("B", "b")], field="f")
        self.assertEqual(result, ("b", None))

    def test_confirm_typing(self):
        ui = self.session(
            *text("delete"), enter(), assert_on_screen("exactly as shown"), ctrl("a"), *text("DELETE"), enter()
        )
        self.assertTrue(ui.confirm_typing("Delete", ["danger"], "DELETE"))

    def test_paste_into_box(self):
        ui = self.session(paste("C:\\My things\\x"), enter())
        self.assertEqual(ui.ask_text("Folder", "Path"), "C:\\My things\\x")

    def test_buttons_in_rows(self):
        ui = self.session(on_text("Back"))
        key_, _ = ui.dialog(
            "Orbit",
            ["What?"],
            [
                ("Both", "both"),
                ("PySide6", "pyside6"),
                ("PySide2", "pyside2"),
                ("Create a venv without PySide", "none"),
                ("Do not create it", "no"),
                ("Back", "atras"),
            ],
            rows=(3, 1, 2),
            esc="atras",
        )
        self.assertEqual(key_, "atras")

    def test_ctrl_c_without_box_interrupts(self):
        ui = self.session(ctrl("c"))
        with self.assertRaises(KeyboardInterrupt):
            ui.yes_no("T", ["?"])


class ConsolePromptTests(UITestCase):
    def test_confirm_shows_what_was_said_above(self):
        ui = self.session(assert_on_screen("Commits that come in"), char("y"))
        ui.say("Commits that come in to 'main':")
        self.assertTrue(ui.confirm("Merge?"))

    def test_confirm_with_mouse_and_arrows(self):
        self.assertTrue(self.session(on_text("Yes", "click")).confirm("Sure?"))
        self.assertTrue(self.session(key("left"), enter()).confirm("Sure?"))
        self.assertFalse(self.session(esc()).confirm("Sure?"))

    def test_ask_validates_and_repeats(self):
        def validate(value):
            if value not in ("1", "2"):
                raise ValueError("Type 1 or 2 (or Enter to cancel the merge).")
            return value

        ui = self.session(char("3"), enter(), assert_on_screen("Type 1 or 2"), char("2"), enter())
        self.assertEqual(ui.ask("which version? (1/2): ", validate), "2")

    def test_ask_empty_cancels(self):
        self.assertIsNone(self.session(enter()).ask("Name (empty to cancel): "))
        self.assertIsNone(self.session(esc()).ask("Name (empty to cancel): "))

    def test_ask_click_places_cursor_inside_text(self):
        ui = self.session(*text("abcd"), on_text("abcd", "press", offset=1), release(0, 0), char("X"), enter())
        self.assertEqual(ui.ask("Name: "), "aXbcd")

    def test_choose_with_actions_keeps_boxes_open(self):
        calls = []

        def copy():
            calls.append(1)
            return "Copied to the clipboard."

        ui = self.session(on_text("Copy"), assert_on_screen("Copied to the clipboard."), on_text("Exit"))
        index = ui.choose("", ["Copy the folder's path", "Open the folder", "Exit"], initial=2, actions={0: copy})
        self.assertEqual((index, calls), (2, [1]))

    def test_pause_by_enter_and_by_click(self):
        self.session(enter()).pause()
        ui = self.session(on_text("Press Enter"))
        ui.say("Done.")
        ui.pause()
        self.assertFalse(ui.transcript.unseen())

    def test_pause_only_when_there_is_something_new(self):
        ui = self.session()
        ui.pause_if_unseen()  # nothing said: no pause, no events needed
        ui = self.session(enter())
        ui.say("Branch deleted.")
        ui.pause_if_unseen()
        self.assertFalse(ui.transcript.unseen())

    def test_view_and_back(self):
        ui = self.session(assert_on_screen("You're on the branch"), on_text("Back to the menu"))
        ui.view(["* main  abc123 one"], header=["You're on the branch: main", ""])
        self.assertFalse(ui.transcript.unseen())
        self.assertIn("* main  abc123 one", [strip_ansi(line.text) for line in ui.transcript.lines])

    def test_select_text_and_copy(self):
        ui = self.session(on_text("branch", "press"), move(0, 0), lambda t: [], enter())
        ui.say("On branch main")
        # a press without drag selects nothing; then Enter continues
        ui.pause()

    def test_drag_selects_and_ctrl_c_copies(self):
        def drag(terminal):
            x, y = terminal.screen.find("main")
            from support import Mouse

            return [press(x, y), Mouse(x + 2, y, "drag"), Mouse(x + 4, y, "drag"), release(x + 4, y)]

        ui = self.session(drag, ctrl("c"), assert_on_screen("Copied"), enter())
        ui.say("On branch main.")
        ui.pause()
        self.assertEqual(self.clipboard.content, "main")


class LayoutTests(UITestCase):
    def test_lists_in_questions_share_their_left_edge(self):
        self.install(enter())
        ui.dialog("List", ["   - a.txt", "   - a/folder/that/is/much/longer/file.txt"], [("Ok", "ok")])
        lines = self.terminal.screen.lines()
        short = next(line for line in lines if "- a.txt" in line)
        long = next(line for line in lines if "file.txt" in line)
        self.assertEqual(short.index("- "), long.index("- "))

    def test_the_box_and_the_buttons_stay_in_view_under_a_long_list(self):
        self.install(assert_on_screen("Save"), assert_on_screen("Message"), *text("hello"), enter())
        answer = ui.dialog(
            "Commit", [f"   file {n}" for n in range(200)], [Button("Save", "ok", True)], field="Message"
        )
        self.assertEqual(answer, ("ok", "hello"))

    def test_menu_numbers_line_up_from_9_to_10(self):
        self.install(enter())
        ui.menu([item(str(n), f"option {n}") for n in range(8, 12)])
        lines = self.terminal.screen.lines()
        nine = next(line for line in lines if "option 9" in line)
        ten = next(line for line in lines if "option 10" in line)
        self.assertEqual(nine.index("option"), ten.index("option"))

    def test_long_messages_break_between_words(self):
        rows = [strip_ansi(r) for r in split_rows_by_words("so they do not mix with what you did afterwards", 30)]
        self.assertTrue(all(len(r) <= 30 for r in rows))
        self.assertEqual("".join(rows), "so they do not mix with what you did afterwards")
        self.assertTrue(all(r.endswith(" ") for r in rows[:-1]))

    def test_a_long_text_is_as_fast_as_a_short_one(self):
        """Old: every key and every move of the mouse measured again all the lines of the text."""
        self.install(*[wheel(-1)] * 50, on_text("Back to the menu"))
        with mock.patch("orbit.ui.console.fit", side_effect=fit) as measured:
            ui.view([f"line {n} with text" for n in range(20_000)])
        self.assertLess(measured.call_count, 24 * 60)


class ChecklistTests(UITestCase):
    THINGS = [("one", ""), ("two", ""), ("three", "")]

    def check(self, *script, **options):
        self.install(*script)
        return ui.check(self.THINGS, lambda n: f"Go on with {n}", **options)

    def test_marking_with_space_click_and_ctrl_a(self):
        self.assertEqual(self.check(char(" "), assert_on_screen("Go on with 2"), enter()), [1, 2])
        self.assertEqual(self.check(on_text("two"), on_text("Go on with 1"), marked=()), [1])
        self.assertEqual(
            self.check(ctrl("a"), enter(), assert_on_screen("Nothing is marked"), ctrl("a"), enter()), [0, 1, 2]
        )

    def test_leaving_without_choosing(self):
        self.assertIsNone(self.check(esc()))


if __name__ == "__main__":
    unittest.main()
