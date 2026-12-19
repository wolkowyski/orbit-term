"""Projects: saving them in proyectos.json (with backups), reading broken files, checks and settings."""
import json
import os
import shutil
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
        self._old = os.environ["ORBIT_MENU_CONFIG"]
        os.environ["ORBIT_MENU_CONFIG"] = str(self.folder / "proyectos.json")
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", self._old)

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
        os.environ["ORBIT_MENU_CONFIG"] = str(self.folder / "no_es_carpeta" / "x.json")
        (self.folder / "no_es_carpeta").write_text("archivo")
        try:
            with self.assertRaises(OSError):
                P.current.set("editor", "notepad")
            self.assertEqual(P.current.editor, "code")
        finally:
            os.environ["ORBIT_MENU_CONFIG"] = str(Path(os.environ["HOME"]) / "data" / "proyectos.json")


class NewNameTests(unittest.TestCase):
    """The menu used to be called Pykito Menu: what was set up with that name keeps working."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="nombre nuevo "))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_old_environment_variables_still_work(self):
        from menu.constants import env
        os.environ["PYKITO_PRUEBA"] = "viejo"
        self.addCleanup(os.environ.pop, "PYKITO_PRUEBA", None)
        self.assertEqual(env("PRUEBA"), "viejo")
        os.environ["ORBIT_PRUEBA"] = "nuevo"
        self.addCleanup(os.environ.pop, "ORBIT_PRUEBA", None)
        self.assertEqual(env("PRUEBA"), "nuevo")

    def test_the_old_data_folder_is_copied_once_and_kept(self):
        old, new = self.folder / "PykitoMenu", self.folder / "Orbit"
        old.mkdir()
        (old / "proyectos.json").write_text('{"version": 1, "proyectos": []}', encoding="utf-8")
        store.bring_old_data(old, new)
        self.assertTrue((new / "proyectos.json").is_file())
        self.assertTrue((old / "proyectos.json").is_file())
        (new / "proyectos.json").write_text("cambiado", encoding="utf-8")
        store.bring_old_data(old, new)
        self.assertEqual((new / "proyectos.json").read_text(encoding="utf-8"), "cambiado")

    def test_a_gitignore_written_with_the_old_name_is_not_marked_twice(self):
        from menu.git.repo import ensure_gitignore
        (self.folder / ".gitignore").write_text("# Entornos virtuales (Pykito Menu)\n/.venv/\n", encoding="utf-8")
        added, warning = ensure_gitignore(self.folder, [{"nombre": "Otro", "carpeta": ".venv2", "binding": ""}])
        text = (self.folder / ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(added, [".venv2"])
        self.assertEqual(text.count("# Entornos virtuales"), 1)


class DefaultProgramTests(unittest.TestCase):
    """Without the editor of the settings, files open with the system's own program on every system."""

    def test_linux_and_macos_use_their_own_opener(self):
        from unittest import mock
        from menu.project import version_notes as N
        with mock.patch.object(N.os, "name", "posix"), mock.patch.object(N.sys, "platform", "linux"), \
                mock.patch.object(N.shutil, "which", return_value="/usr/bin/xdg-open"), \
                mock.patch.object(N.subprocess, "Popen") as popen:
            N.open_with_default_program("notas.md")
        self.assertEqual(popen.call_args[0][0], ["xdg-open", "notas.md"])
        with mock.patch.object(N.os, "name", "posix"), mock.patch.object(N.sys, "platform", "darwin"), \
                mock.patch.object(N.shutil, "which", return_value="/usr/bin/open"), \
                mock.patch.object(N.subprocess, "Popen") as popen:
            N.open_with_default_program("notas.md")
        self.assertEqual(popen.call_args[0][0], ["open", "notas.md"])

    def test_without_an_opener_it_says_why(self):
        from unittest import mock
        from menu.project import version_notes as N
        with mock.patch.object(N.os, "name", "posix"), mock.patch.object(N.sys, "platform", "linux"), \
                mock.patch.object(N.shutil, "which", return_value=None):
            with self.assertRaises(OSError):
                N.open_with_default_program("notas.md")
