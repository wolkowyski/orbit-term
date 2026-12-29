"""The settings of Orbit, what each one changes, and the screens that open other programs."""

import threading
import unittest
from unittest import mock

from support import (
    LEAVE,
    GitTestCase,
    ProgramTestCase,
    UITestCase,
    assert_on_screen,
    esc,
    on_text,
)

from orbit import app_settings, i18n, system, ui
from orbit.core import preferences
from orbit.core import project as P
from orbit.project import open_with
from orbit.ui import buttons, logo, style
from orbit.ui.menu_screen import MenuScreen
from orbit.ui.text import strip_ansi, width

LOGO = "▀█▄"


def not_on_screen(needle):
    def step(terminal):
        if terminal.screen.find(needle) is not None:
            raise AssertionError(f"«{needle}» is on screen:\n{terminal.screen.text()}")
        return []

    return step


class SettingsTests(ProgramTestCase):
    def test_the_logo_can_be_left_out_of_every_screen(self):
        self.add_project()
        self.run_program(
            assert_on_screen(LOGO),
            on_text("Settings"),
            assert_on_screen(LOGO),
            on_text("Show the logo"),
            not_on_screen(LOGO),
            on_text("Make it move"),
            assert_on_screen("First switch on «Show the logo»"),
            esc(),
            not_on_screen(LOGO),
            assert_on_screen("Orbit  v"),
            on_text("Demo"),
            not_on_screen(LOGO),
            esc(),
            LEAVE,
        )
        self.assertEqual((preferences.get("logo"), preferences.get("moving_logo")), (False, True))

    def test_every_name_is_whole_in_a_window_of_any_width(self):
        """Old: beside a card with longer names and nothing after them, a short name was cut."""
        keys = [key for group in app_settings.SWITCHES.values() for key in group]
        with mock.patch.object(app_settings.ui, "menu", return_value="0") as menu:
            for language in ("es", "en"):
                i18n.load(language)
                app_settings.app_settings()
                screen = MenuScreen(menu.call_args[0][0], **menu.call_args[1])
                for columns in range(64, 200):
                    said = strip_ansi("\n".join(screen.render(columns, 34).lines))
                    self.assertEqual(
                        [k for k in keys if i18n.t(f"main.{k}") + ":" not in said], [], (language, columns)
                    )

    def test_each_kind_of_help_has_its_own_setting(self):
        intro = "Choose one to see it"
        for hints, explanations in ((True, False), (False, True)):
            preferences.set("hints", hints)
            preferences.set("explanations", explanations)
            self.run_program(
                on_text("Settings"),
                on_text("Between screens", "move"),
                (assert_on_screen if explanations else not_on_screen)("The screens slide in"),
                on_text("Theme"),
                (assert_on_screen if hints else not_on_screen)(intro),
                esc(),
                esc(),
                LEAVE,
            )


class LogoTests(unittest.TestCase):
    def test_it_never_stops(self):
        """Old: after two minutes without touching anything it stood still until the mouse moved."""
        clock = logo.Clock()
        clock.shown = True
        for now in (0.0, 1000.0, 100_000.0):
            clock.tick(now)
            changed, again = clock.tick(now + logo.TURN / logo.STEPS)
            self.assertTrue(changed)
            self.assertLess(again - now, 1)

    def test_a_click_makes_it_spin_and_it_goes_on_without_a_jump(self):
        clock = logo.Clock()
        clock.spin(10.0)
        places = [clock.moment(10.0 + n * logo.SPIN / 20) for n in range(20)]
        self.assertEqual(places, sorted(places))
        self.assertEqual(clock.moment(20.0), 20.0)
        clock.spin(10.0)
        turns = (clock.moment(10.0 + logo.SPIN - 0.001) - 10.0) / logo.TURN
        self.assertAlmostEqual(turns, logo.SPIN_TURNS + logo.SPIN / logo.TURN, places=2)

    def test_many_clicks_in_a_row_only_add_speed(self):
        """Old: each click began the same spin again, from its first place."""
        clock, now, before = logo.Clock(), 10.0, 10.0
        steps = []
        for frame in range(120):
            now += logo.SPIN_FRAME
            if frame % 5 == 0 and frame < 60:
                clock.spin(now)
            steps.append((clock.moment(now) - before) % logo.TURN)
            before = clock.moment(now)
        self.assertLess(max(steps), logo.TURN / 3)  # neither does it seem to go backwards
        faster = [after - one for one, after in zip(steps, steps[1:], strict=False)]
        self.assertLess(max(map(abs, faster)), logo.TURN / 8)  # it never jumps
        self.assertAlmostEqual(steps[-1], logo.SPIN_FRAME)


