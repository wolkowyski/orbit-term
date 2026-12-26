"""Reusable pieces: measuring and cutting text, the text box, the rows of buttons, drawing frames."""

import unittest

from support import FakeTerminal, UITestCase, char, ctrl, key

from orbit.term.events import Key
from orbit.ui import buttons, style, text
from orbit.ui.render import Painter
from orbit.ui.textfield import TextField


class TextMeasureTests(unittest.TestCase):
    def test_width_counts_columns(self):
        self.assertEqual(text.width("a\u0301b"), 2)
        self.assertEqual(text.width("日本"), 4)
        self.assertEqual(text.width("\033[31mhello\033[0m"), 5)

    def test_cut_keeps_colors_and_adds_dots(self):
        out = text.cut("\033[31mabcdefghij\033[0m", 6)
        self.assertEqual(text.strip_ansi(out), "abcde…")
        self.assertTrue(out.startswith("\033[31m"))

    def test_cut_measures_wide_characters(self):
        out = text.cut("日本語のテキスト", 7)
        self.assertLessEqual(text.width(out), 7)

    def test_window_slides_with_colors(self):
        self.assertEqual(text.strip_ansi(text.window("\033[32mhello\033[0m", 1, 3)), "ell")

    def test_slide_goes_and_comes_back(self):
        self.assertEqual([text.slide_offset(p, 3, 2) for p in range(9)], [0, 1, 2, 3, 3, 2, 1, 0, 0])

    def test_split_rows_keeps_color(self):
        rows = text.split_rows("\033[90mabcdef", 4)
        self.assertEqual([text.strip_ansi(r) for r in rows], ["abcd", "ef"])
        self.assertIn("\033[90m", rows[1])

    def test_sanitize_removes_dangerous_codes(self):
        self.assertEqual(text.sanitize("progress 10%\rprogress 20%"), "progress 20%")
        self.assertEqual(text.sanitize("a\tb"), "a   b")
        self.assertEqual(text.sanitize("\x1b[2J\x1b[Hclean\x1b[31m red"), "clean\x1b[31m red")
        self.assertEqual(text.sanitize("\033]8;;http://x\033\\link"), "link")
        self.assertEqual(text.sanitize("\033[38:5:1mred\033[>4;1m x\033[12"), "red x")  # odd colors, a code cut short

    def test_clean_paste(self):
        self.assertEqual(text.clean_paste(" a\tb\n c\u200b "), "a b c")

    def test_word_at(self):
        self.assertEqual(text.word_at("foo bar", 5), (4, 7))

    def test_fold_for_search(self):
        self.assertEqual(text.fold("Canción ÁRBOL"), "cancion arbol")

    def test_highlight_range(self):
        out = text.highlight_range("\033[32mabcdef\033[0m", 1, 3, "<S>")
        self.assertEqual(text.strip_ansi(out).replace("<S>", ""), "abcdef")
        self.assertIn("<S>bc", out)


class TextFieldTests(UITestCase):
    def test_typing_and_editing_keys(self):
        box = TextField("ab")
        box.key(key("left"))
        box.key(char("x"))
        self.assertEqual((box.text, box.cursor), ("axb", 2))
        box.key(key("backspace"))
        self.assertEqual(box.text, "ab")
        box.key(key("home"))
        box.key(key("delete"))
        self.assertEqual(box.text, "b")
        self.assertEqual(box.key(key("enter")), "enter")
        self.assertEqual(box.key(key("esc")), "esc")

    def test_shift_selection_and_replace(self):
        box = TextField("hello")
        box.key(key("left", shift=True))
        self.assertEqual(box.selection(), (4, 5))
        box.key(char("X"))
        self.assertEqual(box.text, "hellX")

    def test_select_all_copy_and_paste(self):
        box = TextField("hello")
        box.key(ctrl("a"))
        self.assertEqual(box.key(ctrl("c")), "copy")
        self.assertEqual(self.clipboard.content, "hello")
        self.clipboard.content = "world\n"
        box.key(ctrl("v"))
        self.assertEqual(box.text, "world")

    def test_paste_limits(self):
        box = TextField("", max_length=5)
        box.paste("too long")
        self.assertEqual(box.text, "")
        self.assertIn("long", text.strip_ansi(box.message))
        box.paste("")
        self.assertIn("to paste", text.strip_ansi(box.message))

    def test_long_text_scrolls_to_keep_cursor_visible(self):
        value = "C:/Users/somebody/Documents/Projects/MyProjectWithALongName/releases/2026"
        box = TextField(value)
        drawn, cursor = box.render(30, boxed=True)
        self.assertIn("2026", text.strip_ansi(drawn))
        self.assertLessEqual(text.width(drawn), 30)
        self.assertLess(cursor, 30)
        box.key(key("home"))
        drawn, cursor = box.render(30, boxed=True)
        self.assertIn("C:/Users", text.strip_ansi(drawn))
        self.assertEqual(cursor, 1)

    def test_mouse_click_drag_and_double_click(self):
        box = TextField("one two three")
        box.render(40, boxed=False)
        box.mouse("press", 4, now=1.0)
        box.mouse("drag", 7)
        box.mouse("release", 7)
        self.assertEqual(box.selection(), (4, 7))
        box.mouse("press", 9, now=5.0)
        box.mouse("release", 9)
        box.mouse("press", 9, now=5.1)
        self.assertEqual(box.selection(), (8, 13))

    def test_the_keys_of_any_other_box(self):
        """Old: the search only had the arrows, and on the first screen not even those."""
        box = TextField("one two-three four")
        for keys, cursor in (
            ([key("left", ctrl=True)], 14),
            ([key("left", alt=True)], 8),
            ([Key("char", "b", alt=True)], 7),
            ([key("right", ctrl=True)], 8),
            ([key("home")], 0),
            ([ctrl("e")], 18),
        ):
            for pressed in keys:
                box.key(pressed)
            self.assertEqual(box.cursor, cursor, keys)
        box.key(key("left", ctrl=True, shift=True))
        self.assertEqual(box.selection(), (14, 18))
        box.key(ctrl("x"))
        self.assertEqual((box.text, self.clipboard.content), ("one two-three ", "four"))
        box.key(key("backspace", ctrl=True))
        self.assertEqual(box.text, "one two-")
        box.key(ctrl("w"))
        self.assertEqual(box.text, "one two")
        box.key(key("home"))
        box.key(key("delete", ctrl=True))
        self.assertEqual(box.text, " two")
        for _ in range(4):
            box.key(ctrl("z"))
        self.assertEqual(box.text, "one two-three four")
        box.key(ctrl("y"))
        self.assertEqual(box.text, "one two-three ")
        box.key(ctrl("u"))
        self.assertEqual(box.text, "")

    def test_placeholder_when_empty(self):
        style.set_enabled(False)
        box = TextField("", placeholder="Name")
        drawn, _ = box.render(12)
        self.assertEqual(drawn, "[Name      ]")


