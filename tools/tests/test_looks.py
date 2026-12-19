"""How the menu looks: color themes, the opening animation, the project's panel, the menu's own settings
(theme, language, animation) and where they are saved."""
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from support import (FakeTerminal, ScriptExhausted, TempRepo, UITestCase, assert_on_screen, char, enter, esc,
                     key, GIT)
from menu import app, i18n, ui
from menu.core import preferences, store, test_results
from menu.core import project as P
from menu.ui import panel, style
from menu.ui.render import Painter, on_base
from menu.ui.screen import run
from menu.ui.splash import Splash
from menu.ui.menu_screen import item
from menu.ui.text import strip_ansi


class TempDataMixin:
    """Each test gets its own data folder (proyectos.json, ajustes.json...) and leaves the theme as it was."""

    def use_temp_data(self):
        self.data = Path(tempfile.mkdtemp(prefix="datos tema "))
        self.addCleanup(shutil.rmtree, self.data, True)
        old = os.environ["ORBIT_MENU_CONFIG"]
        os.environ["ORBIT_MENU_CONFIG"] = str(self.data / "proyectos.json")
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", old)
        preferences.load()
        self.addCleanup(preferences.load)
        self.addCleanup(style.use_theme, style.theme())
        self.addCleanup(i18n.load, "es")


class ThemeTests(TempDataMixin, unittest.TestCase):
    def setUp(self):
        self.use_temp_data()

    def test_every_theme_gives_every_color_and_bar(self):
        for name in style.available_themes():
            self.assertEqual(style.use_theme(name), name)
            for color in style.COLOR_NAMES:
                code, git_name = style.PALETTE[color]
                self.assertRegex(code, r"^[0-9;]+$", f"{name}: {color}")
                self.assertTrue(git_name)
            for bar in style.BARS:
                self.assertRegex(getattr(style, bar.upper()), r"^\033\[[0-9;]+m$", f"{name}: {bar}")

    def test_unknown_or_broken_theme_falls_back_to_the_classic_one(self):
        self.assertEqual(style.use_theme("no existe"), "clasico")
        broken = style.THEMES_DIR / "roto de prueba.json"
        broken.write_text("{ esto no es json", encoding="utf-8")
        self.addCleanup(broken.unlink)
        self.assertEqual(style.use_theme("roto de prueba"), "clasico")

    def test_hex_colors_become_24_bit_codes_for_letters_and_backgrounds(self):
        self.assertEqual(style._code("#FF8000"), "38;2;255;128;0")
        self.assertEqual(style._code("#FF8000", background=True), "48;2;255;128;0")
        self.assertEqual(style._code("92"), "92")
        self.assertEqual(style.as_background("1;96"), "106")
        self.assertEqual(style.as_background("38;2;1;2;3"), "48;2;1;2;3")

    def test_a_theme_with_a_background_paints_every_row_and_returns_to_it_after_colors(self):
        style.use_theme("nocturno")
        base = style.base()
        self.assertTrue(base)
        row = on_base(style.green("ok") + " fin", base)
        self.assertTrue(row.startswith(base))
        self.assertIn("\033[0m" + base, row)
        terminal = FakeTerminal()
        Painter(terminal).paint(["hola"])
        self.assertIn(base + "hola", terminal_output(terminal))

    def test_the_classic_theme_keeps_the_terminal_background(self):
        style.use_theme("clasico")
        self.assertEqual(style.base(), "")

    def test_git_gets_the_theme_colors(self):
        style.use_theme("nocturno")
        self.assertIn("color.diff.new=#9ECE6A", style.git_color_args())
        style.use_theme("clasico")
        self.assertIn("color.diff.new=brightgreen", style.git_color_args())


def terminal_output(terminal):
    """Everything written to a fake terminal (kept by wrapping write)."""
    return getattr(terminal, "written", "")


_original_write = FakeTerminal.write


def _keeping_write(self, data):
    self.written = getattr(self, "written", "") + data
    _original_write(self, data)


FakeTerminal.write = _keeping_write


