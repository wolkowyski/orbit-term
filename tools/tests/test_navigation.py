"""Moving around the whole program, as a person would: first project, the list, a project's menu, settings,
removing a project, a moved folder, the menu's own settings and Herramientas. Each test runs the real program
on a fake terminal with its own temporary list of projects."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from support import (FakeTerminal, ScriptExhausted, UITestCase, assert_on_screen,char, ctrl, enter, esc,
                     on_text, text)
from menu import app
from menu.core import project as P
from menu.core import store


def pick(number):
    """Types an option's number and Enter, as on the original menu."""
    return [char(number), enter()]


class ProgramTestCase(UITestCase):
    def setUp(self):
        super().setUp()
        self.data = Path(tempfile.mkdtemp(prefix="datos pykito "))
        self.addCleanup(shutil.rmtree, self.data, True)
        old = os.environ["PYKITO_MENU_CONFIG"]
        os.environ["PYKITO_MENU_CONFIG"] = str(self.data / "proyectos.json")
        self.addCleanup(os.environ.__setitem__, "PYKITO_MENU_CONFIG", old)
        self.folder = Path(tempfile.mkdtemp(prefix="mi proyecto "))
        self.addCleanup(shutil.rmtree, self.folder, True)
        P.projects = []
        self.addCleanup(setattr, P, "projects", [])

    def add_project(self, name="Demo", folder=None):
        store.save([store.new_project(name, folder or self.folder)])

    def saved(self):
        return json.loads((self.data / "proyectos.json").read_text(encoding="utf-8"))["proyectos"]

    def run_program(self, *script):
        """Runs the program until the script ends with «Salir del programa» (or fails if it never gets there)."""
        self.terminal = FakeTerminal(script)
        try:
            app.main(terminal_factory=lambda: self.terminal)
        except ScriptExhausted as error:
            self.fail(f"the program did not finish where expected: {error}")
        return self.terminal


class FirstRunTests(ProgramTestCase):
    def test_first_project_is_added_step_by_step(self):
        terminal = self.run_program(
            assert_on_screen("Bienvenido a Pykito Menu"), *text("Demo"), enter(),
            assert_on_screen("¿En qué carpeta está el proyecto?"), ctrl("a"), *text(str(self.folder)), enter(),
            on_text("Saltar       Atr"),                          # releases: later
            assert_on_screen("tools/tests"), enter(),               # tests: the default
            assert_on_screen("terminal aparte"), enter(),           # «No»
            on_text("No crear venv"),
            assert_on_screen("Tus proyectos"), assert_on_screen("1. Demo"),
            on_text("Salir del programa"))
        saved = self.saved()
        self.assertEqual([p["nombre"] for p in saved], ["Demo"])
        self.assertEqual(saved[0]["carpeta"], str(self.folder))
        self.assertEqual(terminal.log, ["start", "stop"])

    def test_exit_on_the_first_question(self):
        self.run_program(assert_on_screen("Bienvenido"), on_text("Salir"))
        self.assertFalse((self.data / "proyectos.json").exists())


class ListAndProjectTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def test_open_a_project_its_settings_and_go_back(self):
        terminal = self.run_program(
            on_text("1. Demo"), assert_on_screen("Iniciar programa"), assert_on_screen("Abrir menú Git"),
            *pick("4"), assert_on_screen("Ajustes"), esc(),
            assert_on_screen("Iniciar programa"), *pick("0"),
            assert_on_screen("Tus proyectos"), *pick("5"))
        self.assertEqual(terminal.log, ["start", "stop"])

    def test_the_list_works_with_keys_only(self):
        self.run_program(enter(), assert_on_screen("Iniciar programa"), esc(), assert_on_screen("Tus proyectos"),
                         *pick("5"))

    def test_remove_a_project_keeps_its_files(self):
        (self.folder / "archivo.txt").write_text("hola", encoding="utf-8")
        self.run_program(on_text("Quitar proyecto"), assert_on_screen("Modo quitar"), on_text("1. Demo"),
                         assert_on_screen("¿Quitar «Demo» de la lista?"), on_text("Sí"),
                         assert_on_screen("Bienvenido"), on_text("Salir"))
        self.assertEqual(self.saved(), [])
        self.assertTrue((self.folder / "archivo.txt").is_file())

    def test_remove_can_be_cancelled(self):
        self.run_program(on_text("Quitar proyecto"), on_text("1. Demo"), on_text("No"),
                         assert_on_screen("1. Demo"), *pick("5"))
        self.assertEqual(len(self.saved()), 1)

    def test_app_settings_and_tools_open_and_come_back(self):
        self.run_program(*pick("4"), assert_on_screen("Ajustes de Pykito Menu"), assert_on_screen("carpeta de datos"),
                         *pick("0"), *pick("3"), assert_on_screen("Correr todos los tests"),
                         assert_on_screen("Cómo correrlos desde la terminal"), *pick("0"),
                         assert_on_screen("Tus proyectos"), *pick("5"))

    def test_tools_shows_how_to_run_the_tests_from_a_terminal(self):
        self.run_program(*pick("3"), *pick("4"), assert_on_screen("python tools/tests/run_tests.py --group git"),
                         enter(), assert_on_screen("Correr todos los tests"), *pick("0"), *pick("5"))


class MovedFolderTests(ProgramTestCase):
    def test_a_moved_folder_is_asked_again_and_saved(self):
        self.add_project(folder=self.folder / "ya no existe")
        self.run_program(on_text("1. Demo"), assert_on_screen("No encuentro la carpeta de «Demo»"),
                         *text(str(self.folder)), enter(), assert_on_screen("Iniciar programa"), *pick("0"), *pick("5"))
        self.assertEqual(self.saved()[0]["carpeta"], str(self.folder))

    def test_cancel_goes_back_to_the_list(self):
        self.add_project(folder=self.folder / "ya no existe")
        self.run_program(on_text("1. Demo"), esc(), assert_on_screen("Tus proyectos"), *pick("5"))
        self.assertTrue(self.saved()[0]["carpeta"].endswith("ya no existe"))


class PlainTextTests(ProgramTestCase):
    """Without a real console (a pipe, an editor's output panel) the menu still works with typed answers."""

    def test_plain_list_and_project_menu(self):
        self.add_project()
        answers = iter(["1", "0", "5"])
        printed = []
        from menu.ui.session import Session
        from menu import ui
        previous = ui.current()
        self.addCleanup(ui.use, previous)
        session = Session(None, input_function=lambda prompt="": printed.append(prompt) or next(answers),
                          output=lambda *parts, **_: printed.append(" ".join(map(str, parts))))
        ui.use(session)
        app.main_loop()
        joined = "\n".join(str(p) for p in printed)
        self.assertIn("Demo", joined)
        self.assertIn("Iniciar programa", joined)


if __name__ == "__main__":
    unittest.main()
