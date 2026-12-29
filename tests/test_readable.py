"""The letters stand out from their background in every theme and over the colors of any terminal, consoles that lack some
signs get others, and nothing that an earlier version had is lost."""

import json
import re
import unittest
from unittest import mock

from support import FakeTerminal, ProgramTestCase, enter, esc, key, text

from orbit import actions, app, catalog, home, i18n, tools_menu
from orbit.core import project as P
from orbit.core import store
from orbit.project import status
from orbit.term.events import Colors
from orbit.ui import colors, logo, signs, style
from orbit.ui.text import strip_ansi, width

# Terminals with the colors of their owners: (letters, background, some of its 16 colors)
BEIGE = ("#E9DDBF", "#12100E", {8: "#B5A88A", 9: "#B98A6A", 10: "#8FD3B0", 11: "#C9B58A", 14: "#8FD8CC"})
SOLARIZED = ("#657B83", "#FDF6E3", {8: "#002B36", 9: "#CB4B16", 10: "#586E75", 11: "#657B83", 14: "#93A1A1"})
WHITE = ("#171717", "#FFFFFF", {8: "#666666", 9: "#E50000", 10: "#00D900", 11: "#E5E500", 14: "#00E5E5"})
GRAY = ("#808080", "#707070", {8: "#777777", 9: "#7A7070", 10: "#707A70", 11: "#7A7A70", 14: "#707A7A"})
DRAWINGS = "─│╭╮╰╯├┤┬┴┼┃▌▏·■□░█▀▄▖▗▘▝▚▞▙▟▛▜▐▁▂▃▅▆▇●○◆"  # not letters: they can be softer


def cells(row, base):
    """[(character, letters, background)] of a painted row. The colors are «#RRGGBB», or None for the terminal's own."""
    letters = back = None
    inverse, found = False, []

    def apply(codes):
        nonlocal letters, back, inverse
        codes = [int(code or 0) for code in codes.split(";")]
        while codes:
            code = codes.pop(0)
            if code == 0:
                letters = back = None
                inverse = False
            elif code == 7:
                inverse = True
            elif code in (38, 48):
                kind = codes.pop(0)
                color = colors.of_number(codes.pop(0)) if kind == 5 else colors.written(*(codes.pop(0) for _ in "rgb"))
                letters, back = (color, back) if code == 38 else (letters, color)
            elif code == 39:
                letters = None
            elif 30 <= code <= 37 or 90 <= code <= 97:
                letters = f"ansi {code}"
            elif 40 <= code <= 47 or 100 <= code <= 107:
                back = f"ansi {code}"

    for code, char in re.findall(r"\033\[([0-9;]*)m|(.)", base + row.replace(style.RESET, style.RESET + base)):
        if char:
            found.append((char, *((back, letters) if inverse else (letters, back)), inverse))
        else:
            apply(code)
    return found


