"""Projects: saving them in proyectos.json (with backups), reading broken files, checks and settings."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from support import UITestCase, enter, esc, text, char, ctrl, assert_on_screen
from menu.core import project as P
from menu.core import store
from menu.core import validators as V
from menu.project.settings_menu import SettingsScreen, settings_of


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="config "))
        self._old = os.environ["PYKITO_MENU_CONFIG"]
        os.environ["PYKITO_MENU_CONFIG"] = str(self.folder / "proyectos.json")
        self.addCleanup(os.environ.__setitem__, "PYKITO_MENU_CONFIG", self._old)

    def test_save_and_load_keep_the_same_format(self):
        project = store.new_project("Mi Proyecto", self.folder)
        store.save([project])
        data = json.loads((self.folder / "proyectos.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["proyectos"][0]["nombre"], "Mi Proyecto")
        self.assertEqual(data["proyectos"][0]["variable_qt"], "MIPROYECTO_QT")
        loaded, warning = store.load()
        self.assertEqual((loaded, warning), ([project], ""))

    def test_old_files_with_missing_values_get_defaults(self):
        (self.folder / "proyectos.json").write_text(
            json.dumps([{"nombre": "Viejo", "carpeta": "/x", "colores": "raro", "entornos": [{"nombre": "A"}]}]),
            encoding="utf-8")
        loaded, _ = store.load()
        self.assertEqual(loaded[0]["tests"], "tools/tests")
        self.assertTrue(loaded[0]["colores"])
        self.assertEqual(loaded[0]["entornos"], [])

    def test_damaged_file_is_moved_aside(self):
        (self.folder / "proyectos.json").write_text("{roto", encoding="utf-8")
        loaded, warning = store.load()
        self.assertEqual(loaded, [])
        self.assertIn("dañado", warning)
        self.assertTrue(list((self.folder / "backups").glob("danado_*.json")))

    def test_backups_are_made_and_limited(self):
        for i in range(store.C.MAX_BACKUPS + 5):
            store.save([store.new_project(f"P{i}", self.folder)])
        copies = list((self.folder / "backups").glob("proyectos_*.json"))
        self.assertEqual(len(copies), store.C.MAX_BACKUPS)

    def test_qt_variable_names(self):
        self.assertEqual(store.qt_variable_for("Simple Worship"), "SIMPLEWORSHIP_QT")
        self.assertEqual(store.qt_variable_for("¿?"), "PYKITO_QT")


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        P.projects = [store.new_project("Existente", "/tmp")]

    def tearDown(self):
        P.projects = []

    def test_project_name(self):
        self.assertEqual(V.project_name("  Nuevo "), "Nuevo")
        with self.assertRaises(ValueError):
            V.project_name("a/b")
        with self.assertRaises(ValueError):
            V.project_name("existente")

    def test_paths_with_spaces_and_quotes(self):
        folder = tempfile.mkdtemp(prefix="carpeta con espacios ")
        self.assertEqual(V.plain_existing_folder(f'"{folder}"'), os.path.abspath(folder))
        self.assertEqual(V.tests_folder("tools\\tests", base=folder), "tools/tests")
        with self.assertRaises(ValueError):
            V.tests_folder("..", base=folder)
        with self.assertRaises(ValueError):
            V.project_file(folder, base=folder)
        self.assertEqual(V.project_file("-", base=folder), "")

    def test_versions_and_names(self):
        self.assertEqual(V.version_number("0.2.1-dev"), "0.2.1-dev")
        with self.assertRaises(ValueError):
            V.version_number("1.0")
        self.assertEqual(V.python_version("3.13"), "3.13")
        with self.assertRaises(ValueError):
            V.environment_folder_name(".venv", used=[".VENV"])
        self.assertEqual(V.identifier("APP_VERSION"), "APP_VERSION")


class SettingsScreenTests(UITestCase):
    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(prefix="proyecto "))
        data = store.new_project("Ajustable", self.folder)
        P.projects = [data]
        P.activate(data)
        self.addCleanup(P.deactivate)

    def test_text_value_is_typed_in_its_row_and_saved(self):
        ui = self.session(char("1"), enter(), assert_on_screen("Enter guarda, Esc cancela"), ctrl("a"),
                          *text("docs/version.txt"), enter(), esc())
        ui.run(SettingsScreen(settings_of(["version_variable", "version_file"]), "Volver"))
        self.assertEqual(P.current.version_file, "docs/version.txt")

    def test_invalid_value_shows_message_and_keeps_editing(self):
        ui = self.session(enter(), ctrl("a"), *text("1abc"), enter(), assert_on_screen("nombre de variable"), esc(),
                          esc())
        ui.run(SettingsScreen(settings_of(["version_variable"]), "Volver"))
        self.assertEqual(P.current.version_variable, "APP_VERSION")

    def test_yes_no_switches_with_one_click(self):
        from support import on_text
        ui = self.session(on_text("Usar colores"), esc())
        ui.run(SettingsScreen(settings_of(["use_colors"]), "Volver"))
        self.assertFalse(P.current.use_colors)

    def test_help_of_the_highlighted_setting_is_shown(self):
        ui = self.session(assert_on_screen("Donde se guardan los zips"), esc())
        ui.run(SettingsScreen(settings_of(["releases"]), "Volver"))

    def test_lists_open_their_own_screen(self):
        ui = self.session(enter())
        self.assertEqual(ui.run(SettingsScreen(settings_of(["excluded"]), "Volver")), "1")

    def test_failed_save_leaves_the_value_as_it_was(self):
        os.environ["PYKITO_MENU_CONFIG"] = str(self.folder / "no_es_carpeta" / "x.json")
        (self.folder / "no_es_carpeta").write_text("archivo")
        try:
            with self.assertRaises(OSError):
                P.current.set("editor", "notepad")
            self.assertEqual(P.current.editor, "code")
        finally:
            os.environ["PYKITO_MENU_CONFIG"] = str(Path(os.environ["HOME"]) / "data" / "proyectos.json")
