"""Projects: saving them in projects.json (with backups), reading broken files, checks and settings."""

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import support
from support import UITestCase, assert_on_screen, char, ctrl, enter, esc, key, on_text, text

from orbit import constants as C
from orbit import system
from orbit.core import notes, preferences, recents, store, test_results, trash
from orbit.core import project as P
from orbit.core import validators as V
from orbit.project import open_with, settings_menu, version


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="config "))
        self._old = os.environ["ORBIT_MENU_CONFIG"]
        os.environ["ORBIT_MENU_CONFIG"] = str(self.folder / "projects.json")
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", self._old)

    def test_save_and_load_keep_the_same_format(self):
        project = store.new_project("My Project", self.folder)
        store.save([project])
        data = json.loads((self.folder / "projects.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 2)
        self.assertEqual(data["projects"][0]["name"], "My Project")
        self.assertEqual(data["projects"][0]["qt_variable"], "MYPROJECT_QT")
        loaded, warning = store.load()
        self.assertEqual((loaded, warning), ([project], ""))

    def test_old_files_with_missing_values_get_defaults(self):
        (self.folder / "projects.json").write_text(
            json.dumps([{"name": "Old", "folder": "/x", "use_colors": "odd", "environments": [{"name": "A"}]}]),
            encoding="utf-8",
        )
        loaded, _ = store.load()
        self.assertEqual((loaded[0]["tests"], loaded[0]["commands"]), ("", []))
        self.assertTrue(loaded[0]["use_colors"])
        self.assertEqual(loaded[0]["environments"], [])

    def test_the_data_of_an_earlier_version_is_brought_with_its_new_names(self):
        """Before 2.3 the files and their keys were in Spanish. Nothing of what they said can be lost."""

        def old(name, data):
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_text(json.dumps(data), encoding="utf-8")

        here = str(self.folder)
        command = {"nombre": "web", "comando": "npm start", "carpeta": "front"}
        environment = {"nombre": "main", "carpeta": ".venv", "binding": ""}
        project = {"nombre": "Demo", "carpeta": here, "favorito": True, "inicio": "make", "editor": "vim"}
        old(
            "proyectos.json",
            {"version": 1, "proyectos": [{**project, "comandos": [command], "entornos": [environment]}]},
        )
        old("ajustes.json", {"tema": "bosque", "idioma": "en", "logo_animado": False})
        old("pendientes.json", {here: [{"texto": "buy bread", "hecho": True, "cuando": 5}]})
        old("pruebas.json", {here: {"ok": False, "cuando": 7, "historial": [True, False], "fallaron": ["a"]}})
        old("abiertos.json", {here: 9})
        old("recientes.json", {here: ["git:commit"]})
        old("backups/proyectos_2026-01-01_10-00-00.json", {"version": 1, "proyectos": [project]})
        entry = {
            "proyecto": here,
            "tipo": "archivos",
            "cuando": time.time(),
            "archivos": ["a.txt"],
            "rama": "",
            "ref": "",
        }
        old("papelera/one/papelera.json", entry)
        (self.folder / "papelera/one/archivos").mkdir()
        (self.folder / "papelera/one/archivos/a.txt").write_text("mine", encoding="utf-8")

        [found], warning = store.load()
        self.assertEqual(
            (found["name"], found["favorite"], found["start"], found["editor"]), ("Demo", True, "make", "vim")
        )
        self.assertEqual(found["commands"], [{"name": "web", "command": "npm start", "folder": "front"}])
        self.assertEqual((found["environments"][0]["folder"], warning), (".venv", ""))
        values = preferences.load()
        self.addCleanup(preferences.load)
        self.assertEqual((values["theme"], values["language"], values["moving_logo"]), ("forest", "en", False))
        self.assertEqual(notes.all_of(here), [{"text": "buy bread", "done": True, "when": 5}])
        self.assertEqual((test_results.last(here), test_results.history(here)), ((False, 7), [True, False]))
        self.assertEqual((test_results.failed(here), recents.get(here)), (["a"], ["git:commit"]))
        self.assertEqual(recents.last_opened(), {here: 9})
        [kept] = trash.entries(here)
        self.assertEqual(
            (kept.kind, trash.stored_path(kept, "a.txt").read_text(encoding="utf-8")), (trash.FILES, "mine")
        )
        self.assertEqual(len(list((self.folder / "backups").glob("projects_*.json"))), 1)
        self.assertTrue((self.folder / "proyectos.json").exists())  # an earlier version still opens

    def test_what_is_there_is_never_replaced_by_older_data(self):
        (self.folder / "projects.json").write_text('{"version": 2, "projects": []}', encoding="utf-8")
        (self.folder / "proyectos.json").write_text('[{"nombre": "Old", "carpeta": "/x"}]', encoding="utf-8")
        self.assertEqual(store.load(), ([], ""))

    def test_the_theme_that_early_versions_wrote_by_themselves_was_not_chosen(self):
        (self.folder / "ajustes.json").write_text('{"tema": "clasico"}', encoding="utf-8")
        self.addCleanup(preferences.load)
        self.assertEqual(preferences.load()["theme"], "")

    def test_damaged_file_is_moved_aside(self):
        (self.folder / "projects.json").write_text("{broken", encoding="utf-8")
        loaded, warning = store.load()
        self.assertEqual(loaded, [])
        self.assertIn("damaged", warning)
        self.assertTrue(list((self.folder / "backups").glob("damaged_*.json")))

    def test_a_file_saved_with_notepad_or_in_another_alphabet(self):
        """Old: the mark that Notepad adds made the list look damaged, and another alphabet closed the program."""
        text = json.dumps({"version": 1, "projects": [store.new_project("Ñandú", "/x")]}, ensure_ascii=False)
        (self.folder / "projects.json").write_bytes(text.encode("utf-8-sig"))
        self.assertEqual([p["name"] for p in store.load()[0]], ["Ñandú"])
        (self.folder / "projects.json").write_bytes(text.encode("latin-1"))
        self.assertIn("damaged", store.load()[1])

    def test_backups_are_made_and_limited(self):
        for i in range(C.MAX_BACKUPS + 5):
            store.save([store.new_project(f"P{i}", self.folder)])
        copies = list((self.folder / "backups").glob("projects_*.json"))
        self.assertEqual(len(copies), C.MAX_BACKUPS)

    def test_qt_variable_names(self):
        self.assertEqual(store.qt_variable_for("Simple Worship"), "SIMPLEWORSHIP_QT")
        self.assertEqual(store.qt_variable_for("¿?"), "PYKITO_QT")


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        P.projects = [store.new_project("Existing", "/tmp")]

    def tearDown(self):
        P.projects = []

    def test_project_name(self):
        self.assertEqual(V.project_name("  New "), "New")
        with self.assertRaises(ValueError):
            V.project_name("a/b")
        with self.assertRaises(ValueError):
            V.project_name("existing")

    def test_paths_with_spaces_and_quotes(self):
        folder = tempfile.mkdtemp(prefix="folder with spaces ")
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
        with self.assertRaises(ValueError):
            V.environment_folder_name(".venv", used=[".VENV"])
        self.assertEqual(V.identifier("APP_VERSION"), "APP_VERSION")


class SettingsTests(UITestCase):
    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(prefix="project "))
        self.addCleanup(shutil.rmtree, self.folder, True)
        (self.folder / "package.json").write_text('{"scripts": {"dev": "vite", "test": "vitest"}}', encoding="utf-8")
        P.projects = [store.new_project("Ajustable", self.folder)]
        P.activate(P.projects[0])
        self.addCleanup(P.deactivate)

    def test_text_value_is_typed_in_its_row_and_saved(self):
        self.install(
            enter(),
            assert_on_screen("Save (Enter)"),
            assert_on_screen("Where the version is written"),  # what it is for stays while it is typed
            ctrl("a"),
            *text("docs/version.txt"),
            enter(),
            assert_on_screen("docs/version.txt"),
            enter(),
            ctrl("a"),
            char("-"),
            enter(),
            assert_on_screen("automatic"),
            esc(),
        )
        settings_menu.settings_menu("settings.group_version")
        self.assertEqual(P.current.version_file, "")

    def test_an_invalid_value_says_why_and_can_be_corrected(self):
        self.install(
            key("down"),
            enter(),
            *text("1abc"),
            enter(),
            assert_on_screen("variable name"),
            ctrl("a"),
            *text("VERSION"),
            enter(),
            esc(),
        )
        settings_menu.settings_menu("settings.group_version")
        self.assertEqual(P.current.version_variable, "VERSION")

    def test_every_setting_is_one_step_away(self):
        """They were two menus away: first the topic and then the setting."""
        self.install(
            assert_on_screen("Name"), key("right"), assert_on_screen("Version file"), *text("colors"), enter(), esc()
        )
        settings_menu.settings_menu()
        self.assertFalse(P.current.use_colors)

    def test_yes_no_switches_with_one_click(self):
        self.install(on_text("Use colors"), esc())
        settings_menu.settings_menu("settings.group_editor")
        self.assertFalse(P.current.use_colors)

    def test_the_command_to_start_can_be_found_chosen_or_typed(self):
        choose = lambda *keys: (self.install(*keys), settings_menu.choose_command("start", "start"))  # noqa: E731
        choose(assert_on_screen("npm run dev"), char("3"), enter())
        self.assertEqual(P.current.start, "npm run test")
        choose(on_text("Type a command"), ctrl("a"), *text("git run"), enter())
        self.assertEqual(P.current.start, "git run")
        choose(char("1"), enter())
        self.assertEqual(P.current.start, "")

    def test_what_is_left_out_is_kept_as_git_writes_it(self):
        """Old: «docs\\notes.md» was saved with the backslash and did not leave anything out."""
        self.install(
            on_text("Add a file"),
            *text(str(self.folder / "docs" / "notes.md")),
            enter(),
            assert_on_screen("docs/notes.md"),
            on_text("Add a file"),
            *text("../outside"),
            enter(),
            assert_on_screen("inside the project"),
            enter(),
            esc(),
        )
        settings_menu.edit_excluded()
        self.assertEqual(P.current.excluded, ["docs/notes.md"])

    def test_failed_save_leaves_the_value_as_it_was(self):
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", os.environ["ORBIT_MENU_CONFIG"])
        os.environ["ORBIT_MENU_CONFIG"] = str(self.folder / "package.json" / "x.json")
        with self.assertRaises(OSError):
            P.current.set("editor", "notepad")
        self.assertEqual(P.current.editor, "code")


class VersionTests(unittest.TestCase):
    def test_found_where_each_technology_writes_it_and_changed_only_there(self):
        for name, content in (
            ("pyproject.toml", '[project]\nversion = "1.2.3"\ndeps = ["a==9"]\n'),
            ("package.json", '{\n  "version": "1.2.3",\n  "x": "9.9.9"\n}\n'),
            ("Cargo.toml", '[package]\nname = "a"\nversion = "1.2.3"\n[dependencies.b]\nversion = "9"\n'),
            ("pubspec.yaml", "name: a\nversion: 1.2.3\n"),
            ("VERSION", "1.2.3\n"),
            ("app/__init__.py", '__version__ = "1.2.3"\r\n'),
        ):
            folder = Path(tempfile.mkdtemp(prefix="version "))
            self.addCleanup(shutil.rmtree, folder, True)
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).write_bytes(content.encode())
            place = version.find(store.new_project("x", folder))
            self.assertEqual(place[1], "1.2.3", name)
            version.write(place, "2.0.0")
            self.assertEqual((folder / name).read_bytes().decode(), content.replace("1.2.3", "2.0.0"))

    def test_a_file_in_an_old_alphabet_does_not_close_orbit(self):
        """Old: opening a project whose version file was not UTF-8 ended the program."""
        folder = Path(tempfile.mkdtemp(prefix="latin "))
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "v.py").write_bytes('# versi\xf3n\nAPP = "3.1"\n'.encode("latin-1"))
        self.assertEqual(
            version.read(store.new_project("x", folder, version_file="v.py", version_variable="APP")), "3.1"
        )

    def test_the_next_ones(self):
        self.assertEqual([v for _, v in version.next_versions("v1.4.2-dev")], ["1.4.3", "1.5.0", "2.0.0"])
        self.assertEqual([v for _, v in version.next_versions(None)], ["0.1.0", "1.0.0"])