class ReadableTests(ProgramTestCase):
    """The colors that are really painted, looked at one by one."""

    def setUp(self):
        super().setUp()
        self.addCleanup(style.set_depth, 24)
        self.addCleanup(style.forget)
        self.add_project("One")
        self.add_project("Not there", "/not/there")
        P.projects[0]["favorite"] = True
        found = status.Status()
        found.exists = found.has_git = True
        found.branch, found.commit, found.subject, found.commit_time = "main", "abc1234", "repair", 1_700_000_000
        found.changes, found.ahead, found.behind = 3, 1, 2
        found.tests, found.test_history = (False, 1_700_000_000), [True, False]
        home._known[P.projects[0]["folder"]] = found

    def frames(self):
        """The first screen, a menu of all kinds of options and a question with a box."""
        from orbit.ui.dialogs import Button, Dialog
        from orbit.ui.menu_screen import MenuScreen, back, item, section

        screen = home.HomeScreen(P.projects)
        rows = screen.render(110, 40).lines
        screen.on_key(key("down"))
        rows += screen.render(110, 40).lines
        options = [
            section("One"),
            item("1", "Normal", "extra", about="for something"),
            item("2", "Danger", danger=True),
        ]
        options += [item("3", "Gris", style.green("yes"), gray=True), back("Back")]
        menu = MenuScreen(options, header=[style.head("A", "B", right="C"), style.gray("intro"), ""])
        for _ in range(4):
            rows += menu.render(100, 30).lines
            menu.on_key(key("down"))
        dialog = Dialog("Title", ["hello", ("gris", "gray")], [Button("Yes", "s"), Button("No", "n")], field="Name")
        rows += dialog.render(100, 30).lines
        dialog.field.set("written")
        return rows + dialog.render(100, 30).lines

    def check(self, own=None):
        """`own`: the letters and the background of the terminal."""
        base = style.base()
        for row in self.frames():
            for char, letters, back, inverse in cells(row, base):
                if char.isspace() or char in DRAWINGS or (letters is None and back is None):
                    continue  # the terminal's own letters over its own background
                self.assertFalse(str(letters).startswith("ansi") and back is not None and not inverse, row)
                self.assertFalse(str(back).startswith("ansi"), row)
                if own:
                    letters, back = letters or (own[1] if inverse else own[0]), back or (own[0] if inverse else own[1])
                if None in (letters, back) or str(letters).startswith("ansi"):
                    continue
                message = f"{style.theme()}: {char!r} {letters} over {back} in {strip_ansi(row).strip()!r}"
                self.assertGreaterEqual(round(colors.contrast(letters, back), 2), 4.5, message)

    def test_every_theme_with_all_the_colors_and_with_256(self):
        for depth in (24, 8):
            style.set_depth(depth)
            for name in style.available_themes():
                if style.read_theme(name).get("base"):
                    style.use_theme(name)
                    self.check()

    def test_what_is_selected_is_seen_in_every_theme(self):
        """Old: in some of them it was a gray over almost the same gray."""
        for depth in (24, 8):
            style.set_depth(depth)
            for name in style.available_themes():
                if name == "terminal":
                    style.learn("#E9DDBF", "#12100E", {})
                style.use_theme(name)
                [chosen], [box] = (
                    {c[2] for c in cells(f"{bar}x{style.RESET}", style.base())}
                    for bar in (style.SELECTION, style.FIELD)
                )
                for behind in filter(None, (box, style.tone("back"))):
                    self.assertGreaterEqual(colors.contrast(chosen, behind), 2, f"{name}, {depth}: {chosen} {behind}")

    def test_the_classic_theme_over_the_colors_of_anybody(self):
        """In a terminal painted in beige, the letters of the buttons were beige over beige."""
        style.use_theme("terminal")
        for depth in (24, 8):
            style.set_depth(depth)
            for letters, back, palette in (BEIGE, SOLARIZED, WHITE):
                style.learn(letters, back, palette)
                self.check((letters, back))

    def test_the_classic_theme_without_knowing_them_swaps_the_ones_there_are(self):
        style.use_theme("terminal")
        self.check()
        self.assertEqual((style.HIGHLIGHT, style.BOX), (style.INVERSE, ""))

    def test_the_background_can_be_the_one_of_the_terminal(self):
        """The colors stay the ones of the theme, and are read over whatever there is behind."""
        self.addCleanup(style.set_own_background, True)
        style.set_own_background(False)
        for letters, back, palette in (BEIGE, SOLARIZED, WHITE):
            style.learn(letters, back, palette)
            for name in style.available_themes():
                style.use_theme(name)
                self.assertNotIn("48;", style.base())
                self.check((letters, back))

    def test_a_theme_is_the_same_in_every_terminal(self):
        """Old: over the colors of somebody else, the ones of Orbit were others."""
        style.use_theme("night")
        alone = style.PALETTE.copy(), style.base()
        for letters, back, palette in (BEIGE, WHITE):
            style.learn(letters, back, palette)
            self.assertEqual((style.PALETTE, style.base()), alone)

    def test_a_terminal_with_16_colors_gets_the_classic_theme(self):
        style.set_depth(4)
        style.use_theme("night")
        self.assertEqual((style.theme(), style.base(), style.HIGHLIGHT), ("night", "", style.INVERSE))
        self.check()

    def test_the_colors_of_the_terminal_arrive_while_a_screen_is_open(self):
        style.use_theme("terminal")
        self.session(Colors(*BEIGE), enter()).pause()
        self.assertIn("38;2;", style.PALETTE["cyan"][0])
        style.use_theme("night")
        self.assertIn("48;2;15;17;23", style.base())  # the others stay as they are

    def test_how_many_colors_a_terminal_gets(self):
        """Old: one that only said 256 got those, and there every theme looked gray."""
        for variables, bits in (
            ({"TERM": "xterm-256color", "COLORTERM": "truecolor"}, 24),
            ({"TERM": "xterm-kitty"}, 24),
            ({"TERM": "xterm-256color", "TERM_PROGRAM": "vscode"}, 24),
            ({"TERM": "xterm-256color"}, 24),
            ({"TERM": "xterm-256color", "TERM_PROGRAM": "Apple_Terminal"}, 8),
            ({"TERM": "xterm-256color", "ORBIT_COLORS": "256"}, 8),
            ({"TERM": "tmux-256color"}, 24),
            ({"TERM": "screen-256color"}, 8),
            ({"TERM": "linux"}, 4),
            ({}, 4),
        ):
            self.assertEqual(style.color_depth(variables), bits, variables)


class LogoTests(unittest.TestCase):
    def test_every_pixel_is_square_and_the_satellite_never_changes_its_shape(self):
        """Old: it was drawn with quarters of a letter, twice as tall as wide, and was bent as it went around."""
        for size, art in logo.SIZES.items():
            for step in range(logo.STEPS):
                pixels = logo._pixels(size, step)
                dots = [place for place, what in pixels.items() if what == "satellite"]
                columns, rows = {x for x, _ in dots}, {y for _, y in dots}
                side = len(art["satellite"])
                self.assertEqual((len(columns), len(rows), len(dots)), (side, side, side * side), (size, step))
                self.assertTrue(min(columns | rows) >= 0 and max(columns | rows) < art["side"], (size, step))
                rows = logo.rows(size, step * logo.TURN / logo.STEPS)
                self.assertLessEqual(set(strip_ansi("".join(rows))), set(" ▀▄█"))
                self.assertEqual(len({width(row) for row in rows}), 1)


