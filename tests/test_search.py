"""The search bar that every menu has: typing a word filters the list."""

from support import UITestCase, assert_on_screen, char, enter, esc, key, text

from orbit.ui.menu_screen import MenuScreen, item, section


def git_like_entries():
    return [
        section("Versiones"),
        item("1", "Hacer commit"),
        item("2", "Taggear una versión"),
        section("Ramas"),
        item("13", "Ver ramas"),
        item("15", "Cambiar de rama"),
        item("0", "Volver al menú principal", keep=True),
    ]


class SearchTests(UITestCase):
    def test_typing_a_word_filters_and_enter_picks_the_first_match(self):
        ui = self.session(*text("rama"), assert_on_screen("Ver ramas"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "13")

    def test_search_ignores_accents_and_case(self):
        ui = self.session(*text("VERSION"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "2")

    def test_arrows_move_inside_the_results(self):
        ui = self.session(*text("rama"), key("down"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "15")

    def test_sections_without_results_disappear(self):
        seen = []

        def look(terminal):
            seen.append(terminal.screen.text())
            return [esc(), esc()]

        ui = self.session(*text("commit"), look)
        self.assertEqual(ui.menu(git_like_entries()), "0")
        self.assertIn("Versiones", seen[0])
        self.assertNotIn("Ramas", seen[0])
        self.assertIn("Volver al menú principal", seen[0])

    def test_few_results_of_a_long_menu_do_not_say_that_there_are_more(self):
        """Old: the blank rows under the results counted as options out of sight."""
        entries = [item(str(i), f"Opción {i}") for i in range(1, 60)] + [item("0", "Volver", keep=True)]
        seen = []
        ui = self.session(assert_on_screen("▼"), *text("opción 37"), lambda t: seen.append(t.screen.text()), enter())
        self.assertEqual(ui.menu(entries), "37")
        self.assertNotIn("▼", seen[0])

    def test_no_results_shows_a_message_and_esc_clears(self):
        ui = self.session(
            *text("zzz"),
            assert_on_screen("Ninguna opción"),
            enter(),
            assert_on_screen("Ninguna opción"),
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
        entries = [item(str(i), f"Opción {i}") for i in range(1, 40)] + [item("0", "Volver")]
        ui = self.session(*text("opción 37"), enter())
        self.assertEqual(ui.menu(entries), "37")

    def test_search_can_be_turned_off(self):
        ui = self.session(*text("abc"), char("2"), enter())
        self.assertEqual(ui.menu(git_like_entries(), search=False), "2")

    def test_search_text_box_has_selection_and_paste(self):
        self.clipboard.content = "ramas"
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
        ui = self.session(*text("99"), enter(), assert_on_screen("Opción no válida"), char("2"), enter())
        self.assertEqual(ui.menu(git_like_entries()), "2")

    def test_plus_entry_is_chosen_by_typing_plus(self):
        entries = [item("1", "Uno"), item("+", "Añadir un nombre"), item("0", "Volver")]
        ui = self.session(char("+"), enter())
        self.assertEqual(ui.menu(entries), "+")


class MenuScreenUnitTests(UITestCase):
    def test_visible_entries_keep_the_back_option(self):
        screen = MenuScreen(git_like_entries())
        screen.field.set("tag")
        keys = [e.key for e in screen.visible_entries() if e.selectable]
        self.assertEqual(keys, ["2", "0"])
