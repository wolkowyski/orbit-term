"""What the mouse does the same in every screen: the bars, the way at the top, the links, F1, the box to search and the
texts that slide."""

import unittest
from unittest import mock

from support import (
    LEAVE,
    FakeTerminal,
    GitTestCase,
    Mouse,
    ProgramTestCase,
    UITestCase,
    assert_on_screen,
    char,
    ctrl,
    esc,
    key,
    on_text,
    release,
    text,
    wait_for,
)

from orbit import home, system
from orbit.core import preferences
from orbit.core import project as P
from orbit.git import changes_screen
from orbit.project import files_screen
from orbit.ui.menu_screen import back, item
from orbit.ui.pointer import link_in
from orbit.ui.screen import Frame
from orbit.ui.scrollbar import Bar, Grip


def drag_bar(sign, across=0, down=0):
    """Takes the first piece of a bar (the last letter of `sign`) and moves it."""

    def step(terminal):
        x, y = terminal.screen.find(sign)
        x += len(sign) - 1
        return [Mouse(x, y, "press"), Mouse(x + across, y + down, "drag"), release(x + across, y + down)]

    return step


class BarTests(unittest.TestCase):
    def bar(self, start=0, **options):
        self.moved = []
        return Bar(9, 2, 10, 100, 10, start, self.moved.append, **options)

    def test_it_says_which_part_is_in_view(self):
        self.assertEqual(self.bar().lit(), (2, 2))
        self.assertEqual(self.bar(90).lit(), (11, 11))
        self.assertFalse(Bar(9, 2, 10, 10, 10, 0, None).needed)

    def test_dragging_goes_from_one_end_to_the_other(self):
        bar = self.bar()
        grip = bar.grip(9, 2)
        for row in (2, 11, 40, -3):
            bar.drag(9, row, grip)
        self.assertEqual(self.moved, [0, 90, 90, 0])
        self.assertIsNone(bar.grip(5, 2))
        self.assertIsNone(bar.grip(9, 12))

    def test_a_lying_one_goes_sideways(self):
        bar = self.bar(lying=True)
        self.assertIsNotNone(bar.grip(5, 9))
        bar.drag(11, 9, 0)
        self.assertEqual(self.moved, [90])

    def test_with_care_it_stops_at_every_line(self):
        """Old: with 1000 lines each place of the bar was 100 of them, and the ones in between could not be reached."""
        start = [0]
        bar = lambda: Bar(9, 0, 10, 1000, 10, start[0], lambda to: start.__setitem__(0, to))  # noqa: E731
        grip = Grip(0, bar(), 9, 0, now=0.0)
        for place in range(1, 5):
            grip.drag(bar(), 9, place, now=place * 0.5)
        self.assertEqual(start[0], 4)
        grip.drag(bar(), 9, 5, now=2.05)  # fast, it is worth what it is in the bar
        self.assertGreater(start[0], 90)
        before = start[0]
        grip.drag(bar(), 9, 4, now=9.0)
        self.assertEqual(start[0], before - 1)
        grip.drag(bar(), 9, 9, now=9.01)
        self.assertEqual(start[0], 990)

    def test_past_its_ends_it_stays_there(self):
        """Old: coming back from past an end the bar jumped to the other one."""
        for lying in (False, True):
            start = [0]
            bar = lambda: Bar(9, 0, 10, 100, 10, start[0], lambda to: start.__setitem__(0, to), lying=lying)  # noqa: E731, B023
            place = lambda along: (along, 9) if lying else (9, along)  # noqa: E731, B023
            grip, seen = Grip(0, bar(), *place(0), now=0.0), []
            for n, along in enumerate((5, 9, 14, 20, 15, 10, 9, 8, 4, 0, -3, -9, -2, 0, 1), 1):
                grip.drag(bar(), *place(along), now=n * 0.01)
                seen.append(start[0])
            self.assertEqual(seen[1:7], [90] * 6)
            self.assertEqual(seen[9:14], [0] * 5)
            self.assertTrue(0 < seen[-1] < 20)

    def test_it_is_only_taken_from_where_it_is_drawn(self):
        """Old: the letter at its left took it too."""
        self.assertIsNone(self.bar().grip(8, 2))
        self.assertIsNone(self.bar().grip(10, 2))

    def test_both_get_thicker_when_they_are_used(self):
        rows = [" " * 12] * 12
        self.bar().draw(rows, held=True)
        self.assertIn("█", rows[2])
        rows = [" " * 12] * 12
        self.bar(lying=True).draw(rows, held=True)
        self.assertIn("▄", rows[9])

    def test_a_list_a_bit_longer_than_the_window_has_a_place_for_each_line(self):
        for total in range(21, 31):
            seen = set()
            bar = Bar(0, 0, 20, total, 20, 0, seen.add)
            for place in range(20):
                bar.drag(0, place, 0)
            self.assertEqual(seen, set(range(total - 20 + 1)), total)


