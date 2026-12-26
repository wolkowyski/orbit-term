"""The list of projects and moving around the whole program: adding, opening, searching, moved folders, Ctrl+K."""

import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from support import (
    GIT,
    LEAVE,
    ProgramTestCase,
    TempRepo,
    assert_on_screen,
    char,
    ctrl,
    enter,
    esc,
    key,
    on_text,
    text,
    wait_for,
    wheel,
)

from orbit import actions, app, catalog, home, ui
from orbit.core import notes as saved_notes
from orbit.core import project as P
from orbit.core import recents, store, test_results, trash
from orbit.ui.session import Session
from orbit.ui.text import width


class FirstTimeTests(ProgramTestCase):
    def test_the_empty_list_says_how_to_begin(self):
        self.run_program(assert_on_screen("Aquí van a estar todos tus proyectos"), LEAVE)
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_adding_a_project_only_asks_for_its_folder(self):
        (self.folder / "Cargo.toml").write_text("[package]\nname='x'\n", encoding="utf-8")
        self.run_program(
            on_text("Agregar"),
            ctrl("a"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("Está hecho con Rust"),
            enter(),
            wait_for("Rust"),
            LEAVE,
        )
        [project] = self.saved()
        self.assertEqual((project["nombre"], project["carpeta"]), (self.folder.name, str(self.folder)))

    def test_every_project_of_a_folder_at_once(self):
        for name, files in (
            ("api", ["go.mod"]),
            ("web", ["package.json", "node_modules/x/package.json"]),
            ("viejos/juego", ["Makefile"]),
            ("fotos", ["a.png"]),
            ("ya", ["Cargo.toml"]),
        ):
            for file in files:
                (self.folder / name / file).parent.mkdir(parents=True, exist_ok=True)
                (self.folder / name / file).write_text("{}", encoding="utf-8")
        self.add_project("Otro nombre", self.folder / "ya")
        self.run_program(
            on_text("Buscar en una carpeta"),
            ctrl("a"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("Agregar 3 proyectos"),
            assert_on_screen("api"),
            assert_on_screen("juego"),
            key("down"),
            key("down"),
            char(" "),
            assert_on_screen("Agregar 2 proyectos"),
            enter(),
            assert_on_screen("Agregué 2 proyectos."),
            enter(),
            LEAVE,
        )
        self.assertEqual([p["nombre"] for p in self.saved()], ["Otro nombre", "api", "juego"])

    def test_two_folders_with_the_same_name(self):
        for parent in ("a", "b"):
            (self.folder / parent / "app").mkdir(parents=True)
            (self.folder / parent / "app" / "go.mod").write_text("", encoding="utf-8")
        self.run_program(
            on_text("Buscar en una carpeta"), ctrl("a"), *text(str(self.folder)), enter(), enter(), enter(), LEAVE
        )
        self.assertEqual([p["nombre"] for p in self.saved()], ["app", "app 2"])


class ListTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.other = Path(tempfile.mkdtemp(prefix="otro "))
        self.addCleanup(shutil.rmtree, self.other, True)
        (self.other / "package.json").write_text("{}", encoding="utf-8")
        self.add_project("Demo")
        self.add_project("Zeta", self.other)

    def test_open_a_project_and_come_back(self):
        self.run_program(
            on_text("Demo"),
            assert_on_screen("Iniciar"),
            assert_on_screen("Ajustes"),
            esc(),
            assert_on_screen("2 proyectos"),
            char("2"),
            enter(),
            assert_on_screen("Iniciar"),
            esc(),
            LEAVE,
        )
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_typing_filters_by_name_and_by_technology(self):
        self.run_program(
            wait_for("Node.js"),
            *text("node"),
            enter(),
            assert_on_screen("Zeta"),
            esc(),
            *text("dem"),
            enter(),
            assert_on_screen("Demo"),
            esc(),
            LEAVE,
        )

    def test_no_results_and_a_number_that_is_not_there(self):
        self.run_program(
            *text("xyz"),
            assert_on_screen("Ninguna opción tiene «xyz»"),
            enter(),
            esc(),
            *text("99"),
            enter(),
            assert_on_screen("no válida"),
            LEAVE,
        )

    def test_favorites_go_first_and_then_the_last_opened(self):
        self.run_program(
            key("down"),
            enter(),
            esc(),
            assert_on_screen("1    Zeta"),
            key("down"),
            ctrl("f"),
            assert_on_screen("1  ★ Demo"),
            LEAVE,
        )
        self.assertEqual([p["favorito"] for p in self.saved()], [True, False])

    def test_removing_one_keeps_its_files(self):
        (self.folder / "archivo.txt").write_text("hola", encoding="utf-8")
        self.run_program(
            key("delete"),
            assert_on_screen("¿Quitar «Demo» de la lista?"),
            esc(),
            assert_on_screen("Demo"),
            key("delete"),
            on_text("Sí"),
            assert_on_screen("1 proyecto"),
            LEAVE,
        )
        self.assertEqual([p["nombre"] for p in self.saved()], ["Zeta"])
        self.assertTrue((self.folder / "archivo.txt").is_file())

    def test_the_options_with_the_keyboard(self):
        self.run_program(key("right"), key("up"), assert_on_screen("Cierra Orbit"), enter())
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_the_options_go_on_with_the_numbers_of_the_projects(self):
        self.run_program(assert_on_screen("3  Agregar un proyecto"), *text("11"), enter())
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_with_the_options_under_the_list_the_arrows_go_from_one_to_the_other(self):
        self.columns, self.rows = 80, 24
        self.run_program(
            key("down"),
            key("down"),
            assert_on_screen("averigua lo demás"),
            key("up"),
            enter(),
            assert_on_screen("› Zeta"),
            esc(),
            key("up"),
            assert_on_screen("Cierra Orbit"),
            enter(),
        )

    def test_the_option_to_take_out_a_project(self):
        """It was lost when the first screen was drawn again: only the Del key was left, and nothing said it."""
        self.run_program(
            on_text("Quitar un proyecto"),
            assert_on_screen("Sus archivos no se borran"),
            esc(),
            on_text("Zeta"),
            assert_on_screen("Iniciar programa"),
            esc(),
            on_text("Quitar un proyecto"),
            on_text("Zeta"),
            assert_on_screen("¿Quitar «Zeta» de la lista?"),
            on_text("Sí"),
            assert_on_screen("1 proyecto"),
            LEAVE,
        )
        self.assertEqual([p["nombre"] for p in self.saved()], ["Demo"])

    def test_forty_projects_scroll_inside_their_card(self):
        for n in range(38):
            self.add_project(f"Otro {n:02}", self.folder)
        self.columns, self.rows = 100, 30
        self.run_program(
            assert_on_screen("Salir del programa"),
            assert_on_screen("Otro 01"),
            key("end"),
            assert_on_screen("Zeta"),
            assert_on_screen("Salir del programa"),
            *[wheel(1)] * 40,
            assert_on_screen("Otro 01"),
            LEAVE,
        )

    def test_ctrl_k_finds_projects_and_what_orbit_does(self):
        self.run_program(
            ctrl("k"),
            *text("zet"),
            enter(),
            assert_on_screen("Zeta"),
            esc(),
            ctrl("k"),
            *text("actividad"),
            enter(),
            assert_on_screen("Tu actividad"),
            esc(),
            LEAVE,
        )

    def test_a_wide_name_keeps_the_columns(self):
        """Old: the marked row was measured by letters, so one in Japanese was wider than the others."""
        P.projects = [store.new_project("日本語プロジェクト", self.folder), store.new_project("b", self.other)]
        frame = home.HomeScreen(P.projects).render(100, 30)
        widths = {width(frame.lines[row]) for (kind, _), (row, _, _) in frame.zones.items() if kind == "project"}
        self.assertEqual(len(widths), 1)

    @unittest.skipIf(GIT is None, "Git is not installed")
    def test_the_state_of_each_project(self):
        repo = TempRepo(commits=[("Cargo.toml", "", "primero")])
        self.addCleanup(repo.cleanup)
        repo.write("nuevo.txt", "x")
        self.add_project("Con Git", repo.path)
        self.run_program(
            wait_for("● 1"),
            assert_on_screen("main"),
            assert_on_screen("Rust"),
            assert_on_screen("sin Git"),
            assert_on_screen("1 con cambios"),
            LEAVE,
        )


class MovedFolderTests(ProgramTestCase):
    def test_a_moved_folder_is_asked_again_and_keeps_what_orbit_knew(self):
        """Old: moving a project lost its trash, its recent actions and its test results."""
        gone = self.folder / "antes"
        self.add_project(folder=gone)
        recents.remember(str(gone), "git:commit")
        test_results.remember(str(gone), True)
        saved_notes.save(str(gone), [{"texto": "algo"}])
        (self.folder / "x.txt").write_text("x")
        kept = trash.save_files(str(gone), "Demo", self.folder, ["x.txt"])
        self.addCleanup(trash.remove, kept)
        self.run_program(
            wait_for("no encuentro su carpeta"),
            on_text("Demo"),
            assert_on_screen("No encuentro la carpeta de «Demo»"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("Iniciar"),
            esc(),
            LEAVE,
        )
        now = self.saved()[0]["carpeta"]
        self.assertEqual(now, str(self.folder))
        self.assertEqual(
            (recents.get(now), test_results.last(now)[0], len(saved_notes.all_of(now))), (["git:commit"], True, 1)
        )
        self.assertEqual([e.id for e in trash.entries(now)], [kept.id])

    def test_a_folder_deleted_while_it_is_open(self):
        self.add_project()

        def delete(_terminal):
            shutil.rmtree(self.folder)
            return []

        self.run_program(
            on_text("Demo"),
            assert_on_screen("Iniciar"),
            delete,
            char("4"),
            enter(),
            assert_on_screen("No encuentro la carpeta"),
            enter(),
            assert_on_screen("1 proyecto"),
            LEAVE,
        )


class TwoWindowsTests(ProgramTestCase):
    """Old: with Orbit open twice, saving in one undid what the other had saved."""

    def in_the_other_window(self, change):
        time.sleep(0.02)
        data = json.loads((self.data / "proyectos.json").read_text(encoding="utf-8"))
        change(data["proyectos"])
        (self.data / "proyectos.json").write_text(json.dumps(data), encoding="utf-8")

    def test_what_each_one_changes_stays(self):
        self.add_project("A", "/a")
        self.add_project("B", "/b")
        self.add_project("C", "/c")

        def other(projects):
            projects[1]["editor"] = "vim"
            del projects[2]
            projects.append(store.new_project("D", "/d"))

        self.in_the_other_window(other)
        P.Project(P.projects[0]).set("favorite", True)
        self.assertEqual(
            [(p["nombre"], p["favorito"], p["editor"]) for p in self.saved()],
            [("A", True, "code"), ("B", False, "vim"), ("D", False, "code")],
        )

    def test_the_list_shows_what_the_other_window_added(self):
        self.add_project()
        self.run_program(
            on_text("Demo"),
            lambda _: self.in_the_other_window(lambda projects: projects.append(store.new_project("Nuevo", "/n"))),
            esc(),
            assert_on_screen("Nuevo"),
            LEAVE,
        )


class CatalogTests(unittest.TestCase):
    def test_every_action_has_its_function_and_its_name(self):
        """Actions are written as text and their module is only read when they run: here all of them are."""
        catalog.load()
        for action in actions._registry.values():
            self.assertTrue(callable(actions._function(action.function)), action.id)
            self.assertTrue(action.before is None or callable(actions._function(action.before)))
            self.assertFalse(action.name().startswith("<") or action.where().startswith("<"), action.id)

    def test_an_action_that_breaks_does_not_close_orbit(self):
        actions.register("prueba:rota", "common.yes", "no.existe:nada", remember=False)
        self.addCleanup(actions._registry.pop, "prueba:rota")
        said = []
        previous = ui.current()
        self.addCleanup(ui.use, previous)
        ui.use(Session(None, input_function=lambda *_: "", output=lambda *parts, **_: said.append(str(parts))))
        actions.run("prueba:rota")
        self.assertIn("Algo salió mal", "".join(said))


class SearchEverywhereTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def test_ctrl_k_lists_every_action_and_runs_the_chosen_one(self):
        self.run_program(
            on_text("Demo"),
            ctrl("k"),
            assert_on_screen("Buscar en todo"),
            *text("rama"),
            assert_on_screen("Cambiar de rama"),
            assert_on_screen("resultados"),
            esc(),
            esc(),
            ctrl("k"),
            *text("anotar"),
            esc(),
            *text("pendientes"),
            enter(),
            assert_on_screen("Anotar algo"),
            esc(),
            esc(),
            LEAVE,
        )

    def test_what_was_used_appears_first_the_next_time(self):
        self.run_program(
            on_text("Demo"), *text("pendientes"), enter(), esc(), assert_on_screen("Usado hace poco"), esc(), LEAVE
        )
        self.assertEqual(recents.get(str(self.folder)), ["notes:open"])
        self.assertNotIn("recientes", self.saved()[0])

    def test_f1_and_the_question_mark_show_the_keys(self):
        self.run_program(
            key("f1"),
            assert_on_screen("Ayuda"),
            esc(),
            on_text("Demo"),
            char("?"),
            assert_on_screen("Ctrl+K"),
            enter(),
            esc(),
            LEAVE,
        )

    def test_opening_directly_in_a_project(self):
        self.run_program(assert_on_screen("Iniciar"), esc(), LEAVE, first=P.projects[0])


class NotesTests(ProgramTestCase):
    def test_write_mark_and_delete(self):
        self.add_project()
        self.run_program(
            on_text("Demo"),
            *text("pendientes"),
            enter(),
            enter(),
            *text("comprar pan"),
            enter(),
            assert_on_screen("Por hacer"),
            on_text("comprar pan"),
            assert_on_screen("Hecho"),
            esc(),
            *text("pendientes"),
            enter(),
            key("down"),
            key("delete"),
            esc(),
            esc(),
            LEAVE,
        )
        self.assertEqual(saved_notes.all_of(str(self.folder)), [])


class PlainTextTests(ProgramTestCase):
    """Without a real console (a pipe, an editor's output panel) Orbit still works with typed answers."""

    def test_list_project_and_leave(self):
        self.add_project()
        answers, printed = iter(["1", "0", "q"]), []
        previous = ui.current()
        self.addCleanup(ui.use, previous)
        ui.use(
            Session(
                None,
                input_function=lambda prompt="": printed.append(prompt) or next(answers),
                output=lambda *parts, **_: printed.append(" ".join(map(str, parts))),
            )
        )
        catalog.load()
        app.main_loop()
        self.assertIn("Demo", "\n".join(printed))
        self.assertIn("Iniciar", "\n".join(printed))


if __name__ == "__main__":
    unittest.main()