class PreferencesTests(TempDataMixin, unittest.TestCase):
    def setUp(self):
        self.use_temp_data()

    def test_defaults_without_a_file(self):
        self.assertEqual(preferences.get("tema"), "clasico")
        self.assertTrue(preferences.get("inicio_animado"))

    def test_a_broken_file_or_wrong_values_mean_defaults(self):
        preferences.path().parent.mkdir(parents=True, exist_ok=True)
        preferences.path().write_text('{"tema": 5, "inicio_animado": "si"}', encoding="utf-8")
        preferences.load()
        self.assertEqual(preferences.get("tema"), "clasico")
        self.assertTrue(preferences.get("inicio_animado"))
        preferences.path().write_text("no es json", encoding="utf-8")
        self.assertEqual(preferences.load()["tema"], "clasico")

    def test_set_saves_next_to_the_projects_and_not_inside_them(self):
        preferences.set("tema", "claro")
        saved = json.loads((self.data / "ajustes.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["tema"], "claro")
        self.assertFalse((self.data / "proyectos.json").exists())
        preferences.load()
        self.assertEqual(preferences.get("tema"), "claro")


class SettingsScreenTests(TempDataMixin, UITestCase):
    def setUp(self):
        super().setUp()
        self.use_temp_data()
        P.projects = [store.new_project("Demo", self.data)]
        store.save(P.projects)
        self.addCleanup(setattr, P, "projects", [])

    def run_program(self, *script):
        self.terminal = FakeTerminal(script)
        try:
            app.main(terminal_factory=lambda: self.terminal)
        except ScriptExhausted as error:
            self.fail(f"the program did not finish where expected: {error}")

    def test_the_theme_list_shows_each_theme_on_screen_and_enter_keeps_it(self):
        seen = []

        def remember_theme(_terminal):
            seen.append(style.theme())
            return []
        self.run_program(char("4"), enter(), char("1"), enter(), assert_on_screen("Tema de colores"),
                         key("down"), remember_theme, enter(), assert_on_screen("Cómo se ve"),
                         char("0"), enter(), char("5"), enter())
        names = style.available_themes()
        self.assertEqual(seen, [names[1]])
        self.assertEqual(json.loads((self.data / "ajustes.json").read_text(encoding="utf-8"))["tema"], names[1])

    def test_leaving_the_theme_list_with_esc_puts_back_the_previous_theme(self):
        self.run_program(char("4"), enter(), char("1"), enter(), key("down"), key("down"), esc(),
                         assert_on_screen("Cómo se ve"), char("0"), enter(), char("5"), enter())
        self.assertEqual(style.theme(), "clasico")
        self.assertFalse((self.data / "ajustes.json").exists())

    def test_switching_to_english_changes_the_texts_and_is_saved(self):
        self.run_program(char("4"), enter(), char("2"), enter(), assert_on_screen("¿En qué idioma"),
                         key("right"), enter(), assert_on_screen("How it looks"), assert_on_screen("Language"),
                         char("0"), enter(), assert_on_screen("Your projects"), char("5"), enter())
        self.assertEqual(json.loads((self.data / "ajustes.json").read_text(encoding="utf-8"))["idioma"], "en")

    def test_the_animation_can_be_switched_off(self):
        self.run_program(char("4"), enter(), char("3"), enter(), char("0"), enter(), char("5"), enter())
        self.assertFalse(json.loads((self.data / "ajustes.json").read_text(encoding="utf-8"))["inicio_animado"])

    def test_the_saved_theme_and_language_are_used_when_the_menu_opens(self):
        preferences.set("tema", "contraste")
        preferences.set("idioma", "en")
        self.run_program(assert_on_screen("Your projects"), char("5"), enter())
        self.assertEqual(style.theme(), "contraste")


class SplashTests(TempDataMixin, UITestCase):
    def setUp(self):
        super().setUp()
        self.use_temp_data()

    def play(self, splash, events=(), seconds=3.0, columns=80, rows=24):
        """Plays the animation with a clock that moves 1/30 s each time the screen waits for an event."""
        clock = [0.0]
        terminal = FakeTerminal(columns=columns, rows=rows)
        script = list(events)

        def read(timeout=None):
            clock[0] += 1 / 30
            if script and clock[0] >= script[0][0]:
                return script.pop(0)[1]
            if clock[0] > seconds:
                raise AssertionError("the animation did not finish by itself")
            return None
        terminal.read = read
        run(splash, terminal, Painter(terminal), clock=lambda: clock[0])
        return terminal, clock[0]

    def test_it_finishes_by_itself_showing_the_logo_and_the_tagline(self):
        terminal, ended = self.play(Splash())
        self.assertLess(ended, 3.0)
        self.assertIsNotNone(terminal.screen.find(i18n.t("splash.tagline")))
        self.assertIsNotNone(terminal.screen.find(i18n.t("splash.boot_ok")))
        self.assertIn("█", terminal.screen.text())

    def test_any_key_or_a_click_skips_it(self):
        from menu.term.events import Mouse
        terminal, ended = self.play(Splash(), events=[(0.2, char("x"))])
        self.assertLess(ended, 0.4)
        terminal, ended = self.play(Splash(), events=[(0.2, Mouse(3, 3, "press"))])
        self.assertLess(ended, 0.4)

    def test_it_fits_in_a_small_window(self):
        terminal, _ = self.play(Splash(), columns=40, rows=10)
        self.assertEqual(terminal.screen.scrolled, 0)

    def test_the_menu_opens_with_it_unless_it_is_switched_off(self):
        os.environ.pop("ORBIT_NO_SPLASH")
        self.addCleanup(os.environ.__setitem__, "ORBIT_NO_SPLASH", "1")
        P.projects = [store.new_project("Demo", self.data)]
        store.save(P.projects)
        self.addCleanup(setattr, P, "projects", [])
        terminal = FakeTerminal([char("x"), assert_on_screen("Tus proyectos"), char("5"), enter()])
        app.main(terminal_factory=lambda: terminal)
        preferences.set("inicio_animado", False)
        terminal = FakeTerminal([assert_on_screen("Tus proyectos"), char("5"), enter()])
        app.main(terminal_factory=lambda: terminal)


class TransitionTests(UITestCase):
    """Menus slide in: from the right when going deeper, from the left when going back."""

    def setUp(self):
        super().setUp()
        from menu.ui import screen
        self.addCleanup(setattr, screen, "SLIDE_FRAME", screen.SLIDE_FRAME)
        screen.SLIDE_FRAME = 0

    def menu_of(self, *labels):
        from menu.ui.menu_screen import MenuScreen, item
        return MenuScreen([item(str(i), label) for i, label in enumerate(labels, 1)])

    def test_deeper_back_and_the_same_menu_again(self):
        session = self.session()
        main, git, commit = self.menu_of("Git", "Ajustes"), self.menu_of("Commit", "Ramas"), self.menu_of("Sí")
        self.assertEqual(session._direction(main), 1)
        self.assertEqual(session._direction(git), 1)
        self.assertEqual(session._direction(self.menu_of("Commit", "Ramas")), 0)   # after one of its actions
        self.assertEqual(session._direction(commit), 1)
        self.assertEqual(session._direction(self.menu_of("Git", "Ajustes")), -1)  # back to the first
        self.assertEqual(session._direction(git), 1)

    def test_a_slide_draws_the_menu_moving_into_place(self):
        session = self.install(enter())
        session.slides = True
        frames = []
        original = self.terminal.write
        self.terminal.write = lambda data: (frames.append(data), original(data))
        ui.menu([item("1", "Primera opción"), item("0", "Volver", keep=True)])
        drawn = [f for f in frames if "Primera opción" in f]
        self.assertGreaterEqual(len(drawn), 5)  # four frames of the slide and the menu in its place
        columns = [strip_ansi(f.split("Primera opción")[0]).rsplit("H", 1)[-1] for f in drawn]
        self.assertGreater(len(columns[0]), len(columns[-1]))

    def test_it_can_be_switched_off(self):
        session = self.install(enter())
        session.slides = False
        before = self.terminal.frames
        ui.menu([item("1", "Primera opción")])
        self.assertLessEqual(self.terminal.frames - before, 2)


@unittest.skipUnless(GIT, "Git is not installed")
class PanelTests(TempDataMixin, UITestCase):
    def setUp(self):
        super().setUp()
        self.use_temp_data()
        self.repo = TempRepo(commits=[("app/core/constants.py", 'APP_VERSION = "2.0.1"\n', "Versión dos"),
                                      ("main.py", "print(1)\n", "Arreglo del inicio")])
        self.addCleanup(self.repo.cleanup)
        self.repo.write("main.py", "print(2)\n")
        self.repo.write("nuevo.py", "\n")
        P.activate(store.new_project("Demo", self.repo.path))
        self.addCleanup(P.deactivate)

    def test_status_reads_branch_changes_last_commit_and_version(self):
        from menu.project import status
        s = status.read()
        self.assertTrue(s.has_git)
        self.assertEqual(s.branch, "main")
        self.assertEqual(s.changes, 2)
        self.assertEqual(s.subject, "Arreglo del inicio")
        self.assertEqual(s.version, "2.0.1")
        self.assertIsNone(s.tests)

    def test_the_last_tests_run_is_remembered_outside_the_project(self):
        from menu.project import status
        test_results.remember(str(self.repo.path), False, time.time() - 3600)
        self.assertEqual(status.read().tests[0], False)
        self.assertTrue((self.data / "pruebas.json").is_file())
        self.assertEqual(self.repo.git("status", "--porcelain").count("pruebas"), 0)

    def test_the_board_shows_every_fact_and_the_activity_map(self):
        from menu.project import status
        from menu.ui.text import strip_ansi
        test_results.remember(str(self.repo.path), False, time.time() - 600)
        test_results.remember(str(self.repo.path), True, time.time() - 120)
        lines = [strip_ansi(line) for line in panel.draw(status.read(), "Demo", rows=40)]
        text = "\n".join(lines)
        for fact in ("Demo", "main", "2 sin guardar", "2.0.1", "Arreglo del inicio", "pasaron hace 2 min",
                     "ACTIVIDAD · 12 SEMANAS", "sin conectar a GitHub"):
            self.assertIn(fact, text)
        self.assertEqual(len(lines), 11)
        self.assertIn("▒", text)   # the two commits of today
        self.assertIn("●●", text)  # the last two test runs

    def test_the_activity_map_counts_commits_per_day(self):
        import datetime
        from menu.ui.text import strip_ansi
        today = datetime.date(2026, 12, 19)  # a Saturday
        activity = {today: 8, today - datetime.timedelta(days=1): 1, today - datetime.timedelta(days=7): 3}
        rows = [strip_ansi(r) for r in panel.heat_rows(activity, today)]
        self.assertEqual(len(rows), 7)
        self.assertTrue(rows[5].endswith("▒ █"))      # Saturday: 3 commits last week, 8 today
        self.assertTrue(rows[4].endswith("░"))        # Friday: 1 commit
        self.assertTrue(rows[6].endswith("  "))       # Sunday: still to come
        self.assertEqual(rows[0][0], "L")

    def test_a_short_window_folds_the_panel(self):
        from menu.project import status
        from menu.ui.text import strip_ansi
        lines = [strip_ansi(line) for line in panel.draw(status.read(), "Demo", rows=24)]
        self.assertEqual(len(lines), 6)
        self.assertIn("actividad", lines[4])

    def test_the_version_comes_from_the_last_tag_when_there_is_no_version_file(self):
        from menu.project import status
        (self.repo.path / "app" / "core" / "constants.py").unlink()
        self.repo.git("tag", "v0.3.0")
        s = status.read()
        self.assertEqual((s.version, s.version_from_tag), ("v0.3.0", True))

    def test_github_shows_what_is_left_to_upload(self):
        from menu.project import status
        remote = Path(tempfile.mkdtemp(prefix="remoto "))
        self.addCleanup(shutil.rmtree, remote, True)
        self.repo.git("init", "-q", "--bare", str(remote))
        self.repo.git("remote", "add", "origin", str(remote))
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.assertEqual(status.read().upstream, "origin/main")
        self.repo.git("commit", "-q", "-am", "otro")
        s = status.read()
        self.assertEqual((s.ahead, s.behind), (1, 0))
        self.assertIn("↑1 sin subir", "\n".join(panel.draw(s, "Demo", rows=40)))

    def test_a_project_without_git_says_so(self):
        from menu.project import status
        plain = Path(tempfile.mkdtemp(prefix="sin git "))
        self.addCleanup(shutil.rmtree, plain, True)
        P.activate(store.new_project("Demo", plain))
        text = "\n".join(panel.draw(status.read(), "Demo"))
        self.assertIn(i18n.t("panel.no_git"), text)

    def test_the_project_menu_shows_the_panel(self):
        self.run_menu()

    def run_menu(self):
        P.projects = [P.current.data]
        store.save(P.projects)
        self.addCleanup(setattr, P, "projects", [])
        terminal = FakeTerminal([char("1"), enter(), assert_on_screen("2 sin guardar"),
                                 assert_on_screen("Arreglo del inicio"), char("0"), enter(), char("5"), enter()])
        app.main(terminal_factory=lambda: terminal)

    def test_time_ago_in_plain_words(self):
        from menu.project.status import ago
        now = 1_000_000.0
        self.assertEqual(ago(now - 10, now), "recién")
        self.assertEqual(ago(now - 300, now), "hace 5 min")
        self.assertEqual(ago(now - 7200, now), "hace 2 h")
        self.assertEqual(ago(now - 86400 * 1.5, now), "ayer")
        self.assertEqual(ago(now - 86400 * 4, now), "hace 4 días")


if __name__ == "__main__":
    unittest.main()
