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
    paste,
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
        self.run_program(assert_on_screen("All your projects will be here"), LEAVE)
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_adding_a_project_only_asks_for_its_folder(self):
        (self.folder / "Cargo.toml").write_text("[package]\nname='x'\n", encoding="utf-8")
        self.run_program(
            on_text("Add"),
            ctrl("a"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("Rust"),
            enter(),
            wait_for("Rust"),
            LEAVE,
        )
        [project] = self.saved()
        self.assertEqual((project["name"], project["folder"]), (self.folder.name, str(self.folder)))

    def test_a_project_can_be_decided_step_by_step(self):
        """Its name, what starts it, what runs its tests, its editor and where it starts; going back undoes nothing."""
        scripts = {"scripts": {"dev": "vite", "preview": "vite preview", "test": "vitest"}}
        (self.folder / "package.json").write_text(json.dumps(scripts), encoding="utf-8")
        self.run_program(
            on_text("Add"),
            ctrl("a"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("npm run dev"),
            on_text("Decide step by step"),
            assert_on_screen("Step 1 of 5"),
            ctrl("a"),
            *text("Mine"),
            enter(),
            assert_on_screen("Step 2 of 5"),
            on_text("npm run preview"),
            assert_on_screen("Step 3 of 5"),
            esc(),
            assert_on_screen("Step 2 of 5"),
            on_text("npm run preview"),
            char("1"),
            enter(),
            assert_on_screen("Step 4 of 5"),
            on_text("The one the system uses"),
            assert_on_screen("Step 5 of 5"),
            on_text("In another window"),
            assert_on_screen("«Mine» is on your list"),
            LEAVE,
        )
        [project] = self.saved()
        said = [project[key] for key in ("name", "start", "tests_command", "editor", "separate_terminal")]
        self.assertEqual(said, ["Mine", "npm run preview", "", "", True])

    def test_going_back_from_the_first_step_adds_nothing(self):
        (self.folder / "go.mod").write_text("", encoding="utf-8")
        folder = [ctrl("a"), *text(str(self.folder)), enter()]
        self.run_program(on_text("Add"), *folder, on_text("Decide"), esc(), on_text("Cancel"), LEAVE)
        self.assertEqual(P.projects, [])

    def test_every_project_of_a_folder_at_once(self):
        for name, files in (
            ("api", ["go.mod"]),
            ("web", ["package.json", "node_modules/x/package.json"]),
            ("old/game", ["Makefile"]),
            ("photos", ["a.png"]),
            ("here", ["Cargo.toml"]),
        ):
            for file in files:
                (self.folder / name / file).parent.mkdir(parents=True, exist_ok=True)
                (self.folder / name / file).write_text("{}", encoding="utf-8")
        self.add_project("Another name", self.folder / "here")
        self.run_program(
            on_text("Search a folder"),
            ctrl("a"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("Add 3 projects"),
            assert_on_screen("api"),
            assert_on_screen("game"),
            key("down"),
            key("down"),
            char(" "),
            assert_on_screen("Add 2 projects"),
            enter(),
            assert_on_screen("I added 2 projects"),
            LEAVE,
        )
        self.assertEqual([p["name"] for p in self.saved()], ["Another name", "api", "game"])

    def test_two_folders_with_the_same_name(self):
        for parent in ("a", "b"):
            (self.folder / parent / "app").mkdir(parents=True)
            (self.folder / parent / "app" / "go.mod").write_text("", encoding="utf-8")
        self.run_program(on_text("Search a folder"), ctrl("a"), *text(str(self.folder)), enter(), enter(), LEAVE)
        self.assertEqual([p["name"] for p in self.saved()], ["app", "app 2"])


class ListTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.other = Path(tempfile.mkdtemp(prefix="another "))
        self.addCleanup(shutil.rmtree, self.other, True)
        (self.other / "package.json").write_text("{}", encoding="utf-8")
        self.add_project("Demo")
        self.add_project("Zeta", self.other)

    def test_open_a_project_and_come_back(self):
        self.run_program(
            on_text("Demo"),
            assert_on_screen("Start"),
            assert_on_screen("Settings"),
            esc(),
            assert_on_screen("2 projects"),
            char("2"),
            enter(),
            assert_on_screen("Start"),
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
            assert_on_screen("No option has «xyz»"),
            enter(),
            esc(),
            *text("99"),
            enter(),
            assert_on_screen("There is no option"),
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
        self.assertEqual([p["favorite"] for p in self.saved()], [True, False])

    def test_removing_one_keeps_its_files(self):
        (self.folder / "file.txt").write_text("hello", encoding="utf-8")
        self.run_program(
            key("delete"),
            assert_on_screen("Remove «Demo» from the list?"),
            esc(),
            assert_on_screen("Demo"),
            key("delete"),
            on_text("Yes"),
            assert_on_screen("1 project"),
            LEAVE,
        )
        self.assertEqual([p["name"] for p in self.saved()], ["Zeta"])
        self.assertTrue((self.folder / "file.txt").is_file())

    def test_what_is_typed_can_be_edited_and_pasted(self):
        """Old: the arrows went to the options, what the terminal pastes was lost, and the cursor was a drawing."""
        self.run_program(
            paste("zXet"),
            key("left"),
            key("left"),
            key("backspace"),
            wait_for("▌  2    Zeta"),
            lambda t: self.assertTrue(t.screen.cursor_visible) or [],
            ctrl("a"),
            *text("dem"),
            assert_on_screen("▌  1    Demo"),
            esc(),
            LEAVE,
        )

    def test_a_number_lights_up_what_it_chooses(self):
        self.run_program(
            char("2"),
            assert_on_screen("▌  2    Zeta"),
            key("backspace"),
            char("4"),
            assert_on_screen("▌  4  Search a folder"),
            *text("7"),
            lambda t: self.assertIsNone(t.screen.find("▌")) or [],
            enter(),
            assert_on_screen("There is no option 47"),
            *text("11"),
            assert_on_screen("▌ 11  Exit"),
            enter(),
        )

    def test_the_properties_unfold_and_stay_like_that(self):
        folded = lambda t: self.assertIsNone(t.screen.find("See less")) or []  # noqa: E731
        self.run_program(folded, char(" "), assert_on_screen("See less"), LEAVE)
        self.run_program(on_text("See less"), folded, LEAVE)

    def test_the_options_with_the_keyboard(self):
        self.run_program(key("right"), key("up"), assert_on_screen("▌ 11  Exit"), enter())
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_the_options_go_on_with_the_numbers_of_the_projects(self):
        self.run_program(assert_on_screen("3  Add a project"), *text("11"), enter())
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_with_the_options_under_the_list_the_arrows_go_from_one_to_the_other(self):
        self.columns, self.rows = 80, 24
        self.run_program(
            key("down"),
            key("down"),
            assert_on_screen("▌ 3  Add a project"),
            key("up"),
            enter(),
            assert_on_screen("› Zeta"),
            esc(),
            key("up"),
            assert_on_screen("▌ 9  Settings"),
            key("right"),
            key("right"),
            assert_on_screen("▌11  Exit"),
            enter(),
        )

    def test_the_option_to_take_out_a_project(self):
        """It was lost when the first screen was drawn again: only the Del key was left, and nothing said it."""
        self.run_program(
            on_text("Remove a project"),
            assert_on_screen("Its files are not deleted"),
            esc(),
            on_text("Zeta"),
            assert_on_screen("Start"),
            esc(),
            on_text("Remove a project"),
            on_text("Zeta"),
            assert_on_screen("Remove «Zeta» from the list?"),
            on_text("Yes"),
            assert_on_screen("1 project"),
            LEAVE,
        )
        self.assertEqual([p["name"] for p in self.saved()], ["Demo"])

    def test_forty_projects_scroll_inside_their_card(self):
        for n in range(38):
            self.add_project(f"Other {n:02}", self.folder)
        self.columns, self.rows = 100, 30
        self.run_program(
            assert_on_screen("Exit"),
            assert_on_screen("Other 01"),
            key("end"),
            assert_on_screen("Zeta"),
            assert_on_screen("Exit"),
            *[wheel(1)] * 40,
            assert_on_screen("Other 01"),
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
            *text("activity"),
            enter(),
            assert_on_screen("Your activity"),
            esc(),
            LEAVE,
        )

    def test_a_wide_name_keeps_the_columns(self):
        """Old: the marked row was measured by letters, so one in Japanese was wider than the others."""
        P.projects = [store.new_project("日本語プロジェクト", self.folder), store.new_project("b", self.other)]
        frame = home.HomeScreen(P.projects).render(100, 30)
        widths = {width(frame.lines[row]) for key, (row, _, _) in frame.zones.items() if key[0] == "project"}
        self.assertEqual(len(widths), 1)

    @unittest.skipIf(GIT is None, "Git is not installed")
    def test_the_state_of_each_project(self):
        repo = TempRepo(commits=[("Cargo.toml", "", "first")])
        self.addCleanup(repo.cleanup)
        repo.write("new.txt", "x")
        self.add_project("With Git", repo.path)
        self.run_program(
            wait_for("● 1"),
            assert_on_screen("main"),
            assert_on_screen("Rust"),
            assert_on_screen("no Git"),
            assert_on_screen("1 with changes"),
            LEAVE,
        )


class MovedFolderTests(ProgramTestCase):
    def test_a_moved_folder_is_asked_again_and_keeps_what_orbit_knew(self):
        """Old: moving a project lost its trash, its recent actions and its test results."""
        gone = self.folder / "before"
        self.add_project(folder=gone)
        recents.remember(str(gone), "git:commit")
        test_results.remember(str(gone), True)
        saved_notes.save(str(gone), [{"text": "something"}])
        (self.folder / "x.txt").write_text("x")
        kept = trash.save_files(str(gone), "Demo", self.folder, ["x.txt"])
        self.addCleanup(trash.remove, kept)
        self.run_program(
            wait_for("I can't find its folder"),
            on_text("Demo"),
            assert_on_screen("I can't find the folder of «Demo»"),
            *text(str(self.folder)),
            enter(),
            assert_on_screen("Start"),
            esc(),
            LEAVE,
        )
        now = self.saved()[0]["folder"]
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
            assert_on_screen("Start"),
            delete,
            char("4"),
            enter(),
            assert_on_screen("I can't find the folder"),
            enter(),
            assert_on_screen("1 project"),
            LEAVE,
        )


class TwoWindowsTests(ProgramTestCase):
    """Old: with Orbit open twice, saving in one undid what the other had saved."""

    def in_the_other_window(self, change):
        time.sleep(0.02)
        data = json.loads((self.data / "projects.json").read_text(encoding="utf-8"))
        change(data["projects"])
        (self.data / "projects.json").write_text(json.dumps(data), encoding="utf-8")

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
            [(p["name"], p["favorite"], p["editor"]) for p in self.saved()],
            [("A", True, "code"), ("B", False, "vim"), ("D", False, "code")],
        )

    def test_the_list_shows_what_the_other_window_added(self):
        self.add_project()
        self.run_program(
            on_text("Demo"),
            lambda _: self.in_the_other_window(lambda projects: projects.append(store.new_project("New", "/n"))),
            esc(),
            assert_on_screen("New"),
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
        actions.register("trial:broken", "common.yes", "not.there:nothing", remember=False)
        self.addCleanup(actions._registry.pop, "trial:broken")
        said = []
        previous = ui.current()
        self.addCleanup(ui.use, previous)
        ui.use(Session(None, input_function=lambda *_: "", output=lambda *parts, **_: said.append(str(parts))))
        actions.run("trial:broken")
        self.assertIn("Something went wrong", "".join(said))


class SearchEverywhereTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def test_ctrl_k_lists_every_action_and_runs_the_chosen_one(self):
        self.run_program(
            on_text("Demo"),
            ctrl("k"),
            assert_on_screen("Search everything"),
            *text("branch"),
            assert_on_screen("Switch branch"),
            assert_on_screen("results"),
            esc(),
            esc(),
            ctrl("k"),
            *text("write"),
            esc(),
            *text("to-do"),
            enter(),
            assert_on_screen("Write something down"),
            esc(),
            esc(),
            LEAVE,
        )

    def test_what_was_used_appears_first_the_next_time(self):
        self.run_program(
            on_text("Demo"), *text("to-do"), enter(), esc(), assert_on_screen("Used recently"), esc(), LEAVE
        )
        self.assertEqual(recents.get(str(self.folder)), ["notes:open"])
        self.assertNotIn("recientes", self.saved()[0])

    def test_f1_and_the_question_mark_show_the_keys(self):
        self.run_program(
            key("f1"),
            assert_on_screen("Help"),
            esc(),
            on_text("Demo"),
            char("?"),
            assert_on_screen("Ctrl+K"),
            enter(),
            esc(),
            LEAVE,
        )

    def test_opening_directly_in_a_project(self):
        self.run_program(assert_on_screen("Start"), esc(), LEAVE, first=P.projects[0])


class NotesTests(ProgramTestCase):
    def test_write_mark_and_delete(self):
        self.add_project()
        self.run_program(
            on_text("Demo"),
            *text("to-do"),
            enter(),
            enter(),
            *text("buy bread"),
            enter(),
            assert_on_screen("To do"),
            on_text("buy bread"),
            assert_on_screen("Done"),
            esc(),
            *text("to-do"),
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
        self.assertIn("Start", "\n".join(printed))


if __name__ == "__main__":
    unittest.main()
