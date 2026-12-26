"""The search bar that every menu has: typing a word filters the list."""

import re

from support import UITestCase, assert_on_screen, char, enter, esc, key, on_text, paste, text

from orbit.ui import style
from orbit.ui.menu_screen import Entry, MenuScreen, back, item, section


def git_like_entries():
    return [
        section("Versions"),
        item("1", "Make a commit"),
        item("2", "Tag a version"),
        section("Branches"),
        item("13", "See branches"),
        item("15", "Switch branch"),
        item("0", "Back to the main menu", foot=True),
    ]


class SearchTests(UITestCase):
    def test_typing_a_word_filters_and_enter_picks_the_first_match(self):
        ui = self.session(*text("branch"), assert_on_screen("See branches"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "13")

    def test_search_ignores_accents_and_case(self):
        ui = self.session(*text("VERSION"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "2")

    def test_arrows_move_inside_the_results(self):
        ui = self.session(*text("branch"), key("down"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "15")

    def test_sections_without_results_disappear(self):
        seen = []

        def look(terminal):
            seen.append(terminal.screen.text())
            return [esc(), esc()]

        ui = self.session(*text("commit"), look)
        self.assertEqual(ui.menu(git_like_entries()), "0")
        self.assertIn("Versions", seen[0])
        self.assertNotIn("Branches", seen[0])
        self.assertIn("Back to the main menu", seen[0])

    def test_few_results_of_a_long_menu_do_not_say_that_there_are_more(self):
        """Old: the blank rows under the results counted as options out of sight."""
        entries = [item(str(i), f"Option {i}") for i in range(1, 60)] + [item("0", "Back", foot=True)]
        seen = []
        ui = self.session(assert_on_screen("▼"), *text("option 37"), lambda t: seen.append(t.screen.text()), enter())
        self.assertEqual(ui.menu(entries), "37")
        self.assertNotIn("▼", seen[0])

    def test_no_results_shows_a_message_and_esc_clears(self):
        ui = self.session(
            *text("zzz"),
            assert_on_screen("No option"),
            enter(),
            assert_on_screen("No option"),
            esc(),
            char("1"),
            enter(),
        )
        self.assertEqual(ui.menu(git_like_entries()), "1")

    def test_numbers_still_choose_directly(self):
        ui = self.session(*text("15"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "15")

    def test_a_new_search_bar_is_one_line(self):
        # Any list of entries becomes a searchable menu with mouse, shortcuts and scroll in one call.
        entries = [item(str(i), f"Option {i}") for i in range(1, 40)] + [item("0", "Back")]
        ui = self.session(*text("option 37"), enter())
        self.assertEqual(ui.menu(entries), "37")

    def test_search_can_be_turned_off(self):
        ui = self.session(*text("abc"), char("2"), enter())
        self.assertEqual(ui.menu(git_like_entries(), search=False), "2")

    def test_search_text_box_has_selection_and_paste(self):
        self.clipboard.content = "branches"
        from support import ctrl

        ui = self.session(*text("xx"), ctrl("a"), ctrl("v"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "13")


class MenuKeyboardTests(UITestCase):
    def test_enter_on_first_and_escape_goes_back(self):
        ui = self.session(enter())
        self.assertEqual(ui.menu(git_like_entries()), "1")
        ui = self.session(esc())
        self.assertEqual(ui.menu(git_like_entries()), "0")

    def test_wrong_number_shows_the_usual_message(self):
        ui = self.session(*text("99"), enter(), assert_on_screen("There is no option"), char("2"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "2")

    def test_every_option_has_a_number_and_typing_it_lights_it_up(self):
        """Old: what was not a fixed option had a dot or a sign, and nothing said what a number was going to choose."""
        entries = [item("1", "First"), item("+", "Add one"), Entry(key="recent", label="The last"), back()]
        lit = []

        def look(terminal):
            lit.append([line for line in terminal.screen.lines() if "▌" in line])
            return []

        ui = self.session(look, char("3"), look, char("3"), look, key("backspace"), enter())
        self.assertEqual(ui.menu(entries), "recent")
        self.assertEqual(
            [re.findall(r"▌ +(\d) +(\w+)", "".join(lines)) for lines in lit], [[("1", "First")], [("3", "The")], []]
        )

    def test_what_is_used_less_is_seen_when_it_is_asked_for(self):
        def entries():
            rare = [section("Rare", more=True), item("rare", "Something rare", more=True)]
            return [section("Usual"), item("a", "Usual one"), *rare, back()]

        def not_there(terminal):
            self.assertIsNone(terminal.screen.find("Something rare"))
            return []

        header = [style.head("Here")]
        ui = self.session(not_there, char("2"), enter(), assert_on_screen("▌ 3  Something rare"), enter())
        self.assertEqual(ui.menu(entries(), header=header), "rare")
        ui = self.session(assert_on_screen("Something rare"), on_text("See less"), not_there, *text("rare"), enter())
        self.assertEqual(ui.menu(entries(), header=header), "rare")  # searching finds it all the same
        ui = self.session(not_there, char("3"), assert_on_screen("Something rare"), enter())
        self.assertEqual(ui.menu(entries(), header=[style.head("There")]), "rare")

    def test_a_text_can_be_pasted_from_the_terminal(self):
        """Old: on Linux, where the terminal pastes by itself, the search of a menu did not get it."""
        ui = self.session(paste("branches"), assert_on_screen("See branches"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "13")

    def test_plus_entry_is_chosen_by_typing_plus(self):
        entries = [item("1", "One"), item("+", "Add a name"), item("0", "Back")]
        ui = self.session(char("+"), enter())
        self.assertEqual(ui.menu(entries), "+")


class MenuScreenUnitTests(UITestCase):
    def test_visible_entries_keep_the_back_option(self):
        screen = MenuScreen(git_like_entries())
        screen.field.set("tag")
        keys = [e.key for e in screen.visible_entries() if e.selectable]
        self.assertEqual(keys, ["2", "0"])
