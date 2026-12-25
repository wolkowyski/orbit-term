"""The tests seen live: what each tool writes becomes the same groups, dots and failures. The outputs of the tools are
real ones, copied from their runs."""

import json
import os
import queue
import subprocess
import sys
import unittest

from support import FakeTerminal, TempRepo, UITestCase, key, let_it_run

from orbit.project import live_tests as L
from orbit.project import runner
from orbit.project.live_run import PREFIX, Group, LiveRun
from orbit.stacks import TEST, Task
from orbit.ui import programs, style
from orbit.ui.text import strip_ansi

CARGO = """   Compiling demo v0.1.0 (C:\\demo)
     Running unittests src/lib.rs (target/debug/deps/demo-0a1b)

running 3 tests
test tests::suma ... ok
test tests::lento ... ignored
test tests::resta ... FAILED

failures:

---- tests::resta stdout ----

thread 'tests::resta' (4242) panicked at src/lib.rs:14:9:
assertion `left == right` failed
  left: 4
 right: 5
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace


failures:
    tests::resta

test result: FAILED. 1 passed; 1 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests demo

running 0 tests
"""
GO = [
    {"Action": "start", "Package": "ex.com/app/calc"},
    {"Action": "run", "Package": "ex.com/app/calc", "Test": "TestSuma"},
    {"Action": "output", "Package": "ex.com/app/calc", "Test": "TestSuma", "Output": "--- PASS: TestSuma (0.00s)\n"},
    {"Action": "pass", "Package": "ex.com/app/calc", "Test": "TestSuma", "Elapsed": 0},
    {
        "Action": "output",
        "Package": "ex.com/app/calc",
        "Test": "TestResta/negativos",
        "Output": "    calc_test.go:12: quería 5 y salió 4\n",
    },
    {"Action": "fail", "Package": "ex.com/app/calc", "Test": "TestResta/negativos", "Elapsed": 0},
    {"Action": "fail", "Package": "ex.com/app/calc", "Test": "TestResta", "Elapsed": 0},
    {"Action": "fail", "Package": "ex.com/app/calc", "Elapsed": 0.01},
]
JEST = """FAIL src/calc.test.js
  calc
    ✓ suma (2 ms)
    ✕ resta (3 ms)

  ● calc › resta

    expect(received).toBe(expected) // Object.is equality

      at Object.<anonymous> (src/calc.test.js:9:20)
"""
NODE = """▶ calc
  ✔ suma (0.4ms)
  ✖ resta (0.9ms)
✖ calc (2.1ms)
ℹ tests 2

✖ failing tests:

test at test/calc.test.js:7:3
✖ resta (0.9ms)
  AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:
"""
VITEST = """ RUN  v5.1.2 C:/demo

 ✓ src/uno.test.js > suma 1ms
 × src/dos.test.js > calc > resta 5ms
   → expected 1 to be 2 // Object.is equality

 FAIL  src/dos.test.js > calc > resta
AssertionError: expected 1 to be 2 // Object.is equality

 ❯ src/dos.test.js:3:11
"""


def fed(tool, lines):
    run = LiveRun(tool, "ex.com/app")
    for line in lines:
        run.feed(line)
    run.end()
    return run


