"""Shortcuts: Ctrl+K searches every action from anywhere, F1 or «?» show the help, and what was used last
appears first in the project's menu."""
import json
import unittest

from support import GIT, assert_on_screen, char, ctrl, enter, esc, key, on_text, text
from test_navigation import ProgramTestCase, pick
from menu.core import store


class SearchEverywhereTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def test_ctrl_k_lists_every_action_and_esc_goes_back(self):
        self.run_program(
            pick("1"), ctrl("k"), assert_on_screen("Buscar en todo"), assert_on_screen("Hacer commit"),
            assert_on_screen("Menú de Git"), esc(),
            assert_on_screen("Iniciar programa"), pick("0"), pick("5"))

    def test_typing_filters_and_first_esc_only_clears(self):
        self.run_program(
            pick("1"), ctrl("k"), *text("rama"), assert_on_screen("Cambiar de rama"),
            assert_on_screen("resultado(s)"), esc(),                  # clears what was typed...
            assert_on_screen("Borrar el repositorio"), esc(),         # ...and the next Esc goes back
            assert_on_screen("Iniciar programa"), pick("0"), pick("5"))

    def test_option_5_also_opens_the_search(self):
        self.run_program(pick("1"), pick("5"), assert_on_screen("Buscar en todo"), pick("0"),
                         assert_on_screen("Iniciar programa"), pick("0"), pick("5"))

    def test_the_search_runs_what_was_chosen(self):
        self.run_program(
            pick("1"), ctrl("k"), *text("iniciar programa"), enter(),
            assert_on_screen("todavía no tiene ningún entorno virtual"), enter(),
            on_text("Cancelar"), assert_on_screen("Iniciar programa"), pick("0"), pick("5"))


class RecentTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def test_used_actions_appear_first_and_run_with_one_click(self):
        self.run_program(
            pick("1"), assert_on_screen("Iniciar programa"),
            pick("1"), enter(), on_text("Cancelar"),                  # used once (and cancelled)
            assert_on_screen("Usado hace poco"),
            on_text("Iniciar programa"),                               # the first one is the recent one
            assert_on_screen("todavía no tiene ningún entorno virtual"), enter(), on_text("Cancelar"),
            pick("0"), pick("5"))
        recent = json.loads((store.data_folder() / "recientes.json").read_text(encoding="utf-8"))
        self.assertEqual(list(recent.values()), [["run:start"]])

    def test_recent_actions_are_kept_per_project_and_not_in_proyectos_json(self):
        self.run_program(pick("1"), pick("1"), enter(), on_text("Cancelar"), pick("0"), pick("5"))
        saved = json.loads((self.data / "proyectos.json").read_text(encoding="utf-8"))
        self.assertNotIn("recientes", saved["proyectos"][0])
        recent = json.loads((store.data_folder() / "recientes.json").read_text(encoding="utf-8"))
        self.assertEqual(list(recent), [str(self.folder)])


class HelpTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def test_f1_shows_the_keys_in_the_list_and_in_a_project(self):
        self.run_program(
            key("f1"), assert_on_screen("Ayuda"), assert_on_screen("Ctrl+K"), enter(),
            assert_on_screen("Tus proyectos"), pick("1"), key("f1"), assert_on_screen("Ctrl+V pega"), esc(),
            assert_on_screen("Iniciar programa"), pick("0"), pick("5"))

    def test_question_mark_shows_the_help_bar_keys(self):
        self.run_program(pick("1"), assert_on_screen("F1 ayuda"), char("?"), assert_on_screen("Ayuda"), enter(),
                         pick("0"), pick("5"))


@unittest.skipIf(GIT is None, "Git is not installed")
class GitShortcutTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        import subprocess
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.folder, check=True)
        self.add_project()

    def test_ctrl_k_works_inside_the_git_menu_too(self):
        self.run_program(
            pick("1"), assert_on_screen("rama main"), pick("3"), assert_on_screen("Hacer commit"),
            ctrl("k"), assert_on_screen("Buscar en todo"), esc(),
            assert_on_screen("Hacer commit"), pick("0"), pick("0"), pick("5"))


if __name__ == "__main__":
    unittest.main()
