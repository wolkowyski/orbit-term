"""How Orbit looks: color themes, the opening animation, the project's board, Orbit's own settings and where they are
saved, small windows and consoles without colors."""

import datetime
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from support import (
    GIT,
    LEAVE,
    FakeTerminal,
    ProgramTestCase,
    TempDataMixin,
    TempRepo,
    UITestCase,
    assert_on_screen,
    char,
    ctrl,
    enter,
    esc,
    key,
    on_text,
    press,
)

from orbit import app, i18n, ui
from orbit.core import preferences, store, test_results
from orbit.core import project as P
from orbit.project import status
from orbit.ui import panel, style
from orbit.ui.menu_screen import MenuScreen, item
from orbit.ui.render import Painter, on_base
from orbit.ui.screen import run
from orbit.ui.splash import Splash
from orbit.ui.text import strip_ansi, width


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
        self.assertEqual(style.color_code("#FF8000"), "38;2;255;128;0")
        self.assertEqual(style.color_code("#FF8000", background=True), "48;2;255;128;0")
        self.assertEqual(style.color_code("92"), "92")

    def test_a_theme_with_a_background_paints_every_row_and_returns_to_it_after_colors(self):
        style.use_theme("nocturno")
        base = style.base()
        self.assertTrue(base)
        row = on_base(style.green("ok") + " fin", base)
        self.assertTrue(row.startswith(base))
        self.assertIn("\033[0m" + base, row)
        terminal, written = FakeTerminal(), []
        terminal.write = written.append
        Painter(terminal).paint(["hola"])
        self.assertIn(base + "hola", written[0])

    def test_every_theme_can_be_read(self):
        """Contrast of 4.5 or more between the letters and the background, as WCAG asks for."""

        def light(color):
            parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            parts = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
            return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

        def contrast(a, b):
            low, high = sorted((light(a), light(b)))
            return (high + 0.05) / (low + 0.05)

        for name in style.available_themes():
            data = style.read_theme(name)
            if not data.get("base"):
                continue  # the classic one uses the terminal's own colors
            pairs = {
                **{key: (color, data["base"]["bg"]) for key, color in data["colors"].items()},
                **{bar: (data["bars"][bar]["fg"], data["bars"][bar]["bg"]) for bar in ("highlight", "box")},
            }
            for what, (letters, back) in pairs.items():
                self.assertGreaterEqual(contrast(letters, back), 4.5, f"{name}: {what}")

    def test_the_classic_theme_keeps_the_terminal_background(self):
        style.use_theme("clasico")
        self.assertEqual(style.base(), "")

    def test_git_gets_the_theme_colors(self):
        style.use_theme("nocturno")
        self.assertIn("color.diff.new=#9ECE6A", style.git_color_args())
        style.use_theme("clasico")
        self.assertIn("color.diff.new=brightgreen", style.git_color_args())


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


class OrbitSettingsTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def settings(self):
        return json.loads((self.data / "ajustes.json").read_text(encoding="utf-8"))

    def test_the_theme_list_shows_each_theme_on_screen_and_enter_keeps_it(self):
        seen = []
        style.use_theme("brasa")
        preferences.set("tema", "ambar")
        self.run_program(
            on_text("Ajustes"),
            char("1"),
            enter(),
            assert_on_screen("Ámbar"),
            key("down"),
            lambda _: seen.append(style.theme()) or [],
            enter(),
            assert_on_screen("CÓMO SE VE"),
            esc(),
            LEAVE,
        )
        self.assertEqual((seen, self.settings()["tema"]), (["bosque"], "bosque"))

    def test_leaving_the_theme_list_with_esc_puts_back_the_previous_theme(self):
        preferences.set("tema", "ambar")
        self.run_program(
            on_text("Ajustes"),
            char("1"),
            enter(),
            key("down"),
            key("down"),
            esc(),
            assert_on_screen("CÓMO SE VE"),
            esc(),
            LEAVE,
        )
        self.assertEqual((style.theme(), self.settings()["tema"]), ("ambar", "ambar"))

    def test_switching_to_english_changes_the_texts_and_is_saved(self):
        self.addCleanup(os.environ.__setitem__, "ORBIT_LANG", os.environ.pop("ORBIT_LANG"))
        preferences.set("idioma", "es")
        self.run_program(
            on_text("Ajustes"),
            char("2"),
            enter(),
            on_text("English"),
            assert_on_screen("HOW IT LOOKS"),
            esc(),
            assert_on_screen("1 project"),
            on_text("Exit"),
        )
        self.assertEqual(self.settings()["idioma"], "en")

    def test_an_earlier_list_of_projects_can_come_back(self):
        self.add_project("Otro")
        P.projects.clear()
        store.save(P.projects)  # everything was removed by mistake
        self.run_program(
            on_text("Ajustes"),
            char("5"),
            enter(),
            assert_on_screen("2 proyectos"),
            char("1"),
            enter(),
            assert_on_screen("ahora tienes 2 proyectos"),
            enter(),
            esc(),
            assert_on_screen("Otro"),
            LEAVE,
        )
        self.assertEqual([p["nombre"] for p in self.saved()], ["Demo", "Otro"])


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
        terminal, ended = self.play(Splash(), events=[(0.2, char("x"))])
        self.assertLess(ended, 0.4)
        terminal, ended = self.play(Splash(), events=[(0.2, press(3, 3))])
        self.assertLess(ended, 0.4)

    def test_it_fits_in_a_small_window(self):
        terminal, _ = self.play(Splash(), columns=40, rows=10)
        self.assertEqual(terminal.screen.scrolled, 0)

    def test_the_menu_opens_with_it_unless_it_is_switched_off(self):
        os.environ.pop("ORBIT_NO_SPLASH")
        self.addCleanup(os.environ.__setitem__, "ORBIT_NO_SPLASH", "1")
        terminal = FakeTerminal([char("x"), assert_on_screen("Aquí van a estar"), on_text("Salir")])
        app.main(terminal_factory=lambda: terminal)
        preferences.set("inicio_animado", False)
        terminal = FakeTerminal([assert_on_screen("Aquí van a estar"), on_text("Salir")])
        app.main(terminal_factory=lambda: terminal)


