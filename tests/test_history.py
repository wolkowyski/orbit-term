"""The history as a picture: the rails, the timeline ribbon and the screen that joins them."""

import unittest
from unittest import mock

from support import GIT, GitTestCase, assert_on_screen, char, enter, esc, key, on_text, wait_for

from orbit.git import graph, history, history_screen


def drawn(cells):
    return "".join(char for char, _ in cells).rstrip()


class RailsTests(unittest.TestCase):
    def test_a_branch_that_parts_and_is_merged(self):
        rows = graph.build([("m", ["a2", "b1"]), ("b1", ["a1"]), ("a2", ["a1"]), ("a1", [])])
        self.assertEqual(drawn(rows[0].cells), "●")
        self.assertEqual(drawn(rows[0].below), "├─╮")
        self.assertEqual(drawn(rows[1].cells), "│ ●")
        self.assertEqual(drawn(rows[2].cells), "● │")
        self.assertEqual(drawn(rows[3].above), "├─╯")
        self.assertEqual(drawn(rows[3].cells), "●")

    def test_three_lines_meeting_in_one_commit(self):
        rows = graph.build([("x", ["z"]), ("y", ["z"]), ("w", ["z"]), ("z", [])])
        self.assertEqual(drawn(rows[3].above), "├─┴─╯")
        self.assertEqual(graph.width_of(rows), 6)  # two columns per line of work

    def test_a_straight_history_is_one_line(self):
        rows = graph.build([("c", ["b"]), ("b", ["a"]), ("a", [])])
        self.assertEqual([drawn(r.cells) for r in rows], ["●", "●", "●"])
        self.assertFalse(any(r.above or r.below for r in rows))


class RibbonTests(unittest.TestCase):
    def test_days_dots_tags_and_the_mark_of_the_chosen_commit(self):
        day = 86400
        now = 1_800_000_000.0
        points = [
            graph.Point(now, True),
            graph.Point(now - 2 * day, True, ("v1.0",)),
            graph.Point(now - day, False),
            graph.Point(now - 4 * day, True),
        ]
        rows = [
            drawn(r)
            for r in graph.ribbon(
                points, 50, selected=0, now=now, day_names=["L", "M", "X", "J", "V", "S", "D"], today_name="hoy"
            )
        ]
        self.assertEqual(len(rows), 4)
        self.assertIn("hoy", rows[0])
        self.assertEqual(rows[1].count("●"), 3)
        self.assertEqual(rows[2].count("●"), 1)  # the commit of another branch, on its own row
        self.assertIn("◆v1.0", rows[3])
        self.assertEqual(rows[3].rstrip()[-1], "▲")  # under the newest commit, the chosen one

    def test_a_tag_on_one_of_the_newest_commits_is_named_to_its_left(self):
        points = [graph.Point(1000.0), graph.Point(2000.0, tags=("v1.0",)), graph.Point(2000.0)]
        marks = [drawn(graph.ribbon(points, 30, selected=n)[-1]) for n in (0, 1, 2)]
        self.assertEqual(marks[0], "▲" + "v1.0◆".rjust(27))
        self.assertEqual(marks[1], "v1.0◆▲".rjust(28))
        self.assertEqual(marks[2], "v1.0◆ ▲".rjust(30))

    def test_a_history_of_years_says_the_year(self):
        now = 1_800_000_000.0
        for days, expected in ((60, r"^\d\d/\d\d "), (900, r"^\d\d/20\d\d ")):
            rows = graph.ribbon([graph.Point(now - days * 86400), graph.Point(now)], 60, now=now)
            self.assertRegex(drawn(rows[0]), expected)

    def test_the_first_days_of_1970_are_drawn(self):
        rows = graph.ribbon([graph.Point(0.0), graph.Point(5 * 86400.0)], 60, day_names=tuple("LMXJVSD"))
        self.assertGreaterEqual(len(drawn(rows[0]).split()), 5)

    def test_commits_made_close_together_are_still_apart(self):
        points = [graph.Point(1000.0 + i) for i in range(5)]
        self.assertEqual(sorted(graph.spread(points, 1000.0, 2_000_000.0, 40).values()), [0, 2, 4, 6, 8])
        points = [graph.Point(2_000_000.0 - i) for i in range(5)]
        self.assertEqual(sorted(graph.spread(points, 1000.0, 2_000_000.0, 40).values()), [31, 33, 35, 37, 39])