class ButtonRowTests(unittest.TestCase):
    def setUp(self):
        style.set_enabled(False)

    def tearDown(self):
        style.set_enabled(True)

    def test_each_box_is_where_the_layout_says(self):
        labels = ["Yes", "No"]
        lines, places = buttons.draw(labels, 1, 80)
        self.assertEqual(lines, ["  Yes    [ No ]"])
        row, start, end = places[1]
        self.assertEqual(lines[row][start:end], "[ No ]")

    def test_the_ones_that_do_not_fit_are_shared_out_and_none_is_left_alone(self):
        """The first screen had one button under the other five."""
        labels = ["Add", "Search a folder", "Bring from GitHub", "Your activity", "Settings", "Exit"]
        for columns in range(60, 100):
            rows = [row for row, _, _ in buttons.layout(labels, columns)]
            self.assertGreater(rows.count(rows[-1]), 1, columns)
        lines, places = buttons.draw(labels, 5, 70)
        row, start, end = places[5]
        self.assertEqual((len(lines), lines[row][start:end]), (2, "[ Exit ]"))

    def test_one_longer_than_the_screen_gets_shorter(self):
        lines, _ = buttons.draw(["Copy the folder's path", "Exit"], -1, 20)
        self.assertEqual(text.width(lines[0]), 20)
        self.assertIn("…", lines[0])


class PainterTests(unittest.TestCase):
    def test_rows_never_wrap_and_frames_are_not_repeated(self):
        terminal = FakeTerminal(columns=20, rows=5)
        painter = Painter(terminal)
        rows = ["a" * 50, "日本語" * 10, "fin"]
        painter.paint(rows)
        self.assertEqual(terminal.screen.scrolled, 0)
        self.assertEqual(terminal.screen.lines()[2], "fin")
        writes = terminal.frames
        painter.paint(rows)
        self.assertEqual(terminal.frames, writes)

    def test_only_the_rows_that_changed_are_written(self):
        terminal = FakeTerminal(columns=20, rows=5)
        painter, written = Painter(terminal), []
        painter.paint(["one", "two", "three"])
        real = terminal.write
        terminal.write = lambda data: (written.append(data), real(data))
        painter.paint(["one", "TWO", "three"])
        self.assertIn("TWO", written[0])
        self.assertNotIn("three", written[0])
        self.assertEqual(terminal.screen.lines()[:3], ["one", "TWO", "three"])
        terminal.resize(30, 6)
        painter.paint(["one", "TWO", "three"])  # another window size: everything again
        self.assertEqual(terminal.screen.lines()[:3], ["one", "TWO", "three"])

    def test_nothing_drawn_can_move_the_cursor(self):
        """What a commit, a file or a program says goes to the screen: it must not be able to clear it, change the
        title of the window or write in the clipboard."""
        terminal, written = FakeTerminal(columns=60, rows=5), []
        terminal.write = written.append
        Painter(terminal).paint(["bad \033]52;c;SG9sYQ==\007 \033[2J\033[1;1H end \033[31mred\033[0m", "a\tb"])
        self.assertNotIn("\033]52", written[0])
        self.assertNotIn("\033[2J", written[0])
        self.assertIn("\033[31mred", written[0])
        self.assertIn("a   b", written[0])


if __name__ == "__main__":
    unittest.main()