class NewNameTests(unittest.TestCase):
    """The menu used to be called Pykito Menu: what was set up with that name keeps working."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="new name "))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_old_environment_variables_still_work(self):
        from orbit.constants import env

        os.environ["PYKITO_TRIAL"] = "old"
        self.addCleanup(os.environ.pop, "PYKITO_TRIAL", None)
        self.assertEqual(env("TRIAL"), "old")
        os.environ["ORBIT_TRIAL"] = "new"
        self.addCleanup(os.environ.pop, "ORBIT_TRIAL", None)
        self.assertEqual(env("TRIAL"), "new")

    def test_the_old_data_folder_is_copied_once_and_kept(self):
        old, new = self.folder / "PykitoMenu", self.folder / "Orbit"
        old.mkdir()
        (old / "projects.json").write_text('{"version": 1, "projects": []}', encoding="utf-8")
        store.bring_old_data(old, new)
        self.assertTrue((new / "projects.json").is_file())
        self.assertTrue((old / "projects.json").is_file())
        (new / "projects.json").write_text("changed", encoding="utf-8")
        store.bring_old_data(old, new)
        self.assertEqual((new / "projects.json").read_text(encoding="utf-8"), "changed")

    def test_a_gitignore_written_with_the_old_name_is_not_marked_twice(self):
        from orbit.git.repo import ensure_gitignore

        (self.folder / ".gitignore").write_text("# Entornos virtuales (Pykito Menu)\n/.venv/\n", encoding="utf-8")
        added, warning = ensure_gitignore(self.folder, [{"name": "Other", "folder": ".venv2", "binding": ""}])
        text = (self.folder / ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(added, [".venv2", "__pycache__/", "*.py[cod]"])
        self.assertEqual((text.count("# Entornos virtuales"), text.count("# Virtual")), (1, 0))


class OpeningTests(unittest.TestCase):
    def open(self, platform, editor, installed, line=None):
        """The command that opening a file would start."""
        started = []
        with (
            mock.patch.object(system.os, "name", "posix"),
            mock.patch.object(system.sys, "platform", platform),
            mock.patch.object(system.shutil, "which", lambda name: f"/bin/{name}" if name in installed else None),
            mock.patch.dict(system.os.environ, {"VISUAL": "", "EDITOR": ""}),
            mock.patch.object(system, "start_quietly", lambda command, *_: started.append(command)),
            mock.patch.object(system, "open_with_default_program", support.open_with_default_program),
        ):
            system.edit("notes.md", line, editor)
        return started[0]

    def test_the_editor_the_line_and_the_program_of_the_system(self):
        self.assertEqual(self.open("linux", "code", ["code"], 7), ["/bin/code", "-g", "notes.md:7"])
        self.assertEqual(self.open("linux", "gedit", ["gedit"], 7), ["/bin/gedit", "notes.md"])
        self.assertEqual(self.open("linux", "code", ["xdg-open"]), ["xdg-open", "notes.md"])
        self.assertEqual(self.open("darwin", "code", ["open"]), ["open", "notes.md"])
        with self.assertRaises(OSError):
            self.open("linux", "code", [])

    def test_the_web_page_of_a_repository(self):
        for remote in (
            "https://github.com/ana/app.git",
            "git@github.com:ana/app.git",
            "ssh://git@github.com:22/ana/app",
            "https://ana:clave@github.com/ana/app",
        ):
            self.assertEqual(open_with.web_address(remote), "https://github.com/ana/app")
        self.assertEqual(open_with.web_address("C:/folder/server"), "")


if __name__ == "__main__":
    unittest.main()
