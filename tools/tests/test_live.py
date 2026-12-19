"""The tests seen live: the events a test program writes, the dots of each group, and the helper that runs a
project's own tests (on a temporary project, with the Python running these tests)."""
import json
import queue
import subprocess
import sys
import unittest

from support import TempRepo, UITestCase
from menu.project import runner
from menu.tools import live_tests as L
from menu.ui import style
from menu.ui.text import strip_ansi

FAILING_PROJECT = {
    "calc.py": "def suma(a, b):\n    return a + b\n",
    "tests/test_calc.py": ("import unittest\nimport calc\n\n\nclass Calc(unittest.TestCase):\n"
                           "    def test_suma(self):\n        self.assertEqual(calc.suma(2, 2), 4)\n\n"
                           "    def test_resta(self):\n        self.assertEqual(calc.suma(2, -2), 1)\n"),
    "tests/test_otro.py": ("import unittest\n\n\nclass Otro(unittest.TestCase):\n"
                           "    def test_nada(self):\n        pass\n"),
}


def run_helper(folder, *extra):
    result = subprocess.run([sys.executable, str(runner.LIVE_HELPER), "tests", "tests", *extra], cwd=folder,
                            capture_output=True, text=True, encoding="utf-8")
    events = [json.loads(line[len(L.PREFIX):]) for line in result.stdout.splitlines() if line.startswith(L.PREFIX)]
    return result, events


class LiveRunTests(unittest.TestCase):
    def test_events_build_the_groups_and_other_lines_are_kept_as_output(self):
        run = L.LiveRun()
        for line in ['@orbit {"kind": "plan", "groups": [{"key": "git", "name": "Menú de Git", "count": 2}]}',
                     "una línea cualquiera",
                     '..@orbit {"kind": "result", "id": "c", "group": "git", "outcome": "ok"}',
                     '@orbit {"kind": "result", "id": "a", "group": "git", "outcome": "ok"}',
                     '@orbit {"kind": "result", "id": "b", "group": "git", "outcome": "fail", "reason": "x"}',
                     '@orbit {"kind": "done", "seconds": 1.5}']:
            run.feed(line)
        self.assertEqual((run.total(), run.done(), run.seconds), (3, 3, 1.5))
        self.assertEqual([f["id"] for f in run.failures], ["b"])
        self.assertEqual(run.output, ["una línea cualquiera", ".."])

    def test_many_tests_share_dots_and_a_failure_is_never_hidden(self):
        self.addCleanup(style.set_enabled, style.enabled())
        style.set_enabled(True)
        group = L.Group("git", "Git", 100, ["ok"] * 57 + ["fail"] + ["ok"] * 2)
        drawn = L.dots(group, 10)
        plain = strip_ansi(drawn)
        self.assertEqual(len(plain), 10)
        self.assertEqual(plain.count("○"), 4)            # 40 tests still to run
        self.assertIn(style.red("●"), drawn)              # the red one is there
        self.assertEqual(strip_ansi(L.dots(L.Group("a", "A", 3, ["ok"]), 20)), "●○○")


class ProjectHelperTests(unittest.TestCase):
    def setUp(self):
        self.project = TempRepo(init=False)
        self.addCleanup(self.project.cleanup)
        for name, content in FAILING_PROJECT.items():
            self.project.write(name, content)

    def test_a_projects_tests_send_their_plan_results_and_where_they_failed(self):
        result, events = run_helper(self.project.path)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(all(line.startswith(L.PREFIX) for line in result.stdout.splitlines()))
        plan = next(e for e in events if e["kind"] == "plan")
        self.assertEqual({g["key"]: g["count"] for g in plan["groups"]}, {"test_calc": 2, "test_otro": 1})
        [failure] = [e for e in events if e.get("outcome") == "fail"]
        self.assertEqual(failure["id"], "test_calc.Calc.test_resta")
        self.assertEqual((failure["file"].replace("\\", "/"), failure["line"]), ("tests/test_calc.py", 10))
        self.assertIn("0 != 1", failure["reason"])
        self.assertEqual(events[-1]["kind"], "done")
        self.assertIn("FAILED", result.stderr)  # unittest's own output is still there

    def test_a_tests_package_groups_by_file_too(self):
        self.project.write("tests/__init__.py", "")
        result = subprocess.run([sys.executable, str(runner.LIVE_HELPER), "tests", "."], cwd=self.project.path,
                                capture_output=True, text=True, encoding="utf-8")
        plan = next(json.loads(line[len(L.PREFIX):]) for line in result.stdout.splitlines() if '"plan"' in line)
        self.assertEqual(sorted(g["key"] for g in plan["groups"]), ["test_calc", "test_otro"])

    def test_one_test_can_run_alone(self):
        result, events = run_helper(self.project.path, "test_calc.Calc.test_suma")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([e["id"] for e in events if e["kind"] == "result"], ["test_calc.Calc.test_suma"])

    def test_no_tests_ends_with_code_5(self):
        empty = TempRepo(init=False)
        self.addCleanup(empty.cleanup)
        (empty.path / "tests").mkdir()
        result, _ = run_helper(empty.path)
        self.assertEqual(result.returncode, 5)


class LiveScreenTests(UITestCase):
    def screen_after(self, events, finished=True):
        source = queue.Queue()
        for event in events:
            source.put((L.PREFIX + json.dumps(event), True))
        if finished:
            source.put(None)
        screen = L.LiveTestsScreen("Tests de Demo", source)
        screen.tick(0)
        return screen

    def test_a_group_still_running_shows_its_progress(self):
        screen = self.screen_after([{"kind": "plan", "groups": [{"key": "a", "name": "Piezas", "count": 4}]},
                                    {"kind": "result", "id": "x", "group": "a", "outcome": "ok"}], finished=False)
        text = strip_ansi("\n".join(screen.render(80, 24).lines))
        self.assertIn("◐ Piezas", text)
        self.assertIn("●○○○", text)
        self.assertIn("1/4", text)
        self.assertIn("Terminar proceso", text)

    def test_up_and_down_go_through_the_failures(self):
        from support import key
        failures = [{"kind": "result", "id": f"t{i}", "group": "a", "outcome": "fail", "description": f"falla {i}"}
                    for i in (1, 2)]
        screen = self.screen_after([{"kind": "plan", "groups": [{"key": "a", "name": "A", "count": 2}]}, *failures])
        self.assertIn("falla 1", strip_ansi("\n".join(screen.render(80, 24).lines)))
        screen.on_key(key("down"))
        text = strip_ansi("\n".join(screen.render(80, 24).lines))
        self.assertIn("falla 2", text)
        self.assertIn("fallo 2 de 2", text)


if __name__ == "__main__":
    unittest.main()