class ButtonTests(unittest.TestCase):
    def test_one_that_changes_its_name_does_not_change_its_size(self):
        self.assertEqual(width(buttons.steady("Mark", "Mark", "Unmark all")), 10)
        self.assertEqual(*(width(style.yes_no(value)) for value in (True, False)))


class WaitingTests(UITestCase):
    def test_what_takes_long_says_so_and_can_be_left(self):
        """Old: the screen stood still until it ended."""
        go_on = threading.Event()
        self.addCleanup(go_on.set)
        session = self.install(assert_on_screen("Looking"), on_text("Cancel"))
        session.patience = 0.01
        self.assertIsNone(ui.wait("Looking", go_on.wait))

    def test_what_ends_soon_or_fails_shows_nothing(self):
        self.install()
        self.assertEqual(ui.wait("Looking", max, 1, 2), 2)
        with self.assertRaises(ZeroDivisionError):
            ui.wait("Looking", divmod, 1, 0)

    def test_what_can_be_clicked_lights_up(self):
        lit = []
        look = lambda t: lit.append(t.frames) or []  # noqa: E731
        ui = self.session(look, on_text("Press Enter", "move"), look, on_text("Press Enter"))
        ui.say("hello")
        ui.pause()
        self.assertGreater(lit[1], lit[0])


class OpenWithTests(GitTestCase):
    def test_the_menu_stays_after_opening_something(self):
        """Old: one had to read a message, and then was in the menu before this one."""
        with mock.patch.object(open_with, "edit") as edit, mock.patch.object(open_with, "instead_of", return_value=""):
            self.act(
                open_with.open_menu,
                on_text("In the editor"),
                assert_on_screen("✓ I opened"),
                assert_on_screen("A terminal here"),
                on_text("In the editor"),
                esc(),
            )
        self.assertEqual(edit.call_count, 2)

    def test_it_says_when_the_editor_is_not_installed(self):
        """Old: it said that it was opened in the editor, and it was the file explorer."""
        P.current.set("editor", "code")
        with (
            mock.patch.object(system.shutil, "which", return_value=None),
            mock.patch.dict(system.os.environ, {"VISUAL": "", "EDITOR": ""}),
            mock.patch.object(system, "open_with_default_program") as opened,
        ):
            self.act(
                open_with.open_menu,
                assert_on_screen("code is not installed"),
                assert_on_screen("It opens with the file explorer"),
                on_text("In the editor"),
                assert_on_screen("«code» is not installed"),
                esc(),
                columns=110,
            )
            self.assertEqual(system.instead_of(""), "")
        opened.assert_called_once_with(self.repo.path)

    def test_the_same_editor_with_another_name_is_used(self):
        installed = lambda name: f"/usr/bin/{name}" if name == "codium" else None  # noqa: E731
        with mock.patch.object(system.shutil, "which", installed):
            self.assertEqual(system.find_editor("code"), "/usr/bin/codium")
            self.assertEqual(system.instead_of("code"), "codium")
            self.assertEqual(system.instead_of("codium"), "")


if __name__ == "__main__":
    unittest.main()