@unittest.skipIf(GIT is None, "Git is not installed")
class HistoryScreenTests(GitTestCase):
    columns, rows = 120, 30

    def setUp(self):
        super().setUp()
        self.repo.commit("a.txt", "dos\n", "segundo")
        self.repo.git("checkout", "-q", "-b", "idea")
        self.repo.commit("idea.txt", "x\n", "una idea")
        self.repo.git("checkout", "-q", "main")
        self.repo.commit("b.txt", "b\n", "tercero")
        self.repo.git("merge", "-q", "--no-edit", "idea")
        self.repo.git("tag", "v0.2", "HEAD~1")

    def test_rails_tags_branches_and_the_files_of_the_chosen_commit(self):
        self.act(
            history.show_history,
            assert_on_screen("├─╮"),
            assert_on_screen("├─╯"),
            assert_on_screen("tercero ◆ v0.2"),
            assert_on_screen("una idea (idea)"),
            assert_on_screen("+ idea.txt +1"),
            key("down"),
            key("down"),
            assert_on_screen("+ b.txt +1"),
            esc(),
        )

    def test_enter_shows_the_changes_and_comes_back(self):
        self.act(
            history.show_history,
            key("down"),
            key("down"),
            enter(),
            wait_for("diff --git a/b.txt"),
            esc(),
            assert_on_screen("Historial"),
            esc(),
        )

    def test_the_end_of_the_list_brings_older_commits(self):
        self.repo.git("branch", "-q", "-D", "idea")  # with a single tip, commits of the same second keep their order
        self.repo.git("tag", "-d", "v0.2")
        self.repo.commit("c.txt", "c\n", "cuarto")
        self.repo.commit("d.txt", "d\n", "quinto")
        with mock.patch.object(history_screen, "BATCH", 2):
            self.act(
                history.show_history,
                key("end"),
                assert_on_screen("+ c.txt +1"),  # the marked one is still the same
                enter(),
                wait_for("diff --git a/c.txt"),
                esc(),
                assert_on_screen("+ c.txt +1"),
                *[key("end")] * 4,
                assert_on_screen("+ a.txt +1"),
                esc(),
            )

    def test_go_back_to_a_commit_from_the_history(self):
        self.act(
            history.show_history,
            key("end"),
            on_text("Volver acá"),
            assert_on_screen("primero"),
            esc(),
            char("s"),
            wait_for("Listo. Para regresar"),
            enter(),
            assert_on_screen("Historial"),
            esc(),
        )
        self.assertIn("Volver al estado de", self.log()[0])
        self.assertEqual((self.repo.path / "a.txt").read_text(), "uno\n")

    def test_a_commit_of_another_branch_cannot_be_the_way_back(self):
        self.repo.git("reset", "-q", "--hard", "HEAD~1")  # «una idea» is now only in the branch idea
        self.act(
            history.show_history,
            assert_on_screen("una idea"),
            on_text("una idea"),
            char("v"),
            assert_on_screen("no es de esta rama"),
            enter(),
            esc(),
        )

    def test_commits_not_uploaded_are_marked(self):
        import shutil
        import tempfile
        from pathlib import Path

        remote = Path(tempfile.mkdtemp(prefix="remoto "))
        self.addCleanup(shutil.rmtree, remote, True)
        self.repo.git("init", "-q", "--bare", str(remote))
        self.repo.git("remote", "add", "origin", str(remote))
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.repo.commit("c.txt", "c\n", "nuevo")
        self.act(history.show_history, assert_on_screen("nuevo (main) ↑ sin subir"), esc())

    def test_a_narrow_window_puts_the_details_under_the_list(self):
        self.act(
            history.show_history,
            assert_on_screen("Ver cambios"),
            assert_on_screen("+ idea.txt"),
            esc(),
            columns=80,
            rows=30,
        )


if __name__ == "__main__":
    unittest.main()