class SignsTests(ProgramTestCase):
    """The classic console draws with one font, that does not have every sign: the logo was full of question marks."""

    # The ones that are not letters and that Consolas and the console of Linux do have.
    HAS = "─│╭╮╰╯├┤┬┴┼┌┐└┘┃▀▄█▌▐░▒▓■□●○·…«»¿¡›→←↑↓√×–—▲▼ñÑáéíóúüÁÉÍÓÚ"

    def test_only_the_signs_there_are_get_to_the_console(self):
        self.addCleanup(setattr, logo, "plain", False)
        self.add_project("One")
        P.projects[0]["favorite"] = True
        store.save(P.projects)
        terminal = FakeTerminal(
            [enter(), *text("6"), enter(), esc(), *text("  "), esc(), *text("exit"), enter()], 110, 40
        )
        terminal.signs = signs.table()
        written, real = [], terminal.write
        terminal.write = lambda data: (written.append(data), real(data))
        app.main(terminal_factory=lambda: terminal)
        odd = {char for char in "".join(written) if ord(char) > 126} - set(self.HAS)
        self.assertEqual(odd, set())

    def test_the_replacements_are_as_wide(self):
        for corners in (True, False):
            for sign, other in signs.table(corners).items():
                self.assertEqual((len(other), width(other)), (1, width(chr(sign))), chr(sign))


class NothingIsLostTests(ProgramTestCase):
    """What earlier versions had and a new look must not leave out."""

    def test_what_can_lose_work_says_what_happens(self):
        """The options that speak for themselves have no explanation. The ones in red always have it."""
        catalog.load()
        self.assertEqual([a.id for a in actions._registry.values() if a.danger and not a.about()], [])

    def test_no_explanation_is_of_something_that_is_not_there(self):
        catalog.load()
        texts = json.loads((i18n.LANG_DIR / "en" / "about.json").read_text(encoding="utf-8"))
        own = ("home:", "app:", "deps:", "github:", "tools:")
        self.assertEqual([k for k in texts if not k.startswith(own) and k not in actions._registry], [])

    def test_the_themes_of_every_version_are_there(self):
        themes = {"terminal", "night", "light", "contrast", "ember", "phosphor", "python", "amber", "forest"}
        self.assertLessEqual(themes | {"graphite", "ocean", "sakura"}, set(style.available_themes()))

    def test_every_option_of_the_version_before_is_there(self):
        """They changed their place: Git has tabs, and what is done every day is in the menu of the project."""
        catalog.load()
        git = "commit changes summary stash discard history show_commit search revert rename recover delete_last "
        git += (
            "branches switch_branch new_branch merge delete_branch upload download github connection release tag zip "
        )
        git += "trash delete_repo"
        self.assertLessEqual(
            {f"git:{name}" for name in git.split()}, {o[0] for _, some in catalog.GIT_TABS for o in some}
        )
        project = "run:start run:tests run:commands git:menu code:menu deps:menu notes:open open:menu settings:menu"
        found = status.Status()
        found.has_git = True
        P.activate(store.new_project("x", self.folder))
        self.addCleanup(P.deactivate)
        self.assertLessEqual(set(project.split()), {o[0] for _, some in app._options(found) for o in some})
        home_options = {"add", "scan", "clone", "search", "activity", "tools", "settings", "take_out", "exit"}
        self.assertEqual(set(home.OPTIONS), home_options)

    def test_the_tools(self):
        self.run_program(
            *text("tools"),
            enter(),
            lambda t: self.assertIsNotNone(t.screen.find("Run every test")) or [],
            *text("1"),
            enter(),
            lambda t: self.assertIsNotNone(t.screen.find("Colors")) or [],
            esc(),
            *text("9"),
            enter(),
            lambda t: self.assertIsNotNone(t.screen.find("There are no failures saved")) or [],
            *text("10"),
            enter(),
            lambda t: self.assertIsNotNone(t.screen.find("tests/run.py")) or [],
            enter(),
            esc(),
            *text("exit"),
            enter(),
        )

    def test_the_groups_of_tests_are_the_files(self):
        with (
            mock.patch.object(tools_menu.ui, "menu", side_effect=["1", "0"]) as asked,
            mock.patch.object(tools_menu, "run_tests") as ran,
        ):
            tools_menu.run_groups()
        ran.assert_called_once_with(["test_branches"])
        self.assertGreater(len(asked.call_args[0][0]), 20)
        files = {path.stem.removeprefix("test_") for path in tools_menu.TESTS.glob("test_*.py")}
        self.assertEqual({name for name in files if not i18n.has(f"tests.{name}")}, set())


if __name__ == "__main__":
    unittest.main()