class ShapeTests(ProgramTestCase):
    """The pointer of the mouse says what is under it, in the terminals that can change it."""

    def shapes(self, *script):
        shapes = []
        with (
            mock.patch.object(FakeTerminal, "draws_shapes", True),
            mock.patch.object(FakeTerminal, "write", lambda _, data: shapes.append(data) if "]22;" in data else None),
        ):
            self.run_program(*script)
        return [shape[5:-2] for shape in shapes]

    def test_each_thing_has_its_own(self):
        self.add_project()
        look = lambda x, y: lambda _: [Mouse(x, y, "move")]  # noqa: E731
        with mock.patch.object(home.HomeScreen, "render", autospec=True) as render:
            frame = Frame(
                [""] * 30,
                {"input": (2, 0, 9), ("option", 8): (4, 0, 9), "off": (6, 0, 9), "still": (8, 0, 9)},
                off={"off"},
                bars=[Bar(20, 0, 10, 40, 10, 0, lambda to: None)],
                still={"still"},
                reading=(12, 14, 2, 9),
            )
            render.side_effect = lambda *_: frame
            places = (3, 2), (3, 4), (3, 6), (20, 2), (3, 8), (3, 13), (9, 13)
            held = Mouse(20, 1, "press"), Mouse(20, 3, "drag"), Mouse(20, 3, "release")
            found = self.shapes(*(look(x, y) for x, y in places), *held, ctrl("c"))
        self.assertEqual(
            found,
            [
                "default",
                "text",
                "pointer",
                "not-allowed",
                "pointer",
                "default",
                "text",
                "default",
                "ns-resize",
                "pointer",
            ],
        )

    def test_the_settings_can_leave_it_as_it_is(self):
        preferences.set("pointer_shapes", False)
        self.assertEqual(self.shapes(Mouse(3, 3, "move"), Mouse(40, 20, "move"), ctrl("c")), [])


class DraggingTests(UITestCase):
    def test_the_bar_of_a_long_menu(self):
        ui = self.session(drag_bar("┃", down=30), on_text("Option 60"), rows=20)
        self.assertEqual(ui.menu([*(item(str(i), f"Option {i}") for i in range(1, 61)), back()]), "60")

    def test_the_bar_of_a_page_of_text(self):
        ui = self.session(
            assert_on_screen("row 0"), drag_bar("┃", down=30), assert_on_screen("row 99"), on_text("Back"), rows=20
        )
        ui.view([f"row {i}" for i in range(100)])

    def test_the_bar_of_the_first_screen(self):
        projects = [{"name": f"P{n:02}", "folder": f"/none/{n}", "favorite": False} for n in range(40)]
        with mock.patch.object(home, "Reader") as reader:
            reader.return_value.left = 0
            reader.return_value.collect.return_value = False
            ui = self.session(assert_on_screen("P00"), drag_bar("…     ┃", down=30), on_text("P39"), rows=30)
            self.assertEqual(ui.run(home.HomeScreen(projects))[1]["name"], "P39")


