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
    text,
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
                if (name, bar) != ("terminal", "box"):  # its buttons have brackets instead of a background
                    self.assertRegex(getattr(style, bar.upper()), r"^\033\[[0-9;]+m$", f"{name}: {bar}")

    def test_unknown_or_broken_theme_falls_back_to_the_usual_one(self):
        self.assertEqual(style.use_theme("not there"), style.DEFAULT_THEME)
        broken = style.THEMES_DIR / "broken on purpose.json"
        broken.write_text("{ this is not json", encoding="utf-8")
        self.addCleanup(broken.unlink)
        self.assertEqual(style.use_theme("broken on purpose"), style.DEFAULT_THEME)
        self.assertNotIn("broken on purpose", style.available_themes())

    def test_the_themes_that_an_older_version_left_are_not_offered(self):
        """Old: unpacking a new version over 2.2 left there its themes, without a name, and opening the list closed
        the program."""
        left = style.THEMES_DIR / "left over from before.json"
        colors = dict.fromkeys(style.COLOR_NAMES, "#FFFFFF")
        left.write_text(json.dumps({"base": {"fg": "#FFFFFF", "bg": "#000000"}, "colors": colors}), encoding="utf-8")
        self.addCleanup(left.unlink)
        self.assertNotIn(left.stem, style.available_themes())

    def test_hex_colors_become_24_bit_codes_for_letters_and_backgrounds(self):
        self.assertEqual(style.color_code("#FF8000"), "38;2;255;128;0")
        self.assertEqual(style.color_code("#FF8000", background=True), "48;2;255;128;0")
        self.assertEqual(style.color_code("92"), "92")

    def test_a_theme_with_a_background_paints_every_row_and_returns_to_it_after_colors(self):
        style.use_theme("night")
        base = style.base()
        self.assertTrue(base)
        row = on_base(style.green("ok") + " end", base)
        self.assertTrue(row.startswith(base))
        self.assertIn("\033[0m" + base, row)
        terminal, written = FakeTerminal(), []
        terminal.write = written.append
        Painter(terminal).paint(["hello"])
        self.assertIn(base + "hello", written[0])

    def test_the_classic_theme_keeps_the_terminal_background(self):
        style.use_theme("terminal")
        self.assertEqual(style.base(), "")

    def test_git_gets_the_theme_colors(self):
        style.use_theme("night")
        self.assertIn("color.diff.new=#9ECE6A", style.git_color_args())
        style.use_theme("terminal")
        self.assertIn("color.diff.new=green", style.git_color_args())