class ReadersTests(unittest.TestCase):
    def test_cargo(self):
        run = fed("cargo", CARGO.splitlines())
        self.assertEqual(
            [(g.key, g.count, g.results) for g in run.groups.values()], [("src/lib.rs", 3, ["ok", "skip", "fail"])]
        )
        [failure] = run.failures
        self.assertEqual((failure["id"], failure["file"], failure["line"]), ("tests::resta", "src/lib.rs", 14))
        self.assertEqual(failure["reason"], "assertion `left == right` failed")
        self.assertFalse(run.cut_short())

    def test_go(self):
        run = fed("go", map(json.dumps, GO))
        self.assertEqual([(g.key, g.results) for g in run.groups.values()], [("calc", ["ok", "fail"])])
        [failure] = run.failures
        self.assertEqual(
            (failure["id"], failure["file"], failure["line"], failure["reason"]),
            ("ex.com/app/calc.TestResta", "calc/calc_test.go", 12, "quería 5 y salió 4"),
        )
        self.assertIn("--- PASS: TestSuma (0.00s)", run.output)  # what is read is Go's text, not its JSON

    def test_go_that_does_not_compile(self):
        run = fed(
            "go",
            map(
                json.dumps,
                [
                    {
                        "Action": "build-output",
                        "ImportPath": "app [app.test]",
                        "Output": "./a_test.go:3:5: undefined: x\n",
                    },
                    {"Action": "fail", "Package": "app", "Elapsed": 0},
                ],
            ),
        )
        self.assertEqual([(f["id"], f["file"], f["line"]) for f in run.failures], [("app", "./a_test.go", 3)])

    def test_javascript(self):
        for output, passed, failed, file, line in (
            (JEST, 1, "resta", "src/calc.test.js", 9),
            (NODE, 1, "resta", "test/calc.test.js", 7),
            (VITEST, 1, "calc > resta", "src/dos.test.js", 3),
        ):
            run = fed("checks", output.splitlines())
            results = [r for g in run.groups.values() for r in g.results]
            self.assertEqual((results.count("ok"), results.count("fail")), (passed, 1), output)
            self.assertEqual([(f["description"], f["file"], f["line"]) for f in run.failures], [(failed, file, line)])

    def test_the_lines_of_orbit_and_the_ones_of_the_program(self):
        run = fed(
            "",
            [
                '@orbit {"kind": "plan", "groups": [{"key": "git", "count": 2}]}',
                "una línea \033[2Jcualquiera",
                '..@orbit {"kind": "result", "id": "c", "group": "git", "outcome": "ok"}',
                "@orbit roto",
                '@orbit {"kind": "result", "id": "b", "group": "git", "outcome": "fail", "reason": "\\u001b[2Jx"}',
                '@orbit {"kind": "done"}',
            ],
        )
        self.assertEqual((run.total(), run.done()), (2, 2))
        self.assertEqual(run.output, ["una línea cualquiera", "..", "@orbit roto"])
        self.assertEqual(run.failures[0]["reason"], "x")


PROJECT = {
    "calc.py": "def suma(a, b):\n    return a + b\n",
    "tests/test_calc.py": (
        "import unittest\nimport calc\n\n\nclass Calc(unittest.TestCase):\n"
        "    def test_suma(self):\n        self.assertEqual(calc.suma(2, 2), 4)\n\n"
        "    def test_resta(self):\n        self.assertEqual(calc.suma(2, -2), 1)\n"
    ),
}


