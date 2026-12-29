"""The search bar that every menu has: typing a word filters the list."""

import re

from support import UITestCase, assert_on_screen, char, enter, esc, key, on_text, paste, text

from orbit.ui.menu_screen import MenuScreen, back, item, section


def git_like_entries():
    return [
        section("Versions"),
        item("commit", "Make a commit"),
        item("tag", "Tag a version"),
        section("Branches"),
        item("branches", "See branches"),
        item("switch", "Switch branch"),
        back("Back to the main menu"),
    ]


class SearchTests(UITestCase):
    def test_typing_a_word_filters_and_enter_picks_the_first_match(self):
        ui = self.session(*text("branch"), assert_on_screen("See branches"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "branches")

    def test_search_ignores_accents_and_case(self):
        ui = self.session(*text("VERSION"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "tag")

    def test_arrows_move_inside_the_results(self):
        ui = self.session(*text("branch"), key("down"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "switch")

    def test_each_result_says_the_section_it_is_in(self):
        seen = []

        def look(terminal):
            seen.append(terminal.screen.text())
            return [esc(), esc()]

        ui = self.session(*text("commit"), look)
        self.assertEqual(ui.menu(git_like_entries()), "0")
        self.assertRegex(seen[0], "Make a commit +Versions")
        self.assertNotIn("Branches", seen[0])
        self.assertIn("Back to the main menu", seen[0])

    def test_few_results_of_a_long_menu_do_not_say_that_there_are_more(self):
        """Old: the blank rows under the results counted as options out of sight."""
        entries = [item(str(i), f"Option {i}") for i in range(1, 60)] + [item("0", "Back", foot=True)]
        seen = []
        ui = self.session(assert_on_screen("┃"), *text("option 37"), lambda t: seen.append(t.screen.text()), enter())
        self.assertEqual(ui.menu(entries), "37")
        self.assertNotIn("┃", seen[0])

    def test_no_results_shows_a_message_and_esc_clears(self):
        ui = self.session(
            *text("zzz"),
            assert_on_screen("Nothing with «zzz»"),
            enter(),
            assert_on_screen("Nothing with «zzz»"),
            esc(),
            enter(),
        )
        self.assertEqual(ui.menu(git_like_entries()), "commit")

    def test_a_new_search_bar_is_one_line(self):
        # Any list of entries becomes a searchable menu with mouse, shortcuts and scroll in one call.
        entries = [item(str(i), f"Option {i}") for i in range(1, 40)] + [item("0", "Back")]
        ui = self.session(*text("option 37"), enter())
        self.assertEqual(ui.menu(entries), "37")

    def test_search_text_box_has_selection_and_paste(self):
        self.clipboard.content = "branches"
        from support import ctrl

        ui = self.session(*text("xx"), ctrl("a"), ctrl("v"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "branches")


class MenuKeyboardTests(UITestCase):
    def test_enter_on_first_and_escape_goes_back(self):
        ui = self.session(enter())
        self.assertEqual(ui.menu(git_like_entries()), "commit")
        ui = self.session(esc())
        self.assertEqual(ui.menu(git_like_entries()), "0")

    def test_a_number_that_is_not_there_says_so(self):
        ui = self.session(*text("99"), enter(), assert_on_screen("There is no option"), char("2"), enter())
        self.assertEqual(ui.menu(git_like_entries(), numbers=True), "tag")

    def test_in_a_menu_with_numbers_typing_one_lights_its_option_up(self):
        lit = []

        def look(terminal):
            lit.append([line for line in terminal.screen.lines() if "▌" in line or "▎" in line])
            return []

        ui = self.session(look, char("3"), look, char("3"), look, key("backspace"), enter())
        self.assertEqual(ui.menu(git_like_entries(), numbers=True), "branches")
        self.assertEqual(
            [re.findall(r"[▌▎] +(\d) +(\w+)", "".join(lines)) for lines in lit], [[("1", "Make")], [("3", "See")], []]
        )

    def test_the_other_menus_have_no_numbers_and_one_can_be_searched(self):
        """They were everywhere, and only help in the menus that are used all the time."""
        entries = [item("a", "Version 1.2"), item("b", "Version 3.4"), back()]
        ui = self.session(assert_on_screen("▌ Version 1.2"), char("3"), assert_on_screen("▎ Version 3.4"), enter())
        self.assertEqual(ui.menu(entries), "b")

    def test_a_tab_for_each_section(self):
        """Only one section is in view, the numbers begin again in each one, and searching looks in all of them."""

        def not_there(terminal):
            self.assertIsNone(terminal.screen.find("Tag a version"))
            return []

        def tabs(*script):
            return self.session(*script).menu(git_like_entries(), tabs=True, numbers=True)

        first = assert_on_screen("1  Make a commit")
        self.assertEqual(tabs(first, key("right"), not_there, assert_on_screen("1  See branches"), enter()), "branches")
        self.assertEqual(tabs(key("left"), char("2"), enter()), "switch")
        self.assertEqual(tabs(key("tab"), key("tab"), first, enter()), "commit")
        self.assertEqual(tabs(on_text("Branches"), not_there, on_text("Switch branch")), "switch")
        self.assertEqual(tabs(*text("switch"), assert_on_screen("Switch branch   Branches"), enter()), "switch")

    def test_the_tabs_that_do_not_fit_are_gone_through_with_the_arrows(self):
        entries = [row for n in range(9) for row in (section(f"Section {n}"), item(str(n), f"Option {n}"))]
        ui = self.session(
            assert_on_screen("Section 0      ›    1/9"), on_text("›"), on_text("›"), on_text("‹"), on_text("Option 1")
        )
        self.assertEqual(ui.menu([*entries, back()], tabs=True), "1")

    def test_a_menu_opens_on_the_tab_of_what_was_used_last(self):
        ui = self.session(assert_on_screen("▌ 2  Switch branch"), esc())
        ui.menu(git_like_entries(), tabs=True, numbers=True, focus="switch")

    def test_the_tabs_do_not_move_what_is_around_them(self):
        entries = [section("One"), *(item(str(n), f"Option {n}") for n in range(6)), section("Two"), item("x", "Only")]
        places = []
        look = lambda t: places.append([t.screen.find(what) for what in ("Two", "Back", "Type")]) or []  # noqa: E731
        ui = self.session(look, key("right"), look, *text("only"), look, esc(), esc())
        ui.menu([*entries, back()], tabs=True)
        self.assertEqual(places[0], places[1])
        self.assertEqual(places[0][:2], places[2][:2])

    def test_the_buttons_under_the_options(self):
        """Down goes from the last option to them, and the sides go along them."""
        entries = [item("a", "One"), item("b", "Two"), item("+", "Add", foot=True), back()]
        self.assertEqual(self.session(key("down"), key("down"), enter()).menu(entries), "+")
        self.assertEqual(self.session(key("tab"), key("right"), enter()).menu(entries), "0")
        self.assertEqual(self.session(key("tab"), key("tab"), enter()).menu(entries), "a")
        self.assertEqual(self.session(key("up"), key("down"), enter()).menu(entries), "a")

    def test_what_is_only_found_by_searching(self):
        entries = [section("Usual"), item("a", "Usual one"), section("Rare", hidden=True)]
        entries += [item("rare", "Something rare", hidden=True), back()]
        not_there = lambda t: self.assertIsNone(t.screen.find("rare")) or []  # noqa: E731
        ui = self.session(not_there, *text("some"), assert_on_screen("Something rare   Rare"), enter())
        self.assertEqual(ui.menu(entries), "rare")

    def test_a_text_can_be_pasted_from_the_terminal(self):
        """Old: on Linux, where the terminal pastes by itself, the search of a menu did not get it."""
        ui = self.session(paste("branches"), assert_on_screen("See branches"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "branches")


class MenuScreenUnitTests(UITestCase):
    def test_visible_entries_keep_the_back_option(self):
        screen = MenuScreen(git_like_entries())
        screen.field.set("tag")
        keys = [e.key for e in screen.visible_entries() if e.selectable]
        self.assertEqual(keys, ["tag", "0"])
