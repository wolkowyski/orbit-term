"""Everything fits in every usual window: no fixed text is cut, no button is left alone in a row, and the first screen is
in the middle, with its logo."""

import re
import unittest

from support import FakeTerminal, Inspector, ProgramTestCase, TempRepo, UITestCase, char, ctrl, enter, esc, key, text

from orbit import actions, app, home, i18n
from orbit.core import project as P
from orbit.core import store
from orbit.ui import buttons, style
from orbit.ui.text import strip_ansi, width

COLUMNS, ROWS = (60, 80, 100, 120, 200), (20, 30, 50)


class WindowsTests(ProgramTestCase):
    """A walk through the menus in every size, in both languages."""

    WALK = [
        *[key("down")] * 3,
        key("right"),
        key("up"),
        key("home"),
        enter(),
        *[key("down")] * 9,
        key("home"),
        char(" "),
        *[key("right"), key("down")] * 3,
        char(" "),
        *text("8"),
        enter(),
        *[key("right"), key("down")] * 6,
        *text("branch"),
        esc(),
        esc(),
        *text("9"),
        enter(),
        esc(),
        *text("12"),
        enter(),
        *[key("right"), key("down")] * 4,
        esc(),
        ctrl("k"),
        *text("branch"),
        esc(),
        esc(),
        key("f1"),
        esc(),
        esc(),
    ]

    def walk(self, projects):
        """The menus of the program, and then the settings and the tools, by their name."""
        names = {name: [*text(i18n.t(f"list.{name}")), enter()] for name in home.OPTIONS}
        inside = [
            *names["settings"],
            *[key("down")] * 8,
            *text(i18n.t("main.theme")),
            enter(),
            key("down"),
            esc(),
            esc(),
        ]
        inside += [*names["tools"], *[key("down")] * 4, esc()]
        inside += [*names["take_out"], key("down"), esc()]
        return [*(self.WALK if projects else []), *inside, *names["exit"]]

    def run_in(self, columns, rows, projects):
        with Inspector() as inspector:
            terminal = FakeTerminal(self.walk(projects), columns, rows)
            app.main(terminal_factory=lambda: terminal)
        return inspector

    def fixed_texts(self, language):
        """The names of the options, that have to be whole wherever they are."""
        i18n.load(language)
        names = [i18n.t(f"list.{name}") for name in home.OPTIONS]
        names += [action.name() for action in actions.offered() if not action.id.startswith("settings:edit")]
        return [name for name in names if len(name) > 8 and not name.endswith("…")]

    def check(self, language, projects, sizes):
        import os

        os.environ["ORBIT_LANG"] = language
        self.addCleanup(os.environ.__setitem__, "ORBIT_LANG", "es")
        names = self.fixed_texts(language)
        for columns, rows in sizes:
            seen = self.run_in(columns, rows, projects)
            where = (language, projects, columns, rows)
            self.assertEqual(seen.too_wide()[:1], [], where)
            said = seen.said()
            for name in names:
                cut = [part for size in range(5, len(name)) if (part := name[:size].rstrip() + "…") in said]
                self.assertEqual(cut[:1], [], (*where, name))
            helps = strip_ansi(style.help_line())
            without = [frame for _, frame in seen.frames if helps not in strip_ansi("".join(frame[-8:]))]
            help_screen = [frame for frame in without if i18n.t("help.title") in strip_ansi("".join(frame))]
            self.assertEqual(len(without), len(help_screen), where)  # the only one that does not say it is the help

    def test_every_size_with_a_repository(self):
        repo = TempRepo(commits=[("package.json", '{"scripts": {"dev": "vite", "test": "vitest"}}', "first")])
        self.addCleanup(repo.cleanup)
        repo.write("b.txt", "change")
        self.add_project("With Git", repo.path)
        self.add_project("Without Git")
        for language in ("es", "en"):
            self.check(language, 2, [(columns, rows) for columns in COLUMNS for rows in ROWS])

    def test_every_size_with_none_one_and_forty_projects(self):
        for language in ("es", "en"):
            self.check(language, 0, [(columns, rows) for columns in COLUMNS for rows in ROWS])
        self.add_project("Only one")
        self.check("es", 1, [(columns, rows) for columns in COLUMNS for rows in ROWS])
        for n in range(39):
            self.add_project(f"A project with a rather long name, number {n}")
        self.check("en", 40, [(columns, rows) for columns in COLUMNS for rows in ROWS])

    def test_the_options_of_the_first_screen_are_whole(self):
        """Also with the mark on each one and in windows between the usual sizes."""
        for language in ("es", "en"):
            i18n.load(language)
            names = [i18n.t(f"list.{name}") for name in home.OPTIONS]
            for projects in (0, 1, 9, 40):
                P.projects = [store.new_project(f"P{n}", self.folder) for n in range(projects)]
                screen = home.HomeScreen(P.projects)
                for columns in (46, 50, 52, 57, *COLUMNS):
                    for option in range(len(names)):
                        screen.option = option
                        said = "\n".join(strip_ansi(line) for line in screen.render(columns, 30).lines)
                        missing = [name for name in names if not re.search(rf"[ ▌] {re.escape(name)}(\s|│)", said)]
                        self.assertEqual(missing, [], (language, projects, columns, option))

    def test_the_first_screen_is_centered_and_fills_the_window(self):
        """It was all against the top left corner, with the rest of the window empty."""
        for n in range(3):
            self.add_project(f"Project {n}")
        for columns in COLUMNS:
            for rows in ROWS:
                frame = home.HomeScreen(P.projects).render(columns, rows)
                lines = [strip_ansi(line) for line in frame.lines]
                self.assertLessEqual(len(lines), rows)
                edges = {width(line.rstrip()) for line in lines if line.rstrip()[-1:] in ("│", "╮", "╯", "┤", "┃")}
                self.assertEqual(len(edges), 1, (columns, rows))  # every row of every card ends in the same column
                used = [n for n, line in enumerate(lines) if line.strip()]
                left = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
                right = columns - 1 - max(width(line.rstrip()) for line in lines)
                self.assertLessEqual(abs(left - right), 1, (columns, rows))
                self.assertLessEqual(abs(used[0] - (rows - 1 - used[-1])), 2, (columns, rows))

    def test_the_logo_is_always_there(self):
        for projects in (0, 1, 40):
            P.projects = [store.new_project(f"P{n}", self.folder) for n in range(projects)]
            for columns in COLUMNS:
                for rows in ROWS:
                    lines = [strip_ansi(line) for line in home.HomeScreen(P.projects).render(columns, rows).lines]
                    drawn = any("▀▀██▀▀" in line for line in lines)
                    self.assertTrue(drawn or any("Orbit  v" in line for line in lines), (projects, columns, rows))
                    if columns >= 100 and rows >= 30:
                        self.assertTrue(drawn, (projects, columns, rows))


class RowsOfButtonsTests(UITestCase):
    def test_no_button_is_left_alone_under_the_others(self):
        """«Salir» was alone in a second row."""
        i18n.load("es")
        labels = ["Commit (12)", "Mark all", "Open", "Undo (12)"]
        for columns in range(40, 120):
            rows = [row for row, _, _ in buttons.layout(labels, columns)]
            self.assertGreater(rows.count(rows[-1]), 1, columns)


if __name__ == "__main__":
    unittest.main()