class DetailTests(GitTestCase):
    columns, rows = 120, 30

    def test_a_line_that_is_longer_than_its_card_is_read_with_the_bar_or_the_keys(self):
        self.repo.write("wide.txt", "beginning " + "x" * 200 + " the end\n")
        self.act(
            files_screen.show,
            on_text("wide.txt"),
            assert_on_screen("beginning"),
            drag_bar("━", across=80),
            assert_on_screen("the end"),
            *[key("left", shift=True)] * 40,
            assert_on_screen("beginning"),
            *[Mouse(80, 9, "tilt", wheel=-1)] * 60,
            assert_on_screen("the end"),
            *[Mouse(80, 9, "tilt", wheel=1)] * 60,
            assert_on_screen("beginning"),
            esc(),
        )

    def test_looking_at_the_list_does_not_change_the_mark(self):
        """Old: with the bar and with the wheel the mark changed too."""
        for n in range(60):
            self.repo.write(f"file{n:02}.txt", "x")
        marked = []
        look = lambda t: marked.append([line for line in t.screen.lines() if "▌" in line]) or []  # noqa: E731
        self.act(
            changes_screen.show,
            drag_bar("┃", down=30),
            assert_on_screen("file59"),
            look,
            *[Mouse(5, 10, "wheel", wheel=1)] * 60,
            look,
            key("down"),
            look,
            esc(),
        )
        self.assertEqual(marked[0], [])
        self.assertIn("file00", marked[1][0])
        self.assertIn("file01", marked[2][0])


class WayTests(ProgramTestCase):
    columns, rows = 110, 40

    def test_each_name_goes_back_to_its_place(self):
        self.add_project()
        (self.folder / "main.py").write_text("print(1)\n")
        self.run_program(
            on_text("Demo"),
            on_text("Code"),
            on_text("Browse"),
            assert_on_screen("Orbit › Demo › Code › Browse the files"),
            on_text("› Code", offset=3),
            assert_on_screen("Statistics"),
            on_text("Browse"),
            wait_for("main.py"),
            on_text("› Demo", offset=3),
            assert_on_screen("To-do list"),
            on_text("Settings"),
            on_text("Orbit"),
            assert_on_screen("Your projects"),
            LEAVE,
        )

    def test_a_question_in_between_is_left_too(self):
        self.add_project()
        (self.folder / "main.py").write_text("print(1)\n")
        self.run_program(on_text("Settings"), on_text("Theme"), on_text("› Settings", offset=3), esc(), LEAVE)
        self.assertEqual(self.saved()[0]["name"], "Demo")


class ReadingTests(UITestCase):
    columns, rows = 120, 20

    def test_a_text_is_only_selected_from_its_place(self):
        """Old: with the mouse beside the card, at any height of it, something was selected."""

        def beside(terminal):
            x, y = terminal.screen.find("first line")
            return [Mouse(x + 105, y, "press"), Mouse(x, y, "drag"), Mouse(x, y, "release"), ctrl("c")]

        self.session(beside, assert_on_screen("Nothing is selected"), esc()).view(["first line", "second line"])

    def test_the_wheel_goes_on_selecting(self):
        """Old: the selection only grew when the mouse moved after the wheel."""

        def select(terminal):
            x, y = terminal.screen.find("row 3")
            return [Mouse(x, y, "press"), Mouse(x + 5, y, "drag"), *[Mouse(x + 5, y, "wheel", wheel=-1)] * 4]

        self.session(select, ctrl("c"), assert_on_screen("Copied"), esc()).view([f"row {n}" for n in range(60)])
        self.assertEqual(self.clipboard.content, "\n".join(f"row {n}" for n in range(3, 8)))

    def test_a_page_with_long_lines_has_a_bar_to_go_to_the_sides(self):
        self.session(
            assert_on_screen("the beginning"),
            drag_bar("━", across=110),
            assert_on_screen("the end"),
            *[Mouse(60, 10, "tilt", wheel=1)] * 60,
            assert_on_screen("the beginning"),
            *[key("right")] * 30,
            assert_on_screen("the end"),
            esc(),
        ).view(["the beginning " + "x" * 200 + " the end"])

    def test_a_screen_that_does_not_fit_always_has_its_bar(self):
        """Old: the ones that did not say where it went had none, and could only be moved with the wheel."""
        from orbit.ui.screen import Screen

        class Tall(Screen):
            def render(self, columns, rows):
                return Frame([f"line {n}" for n in range(60)])

            def on_key(self, key):
                self.finish()

        self.session(assert_on_screen("┃"), drag_bar("┃", down=30), assert_on_screen("line 59"), esc()).run(Tall())