class TransitionTests(UITestCase):
    """Menus slide in: from the right when going deeper, from the left when going back."""

    def setUp(self):
        super().setUp()
        from orbit.ui import screen

        self.addCleanup(setattr, screen, "SLIDE_FRAME", screen.SLIDE_FRAME)
        screen.SLIDE_FRAME = 0

    def menu_of(self, *labels):
        return MenuScreen([item(str(i), label) for i, label in enumerate(labels, 1)])

    def test_deeper_back_and_the_same_menu_again(self):
        session = self.session()
        main, git, commit = self.menu_of("Git", "Ajustes"), self.menu_of("Commit", "Ramas"), self.menu_of("Sí")
        self.assertEqual(session._direction(main), 1)
        self.assertEqual(session._direction(git), 1)
        self.assertEqual(session._direction(self.menu_of("Commit", "Ramas")), 0)  # after one of its actions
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
        columns = [width(strip_ansi(f.split("Primera opción")[0]).rsplit("H", 1)[-1]) for f in drawn]
        self.assertGreater(columns[0], columns[-1])

    def test_it_can_be_switched_off(self):
        session = self.install(enter())
        session.slides = False
        before = self.terminal.frames
        ui.menu([item("1", "Primera opción")])
        self.assertLessEqual(self.terminal.frames - before, 2)