class UnittestHelperTests(unittest.TestCase):
    """The helper that runs a project's unittest tests, with the Python running these ones."""

    def run_helper(self, files, *extra, top="tests"):
        project = TempRepo(init=False)
        self.addCleanup(project.cleanup)
        for name, content in files.items():
            project.write(name, content)
        project.write("tests/leeme.txt", "")
        done = subprocess.run(
            [sys.executable, str(runner.UNITTEST_HELPER), "tests", top, *extra],
            cwd=project.path,
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        return fed("", done.stdout.splitlines()), done

    def test_the_plan_the_results_and_where_it_failed(self):
        run, done = self.run_helper(PROJECT)
        self.assertEqual((done.returncode, run.total(), run.done()), (1, 2, 2), done.stderr)
        [failure] = run.failures
        self.assertEqual(
            (failure["id"], failure["file"].replace("\\", "/"), failure["line"]),
            ("test_calc.Calc.test_resta", "tests/test_calc.py", 10),
        )
        self.assertIn("0 != 1", failure["reason"])
        self.assertIn("FAILED", done.stderr)  # unittest's own output is still there

    def test_a_tests_package_and_one_test_alone(self):
        run, _ = self.run_helper({**PROJECT, "tests/__init__.py": ""}, top=".")
        self.assertEqual(list(run.groups), ["test_calc"])
        run, done = self.run_helper(PROJECT, "test_calc.Calc.test_suma")
        self.assertEqual((done.returncode, run.done()), (0, 1))

    def test_no_tests_ends_with_code_5(self):
        self.assertEqual(self.run_helper({})[1].returncode, 5)

    def test_a_part_of_a_test_that_fails_makes_it_fail(self):
        """Old: with subTest() the screen said that everything passed."""
        run, done = self.run_helper(
            {
                "tests/test_a.py": (
                    "import unittest\nclass T(unittest.TestCase):\n    def test_partes(self):\n        for i in range(4):\n"
                    "            with self.subTest(i=i):\n                self.assertEqual(i % 2, 0)\n"
                )
            }
        )
        self.assertEqual((done.returncode, run.total(), run.done(), len(run.failures)), (1, 1, 1, 1))

    def test_tests_that_crash_the_program_are_told(self):
        """Old: if the program closed half way, the screen said that all the tests had passed."""
        run, _ = self.run_helper(
            {
                "tests/test_a.py": (
                    "import os, unittest\nclass T(unittest.TestCase):\n    def test_1(self): pass\n"
                    "    def test_2(self): os._exit(3)\n    def test_3(self): pass\n"
                )
            }
        )
        self.assertTrue(run.cut_short())
        self.assertEqual((run.done(), run.total()), (1, 3))

    def test_a_file_that_cannot_be_imported_and_a_failed_setup_say_whose_they_are(self):
        run, _ = self.run_helper(
            {
                "tests/test_a.py": "import no_existe\n",
                "tests/test_b.py": (
                    "import unittest\nclass T(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
                    "        raise ValueError('sin base')\n    def test_1(self): pass\n"
                ),
            }
        )
        self.assertEqual(sorted((f["group"], f["file"]) for f in run.failures), [("test_a", ""), ("test_b", "")])


class PytestPluginTests(unittest.TestCase):
    def test_the_plugin_with_the_reports_of_pytest(self):
        """pytest may not be installed here: its reports are imitated, with the same names."""
        script = (
            "import sys; sys.path.insert(0, sys.argv[1]); import orbit_live as o; from types import SimpleNamespace as F\n"
            "a = 'tests/test_a.py::test_uno'; b = 'tests/test_a.py::test_dos'\n"
            "o.pytest_collection_finish(F(items=[F(nodeid=a), F(nodeid=b)]))\n"
            "print('.', end='', flush=True)\n"
            "o.pytest_runtest_logreport(F(nodeid=a, when='call', passed=True, failed=False, skipped=False))\n"
            "crash = F(reprcrash=F(message='assert 1 == 2\\n + where', path='x', lineno=9), reprtraceback=F(reprentries=["
            "F(reprfileloc=F(path='tests/test_a.py', lineno=7)), F(reprfileloc=F(path='lib.py', lineno=9))]))\n"
            "o.pytest_runtest_logreport(F(nodeid=b, when='call', passed=False, failed=True, skipped=False, longrepr=crash,"
            " location=('tests/test_a.py', 3, 'test_dos')))\n"
            "o.pytest_sessionfinish(None)\n"
        )
        done = subprocess.run(
            [sys.executable, "-c", script, str(runner.PYTEST_PLUGIN)], capture_output=True, encoding="utf-8"
        )
        run = fed("pytest", done.stdout.splitlines())
        self.assertEqual((run.total(), run.done(), run.told_the_end), (2, 2, True), done.stderr)
        self.assertEqual(
            [(f["file"], f["line"], f["reason"]) for f in run.failures], [("tests/test_a.py", 7, "assert 1 == 2")]
        )


class CommandTests(unittest.TestCase):
    """What is asked of each tool, for all the tests and for one alone."""

    def test_one_line_per_test_and_one_test_alone(self):
        for tool, command, everything, only, one in (
            (
                "vitest",
                ["npm", "run", "test"],
                "npm run test -- --reporter=verbose",
                "src/a.test.js::calc > resta",
                "npm run test -- --reporter=verbose src/a.test.js -t resta",
            ),
            (
                "jest",
                ["pnpm", "run", "test"],
                "pnpm run test --verbose",
                "tests::suma",
                "pnpm run test --verbose -t suma",
            ),
            (
                "cargo",
                ["cargo", "test"],
                "cargo test --no-fail-fast",
                "tests::suma",
                "cargo test tests::suma -- --exact",
            ),
            (
                "go",
                ["go", "test", "-json", "./..."],
                "go test -json ./...",
                "ex.com/app/calc.TestSuma",
                "go test -json -run ^TestSuma$ ex.com/app/calc",
            ),
            (
                "pytest",
                ["python", "-m", "pytest"],
                "python -m pytest -p orbit_live",
                "a.py::test_b",
                "python -m pytest -p orbit_live a.py::test_b",
            ),
        ):
            task = Task("test", command, TEST, live=tool)
            self.assertEqual(" ".join(runner._live_command(task).command), everything)
            self.assertEqual(" ".join(runner._live_command(task, only).command), one)


class LiveScreenTests(UITestCase):
    def screen_after(self, events, finished=True, tool="", **options):
        source = queue.Queue()
        for event in events:
            source.put((PREFIX + json.dumps(event), True))
        if finished:
            source.put(None)
        self.session()
        screen = L.LiveTestsScreen("npm test", source, LiveRun(tool), **options)
        screen.tick(0)
        return screen

    def shown(self, screen, columns=90):
        return strip_ansi("\n".join(screen.render(columns, 24).lines))

    def test_a_group_still_running_shows_its_progress(self):
        text = self.shown(
            self.screen_after(
                [
                    {"kind": "plan", "groups": [{"key": "a", "name": "Piezas", "count": 4}]},
                    {"kind": "result", "id": "x", "group": "a", "outcome": "ok"},
                ],
                finished=False,
            )
        )
        for piece in ("◐ Piezas", "●○○○", "1/4", "Terminar proceso"):
            self.assertIn(piece, text)

    def test_the_failures_one_by_one_and_what_can_be_done_with_them(self):
        failures = [
            {
                "kind": "result",
                "id": f"t{i}",
                "group": "a",
                "outcome": "fail",
                "description": f"falla {i}",
                "file": "a.py",
                "line": i,
            }
            for i in (1, 2)
        ]
        opened = []
        screen = self.screen_after(
            [{"kind": "plan", "groups": [{"key": "a", "count": 2}]}, *failures],
            tool="pytest",
            open_failure=lambda f: opened.append(f["line"]) or "Abierto",
        )
        self.assertIn("falla 1", self.shown(screen))
        screen.on_key(key("down"))
        self.assertIn("fallo 2 de 2", self.shown(screen))
        screen.press("open")
        self.assertEqual(opened, [2])
        screen.press("one")
        self.assertEqual(screen.result, ("again", "t2"))

    def test_many_tests_share_dots_and_a_failure_is_never_hidden(self):
        group = Group("git", "Git", 100, ["ok"] * 57 + ["fail"] + ["ok"] * 2)
        drawn = L.dots(group, 10)
        self.assertEqual(len(strip_ansi(drawn)), 10)
        self.assertEqual(strip_ansi(drawn).count("○"), 4)  # 40 tests still to run
        self.assertIn(style.red("●"), drawn)
        self.assertEqual(strip_ansi(L.dots(Group("a", "A", 3, ["ok"]), 20)), "●○○")


class OutputTests(UITestCase):
    """Reading what a program writes while it runs."""

    def program(self, code):
        return programs.start([sys.executable, "-u", "-c", code], os.getcwd())

    def test_keys_are_attended_while_a_program_never_stops_writing(self):
        """Old: with an endless output the screen did not read the keyboard, so nothing could stop the program."""
        import time

        from support import esc

        process = self.program("import itertools\nfor i in itertools.count(): print('línea', i)")
        began = time.monotonic()

        def after_a_second(terminal):
            if time.monotonic() - began < 1:
                terminal.script.insert(0, after_a_second)
                return let_it_run(FakeTerminal())
            return [esc()]

        session = self.session(after_a_second)
        read = self.terminal.read
        self.terminal.read = lambda timeout=None: read(None)  # like a real one, it also answers when asked in a hurry
        self.assertTrue(session.watch_process(process))
        self.assertIsNotNone(process.poll())
        self.assertLess(time.monotonic() - began, 10)
        self.assertLessEqual(len(session.transcript.lines), 50_001)

    def test_half_a_line_is_shown_and_other_alphabets_are_read(self):
        source = programs.read_output(
            self.program(
                "import sys, time; w = sys.stdout.buffer.write; w('¿Seguro? '.encode()); sys.stdout.flush(); time.sleep(0.3);"
                "w('sí\\r\\n'.encode()); w(b'\\xa4\\n' if sys.platform == 'win32' else 'ñ\\n'.encode())"
            )
        )
        items = list(iter(source.get, None))
        self.assertEqual(items[0], ("¿Seguro? ", False))
        self.assertIn(("¿Seguro? sí", True), items)
        self.assertEqual(items[-1][0], "ñ" if os.name != "nt" else b"\xa4".decode("oem"))

    def test_stopping_a_program_stops_what_it_started(self):
        import time

        process = self.program(
            "import subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "print(child.pid, flush=True); time.sleep(60)"
        )
        source = programs.read_output(process)
        child = int(source.get()[0])
        programs.stop(process)
        for _ in range(50):
            if not self._alive(child):
                return
            time.sleep(0.1)
        self.fail("the program it had started is still running")

    @staticmethod
    def _alive(pid):
        if os.name == "nt":
            listing = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True).stdout
            return str(pid).encode() in listing
        try:
            with open(f"/proc/{pid}/stat") as stat:
                return stat.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            pass
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


if __name__ == "__main__":
    unittest.main()