class LinkTests(UITestCase):
    def test_a_link_under_the_mouse_keeps_what_is_selected_of_it(self):
        """Old: it lost the color of the selection while the mouse was on it."""
        from orbit.ui import style
        from orbit.ui.text import highlight_range, strip_ansi, underline_range

        row = highlight_range("see https://a.b now", 4, 15, style.SELECTION)
        drawn = underline_range(row, 4, 15, keep=style.SELECTION)
        self.assertIn(style.SELECTION + "\033[4mhttps", drawn)
        self.assertEqual(strip_ansi(drawn), "see https://a.b now")
        self.assertIn(
            "\033[0m\033[4mhttps", underline_range(style.gray("see https://a.b"), 4, 15, keep=style.SELECTION)
        )

    def test_what_is_a_link(self):
        self.assertEqual(link_in("see (https://a.b/c?d=1).", 10), ("https://a.b/c?d=1", 5, 22))
        self.assertIsNone(link_in("see https://a.b/c", 1))

    def test_it_asks_before_opening_it_also_if_it_takes_two_rows(self):
        address = "https://example.com/" + "long/" * 20 + "end"
        with mock.patch.object(system, "open_page") as opened:
            ui = self.session(
                on_text("https://"),
                assert_on_screen("Open in the browser?"),
                char("n"),
                on_text("https://"),
                char("y"),
                esc(),
            )
            ui.view([f"Here: {address}"])
        opened.assert_called_once_with(address)

    def test_the_question_does_not_ask_about_itself(self):
        """Old: the address in the question was a link too, that opened the same question, again and again."""
        with mock.patch.object(system, "open_page") as opened:
            ui = self.session(on_text("https://"), on_text("https://"), esc(), assert_on_screen("Look at"), esc())
            ui.view(["Look at https://example.com"])
        opened.assert_not_called()

    def test_dragging_over_it_selects_its_text(self):
        def select(terminal):
            x, y = terminal.screen.find("https://")
            return [Mouse(x, y, "press"), Mouse(x + 8, y, "drag"), release(x + 8, y), key("c", ctrl=True)]

        ui = self.session(select, assert_on_screen("Copied"), esc())
        ui.view(["https://example.com"])
        self.assertEqual(self.clipboard.content, "https://")


class BoxTests(UITestCase):
    def test_a_click_takes_the_box_and_another_one_lets_it_go(self):
        lit = []
        look = lambda t: lit.append(t.screen.cursor_visible) or []  # noqa: E731
        ui = self.session(
            look,
            on_text("Type to search"),
            look,
            on_text("Somewhere"),
            look,
            *text("tw"),
            look,
            esc(),
            look,
            esc(),
            rows=30,
        )
        from orbit.ui import style

        ui.menu([item("1", "One"), item("2", "Two"), back()], header=[style.head("Somewhere")])
        self.assertEqual(lit, [False, True, False, True, False])

    def test_the_help_opens_with_a_click(self):
        ui = self.session(on_text("F1 help"), assert_on_screen("Help"), esc(), esc())
        self.assertEqual(ui.menu([item("1", "One"), back()]), "0")


class SlidingTests(ProgramTestCase):
    def test_a_long_name_and_a_long_folder_slide_in_the_first_screen(self):
        name = "A project with a name that is much longer than its column, really"
        self.add_project(name)
        self.run_program(
            wait_for("Folder"),
            on_text("A project with", "move"),
            wait_for("its column, really"),
            LEAVE,
        )
        self.assertEqual(P.projects[0]["name"], name)


if __name__ == "__main__":
    unittest.main()