@unittest.skipUnless(GIT, "Git is not installed")
class BoardTests(TempDataMixin, UITestCase):
    def setUp(self):
        super().setUp()
        self.use_temp_data()
        self.repo = TempRepo(
            commits=[("package.json", '{"version": "2.0.1"}', "Versión dos"), ("main.js", "1\n", "Arreglo del inicio")]
        )
        self.addCleanup(self.repo.cleanup)
        self.repo.write("main.js", "2\n")
        self.repo.write("nuevo.js", "\n")
        self.project = store.new_project("Demo", self.repo.path)

    def drawn(self, rows=40, columns=88, **options):
        return [strip_ansi(line) for line in panel.board(status.read(self.project), rows, **options)(columns)]

    def test_the_state_of_a_project(self):
        s = status.read(self.project)
        self.assertEqual(
            (s.branch, s.changes, s.subject, s.version, s.stack.name, s.tests),
            ("main", 2, "Arreglo del inicio", "2.0.1", "Node.js", None),
        )

    def test_the_board_shows_every_fact_and_the_activity_map(self):
        key_ = self.project["carpeta"]
        test_results.remember(key_, False, time.time() - 600)
        test_results.remember(key_, True, time.time() - 120)
        lines = self.drawn()
        text = "\n".join(lines)
        for fact in (
            "2 sin guardar",
            "Arreglo del inicio",
            "pasaron hace 2 min",
            "●●",
            "ACTIVIDAD · 12 SEMANAS",
            "no está en GitHub",
            "■",
        ):
            self.assertIn(fact, text)
        self.assertTrue(all(width(line) <= 88 for line in lines))

    def test_a_short_window_folds_the_board(self):
        self.assertEqual(len(self.drawn(rows=24)), 3)

    def test_the_activity_map_counts_commits_per_day(self):
        today = datetime.date(2026, 12, 19)  # a Saturday
        activity = {today: 8, today - datetime.timedelta(days=1): 1, today - datetime.timedelta(days=7): 3}
        style.set_enabled(False)
        rows = panel.map_rows(activity, today, gap=" ")
        self.assertEqual(len(rows), 7)
        self.assertTrue(rows[5].endswith("▒ █"))  # Saturday: 3 commits last week, 8 today
        self.assertTrue(rows[4].endswith("░"))  # Friday: 1 commit
        self.assertTrue(rows[6].endswith("  "))  # Sunday: still to come
        self.assertEqual(rows[0][0], "L")

    def test_the_version_comes_from_the_last_tag_when_no_file_says_it(self):
        self.repo.write("package.json", "{}")
        self.repo.git("tag", "v0.3.0")
        s = status.read(self.project)
        self.assertEqual((s.version, s.version_from_tag), ("v0.3.0", True))

    def test_github_shows_what_is_left_to_upload(self):
        server = Path(tempfile.mkdtemp(prefix="remoto "))
        self.addCleanup(shutil.rmtree, server, True)
        self.repo.git("init", "-q", "--bare", str(server))
        self.repo.git("remote", "add", "origin", str(server))
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.assertIn("al día con origin/main", "\n".join(self.drawn()))
        self.repo.git("commit", "-q", "-am", "otro")
        s = status.read(self.project)
        self.assertEqual((s.upstream, s.ahead, s.behind), ("origin/main", 1, 0))
        self.assertIn("↑1 sin subir", "\n".join(self.drawn()))

    def test_an_old_repository_still_says_its_last_commit(self):
        old = TempRepo()
        self.addCleanup(old.cleanup)
        old.write("a", "a")
        old.git("add", "a")
        old.git("commit", "-qm", "de otra época", "--date=2015-01-01T00:00:00")
        old.git("-c", "user.name=x", "commit", "-q", "--amend", "--no-edit")
        s = status.read(store.new_project("Viejo", old.path), today=datetime.date(2040, 1, 1))
        self.assertEqual((s.subject, s.activity), ("de otra época", {}))

    def test_without_git_and_without_folder(self):
        plain = Path(tempfile.mkdtemp(prefix="sin git "))
        self.addCleanup(shutil.rmtree, plain, True)
        self.project = store.new_project("Demo", plain)
        self.assertIn("todavía no usa Git", "\n".join(self.drawn()))
        self.assertFalse(status.read(store.new_project("Nada", plain / "no está")).exists)

    def test_time_ago_in_plain_words(self):
        now, day = 1_800_000_000.0, 86400
        for seconds, said in (
            (10, "recién"),
            (300, "hace 5 min"),
            (7200, "hace 2 h"),
            (1.5 * day, "ayer"),
            (4 * day, "hace 4 días"),
            (100 * day, "hace 3 meses"),
            (900 * day, "hace más de un año"),
        ):
            self.assertEqual(status.ago(now - seconds, now), said)


class WindowsAndConsolesTests(ProgramTestCase):
    """Any window size, with colors or without them."""

    TOUR = [
        enter(),
        key("down"),
        char("4"),
        enter(),
        char("5"),
        enter(),
        key("down"),
        esc(),
        char("2"),
        enter(),
        esc(),
        esc(),
        char("5"),
        enter(),
        char("1"),
        enter(),
        esc(),
        char("4"),
        enter(),
        esc(),
        esc(),
        char("9"),
        enter(),
        char("1"),
        enter(),
        esc(),
        esc(),
        ctrl("k"),
        esc(),
        key("f1"),
        esc(),
        esc(),
        key("tab"),
        key("right"),
        key("right"),
        key("right"),
        enter(),
        esc(),
        ctrl("c"),
    ]

    @unittest.skipIf(GIT is None, "Git is not installed")
    def test_nothing_breaks_in_any_size(self):
        repo = TempRepo(commits=[("main.py", "1", "primero"), ("b.txt", "2", "segundo")])
        self.addCleanup(repo.cleanup)
        repo.write("b.txt", "cambio")
        for n in range(12):
            self.add_project(f"Proyecto {n}", repo.path)
        for columns, rows in ((1, 1), (5, 2), (12, 4), (20, 5), (30, 8), (40, 10), (60, 15), (80, 24), (200, 60)):
            terminal = FakeTerminal(list(self.TOUR), columns, rows)
            app.main(terminal_factory=lambda t=terminal: t)
            self.assertEqual((terminal.screen.scrolled, terminal.log), (0, ["start", "stop"]), (columns, rows))

    def test_without_colors_everything_can_still_be_told_apart(self):
        self.add_project()
        os.environ["NO_COLOR"] = "1"
        self.addCleanup(os.environ.pop, "NO_COLOR")
        written = []
        terminal = FakeTerminal(
            [assert_on_screen(">  1  Demo"), enter(), assert_on_screen("> 1  Iniciar"), esc(), on_text("Salir")],
            110,
            40,
        )
        real = terminal.write
        terminal.write = lambda data: (written.append(data), real(data))
        app.main(terminal_factory=lambda: terminal)
        import re

        self.assertEqual(set(re.findall(r"\033\[[0-9;]*m", "".join(written))) - {"\033[0m"}, set())


if __name__ == "__main__":
    unittest.main()