class PreferencesTests(TempDataMixin, unittest.TestCase):
    def setUp(self):
        self.use_temp_data()

    def test_defaults_without_a_file(self):
        self.assertEqual(preferences.get("theme"), "")
        self.assertTrue(preferences.get("opening_animation"))

    def test_a_broken_file_or_wrong_values_mean_defaults(self):
        preferences.path().parent.mkdir(parents=True, exist_ok=True)
        preferences.path().write_text('{"theme": 5, "opening_animation": "yes"}', encoding="utf-8")
        preferences.load()
        self.assertEqual(preferences.get("theme"), "")
        self.assertTrue(preferences.get("opening_animation"))
        preferences.path().write_text("not json", encoding="utf-8")
        self.assertEqual(preferences.load()["theme"], "")

    def test_set_saves_next_to_the_projects_and_not_inside_them(self):
        preferences.set("theme", "light")
        saved = json.loads((self.data / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "light")
        self.assertFalse((self.data / "projects.json").exists())
        preferences.load()
        self.assertEqual(preferences.get("theme"), "light")


class OrbitSettingsTests(ProgramTestCase):
    def setUp(self):
        super().setUp()
        self.add_project()

    def settings(self):
        return json.loads((self.data / "settings.json").read_text(encoding="utf-8"))

    def test_a_theme_is_seen_when_it_is_chosen_and_kept_when_it_is_applied(self):
        """Old: going over the list changed the colors of everything, and Enter kept the one that was marked."""
        preferences.set("theme", "amber")
        seen, look = [], lambda _: seen.append(style.theme()) or []
        self.run_program(
            on_text("Settings"),
            on_text("Theme"),
            assert_on_screen("✓ Amber"),
            key("home"),
            key("down"),
            look,
            on_text("Ember", "move"),
            look,
            enter(),
            look,
            on_text("Forest"),
            look,
            assert_on_screen("● Forest"),
            lambda _: self.assertEqual(self.settings()["theme"], "amber"),
            on_text("Apply      Back"),
            assert_on_screen("How it looks"),
            esc(),
            LEAVE,
        )
        self.assertEqual((seen, self.settings()["theme"]), (["amber", "amber", "ember", "forest"], "forest"))

    def test_leaving_the_themes_without_applying_puts_back_the_one_there_was(self):
        preferences.set("theme", "amber")
        self.run_program(
            on_text("Settings"),
            on_text("Theme"),
            on_text("Ocean"),
            lambda _: self.assertEqual(style.theme(), "ocean"),
            esc(),
            assert_on_screen("How it looks"),
            esc(),
            LEAVE,
        )
        self.assertEqual((style.theme(), self.settings()["theme"]), ("amber", "amber"))

    def test_switching_to_english_changes_the_texts_and_is_saved(self):
        self.addCleanup(os.environ.__setitem__, "ORBIT_LANG", os.environ.pop("ORBIT_LANG"))
        preferences.set("language", "es")
        self.run_program(
            on_text("Ajustes"),
            on_text("Idioma"),
            on_text("English"),
            assert_on_screen("How it looks"),
            esc(),
            assert_on_screen("1 project"),
            on_text("Exit"),
        )
        self.assertEqual(self.settings()["language"], "en")

    def test_an_earlier_list_of_projects_can_come_back(self):
        self.add_project("Other")
        P.projects.clear()
        store.save(P.projects)  # everything was removed by mistake
        self.run_program(
            on_text("Settings"),
            on_text("earlier list"),
            assert_on_screen("2 projects"),
            char("1"),
            enter(),
            assert_on_screen("now you have 2 projects"),
            enter(),
            esc(),
            assert_on_screen("Other"),
            LEAVE,
        )
        self.assertEqual([p["name"] for p in self.saved()], ["Demo", "Other"])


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

    def test_the_ring_becomes_the_logo_and_waits_for_a_key(self):
        seen = []
        splash = Splash()
        draw, splash.render = splash.render, lambda *size: seen.append(draw(*size)) or seen[-1]
        terminal, ended = self.play(splash, events=[(9.0, char("x"))], seconds=10)
        self.assertGreater(ended, 8.9)
        self.assertIsNotNone(terminal.screen.find(i18n.t("splash.tagline")))
        self.assertIsNotNone(terminal.screen.find(i18n.t("splash.any_key")))
        inked = lambda frame: sum(len(strip_ansi(line).strip()) for line in frame.lines[:15])  # noqa: E731
        self.assertLess(inked(seen[0]) * 2, inked(seen[-1]))  # at first there is only the ring

    def test_it_closes_by_itself_if_the_settings_say_so(self):
        _, ended = self.play(Splash(waits=False), seconds=5)
        self.assertLess(ended, 4.0)

    def test_it_waits_for_the_projects_to_be_read_but_not_for_ever(self):
        class Slow:
            left = 3
            collect = stop = lambda self: None

        terminal, ended = self.play(Splash(Slow(), waits=False), seconds=9)
        self.assertGreater(ended, 5.0)

    def test_any_key_or_a_click_skips_it(self):
        terminal, ended = self.play(Splash(), events=[(0.2, char("x"))])
        self.assertLess(ended, 0.4)
        terminal, ended = self.play(Splash(), events=[(0.2, press(3, 3))])
        self.assertLess(ended, 0.4)

    def test_it_fits_in_a_small_window(self):
        terminal, _ = self.play(Splash(waits=False), seconds=5, columns=40, rows=10)
        self.assertEqual(terminal.screen.scrolled, 0)

    def test_the_menu_opens_with_it_unless_it_is_switched_off(self):
        os.environ.pop("ORBIT_NO_SPLASH")
        self.addCleanup(os.environ.__setitem__, "ORBIT_NO_SPLASH", "1")
        terminal = FakeTerminal([char("x"), assert_on_screen("will be here"), on_text("Exit")])
        app.main(terminal_factory=lambda: terminal)
        preferences.set("opening_animation", False)
        terminal = FakeTerminal([assert_on_screen("will be here"), on_text("Exit")])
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
        main, git, commit = self.menu_of("Git", "Settings"), self.menu_of("Commit", "Branches"), self.menu_of("Yes")
        self.assertEqual(session._direction(main), 0)  # there was nothing before it
        self.assertEqual(session._direction(git), 1)
        self.assertEqual(session._direction(self.menu_of("Commit", "Branches")), 0)  # after one of its actions
        self.assertEqual(session._direction(commit), 1)
        self.assertEqual(session._direction(self.menu_of("Git", "Settings")), -1)  # back to the first
        self.assertEqual(session._direction(git), 1)

    def test_a_slide_draws_the_menu_moving_into_place(self):
        session = self.install(enter())
        session.slides = True
        session._direction(self.menu_of("The one before"))
        frames = []
        original = self.terminal.write
        self.terminal.write = lambda data: (frames.append(data), original(data))
        ui.menu([item("1", "First option"), item("0", "Back", foot=True)])
        drawn = [f for f in frames if "First option" in f]
        self.assertGreaterEqual(len(drawn), 5)  # four frames of the slide and the menu in its place
        columns = [width(strip_ansi(f.split("First option")[0]).rsplit("H", 1)[-1]) for f in drawn]
        self.assertGreater(columns[0], columns[-1])

    def test_it_can_be_switched_off(self):
        session = self.install(enter())
        session.slides = False
        before = self.terminal.frames
        ui.menu([item("1", "First option")])
        self.assertLessEqual(self.terminal.frames - before, 2)


@unittest.skipUnless(GIT, "Git is not installed")
class BoardTests(TempDataMixin, UITestCase):
    def setUp(self):
        super().setUp()
        self.use_temp_data()
        self.repo = TempRepo(
            commits=[("package.json", '{"version": "2.0.1"}', "Version two"), ("main.js", "1\n", "Fix of the start")]
        )
        self.addCleanup(self.repo.cleanup)
        self.repo.write("main.js", "2\n")
        self.repo.write("new.js", "\n")
        self.project = store.new_project("Demo", self.repo.path)

    def drawn(self, columns=88, size=0):
        """The board of the project, unfolded: 0 is the whole one, and then the ones for shorter windows."""
        board = panel.Board(status.read(self.project), self.project["folder"])
        board.opened = True
        variants = board.variants(columns)
        return [strip_ansi(line) for line in variants[size]]

    def test_the_state_of_a_project(self):
        s = status.read(self.project)
        self.assertEqual(
            (s.branch, s.changes, s.subject, s.version, s.stack.name, s.tests),
            ("main", 2, "Fix of the start", "2.0.1", "Node.js", None),
        )

    def test_the_board_shows_every_fact_and_the_activity_map(self):
        key_ = self.project["folder"]
        test_results.remember(key_, False, time.time() - 600)
        test_results.remember(key_, True, time.time() - 120)
        lines = self.drawn()
        text = "\n".join(lines)
        for fact in (
            "2 unsaved",
            "Fix of the start",
            "passed 2 min ago",
            "●●",
            "not on GitHub",
            "■",
        ):
            self.assertIn(fact, text)
        self.assertTrue(all(width(line) <= 88 for line in lines))

    def test_how_it_starts_is_what_the_settings_say_or_what_was_found(self):
        self.repo.write("package.json", '{"scripts": {"dev": "vite"}}')
        self.assertIn("npm run dev", "\n".join(self.drawn()))
        self.project["start"] = "make run"
        self.assertIn("make run", "\n".join(self.drawn()))

    def test_a_short_window_folds_the_board(self):
        self.assertEqual([len(self.drawn(size=size)) for size in range(3)], [9, 4, 0])

    def test_the_activity_map_counts_commits_per_day(self):
        today = datetime.date(2026, 12, 19)  # a Saturday
        activity = {today: 8, today - datetime.timedelta(days=1): 1, today - datetime.timedelta(days=7): 3}
        style.set_enabled(False)
        rows = panel.map_rows(activity, today, gap=" ")
        self.assertEqual(len(rows), 7)
        self.assertTrue(rows[5].endswith("▒ █"))  # Saturday: 3 commits last week, 8 today
        self.assertTrue(rows[4].endswith("░"))  # Friday: 1 commit
        self.assertTrue(rows[6].endswith("  "))  # Sunday: still to come
        self.assertEqual(rows[0][0], "M")

    def test_the_version_comes_from_the_last_tag_when_no_file_says_it(self):
        self.repo.write("package.json", "{}")
        self.repo.git("tag", "v0.3.0")
        s = status.read(self.project)
        self.assertEqual((s.version, s.version_from_tag), ("v0.3.0", True))

    def test_github_shows_what_is_left_to_upload(self):
        server = Path(tempfile.mkdtemp(prefix="remote "))
        self.addCleanup(shutil.rmtree, server, True)
        self.repo.git("init", "-q", "--bare", str(server))
        self.repo.git("remote", "add", "origin", str(server))
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.assertIn("up to date with origin/main", "\n".join(self.drawn()))
        self.repo.git("commit", "-q", "-am", "other")
        s = status.read(self.project)
        self.assertEqual((s.upstream, s.ahead, s.behind), ("origin/main", 1, 0))
        self.assertIn("↑1 to upload", "\n".join(self.drawn()))

    def test_an_old_repository_still_says_its_last_commit(self):
        old = TempRepo()
        self.addCleanup(old.cleanup)
        old.write("a", "a")
        old.git("add", "a")
        old.git("commit", "-qm", "of another time", "--date=2015-01-01T00:00:00")
        old.git("-c", "user.name=x", "commit", "-q", "--amend", "--no-edit")
        s = status.read(store.new_project("Old", old.path), today=datetime.date(2040, 1, 1))
        self.assertEqual((s.subject, s.activity), ("of another time", {}))

    def test_without_git_and_without_folder(self):
        plain = Path(tempfile.mkdtemp(prefix="no git "))
        self.addCleanup(shutil.rmtree, plain, True)
        self.project = store.new_project("Demo", plain)
        self.assertRegex("\n".join(self.drawn()), r"Git: +not used yet")
        self.assertFalse(status.read(store.new_project("Nothing", plain / "not there")).exists)

    def test_time_ago_in_plain_words(self):
        now, day = 1_800_000_000.0, 86400
        for seconds, said in (
            (10, "just now"),
            (300, "5 min ago"),
            (7200, "2 h ago"),
            (1.5 * day, "yesterday"),
            (4 * day, "4 days ago"),
            (100 * day, "3 months ago"),
            (900 * day, "over a year ago"),
        ):
            self.assertEqual(status.ago(now - seconds, now), said)


class WindowsAndConsolesTests(ProgramTestCase):
    """Any window size, with colors or without them."""

    TOUR = [
        enter(),
        key("down"),
        char(" "),
        char(" "),
        char("8"),
        enter(),
        key("right"),
        char("1"),
        enter(),
        key("down"),
        esc(),
        key("left"),
        key("tab"),
        esc(),
        char("9"),
        enter(),
        char("1"),
        enter(),
        esc(),
        char("4"),
        enter(),
        esc(),
        esc(),
        *text("12"),
        enter(),
        key("right"),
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
        key("down"),
        enter(),
        esc(),
        ctrl("c"),
    ]

    @unittest.skipIf(GIT is None, "Git is not installed")
    def test_nothing_breaks_in_any_size(self):
        repo = TempRepo(commits=[("main.py", "1", "first"), ("b.txt", "2", "second")])
        self.addCleanup(repo.cleanup)
        repo.write("b.txt", "change")
        for n in range(12):
            self.add_project(f"Project {n}", repo.path)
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
            [assert_on_screen("> 1    Demo"), enter(), assert_on_screen("> 1  Start"), esc(), on_text("Exit")],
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
