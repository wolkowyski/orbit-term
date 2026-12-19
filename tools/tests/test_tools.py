"""Herramientas: the test program (from a terminal and from the menu), its plain-words results and the list of
tests that failed last time. Uses small made-up test files in a temporary folder, never the real ones."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from support import ROOT, UITestCase, assert_on_screen, enter, esc, on_text, wait_for
from menu.tools import test_report as R
from menu.tools import tests_menu
from menu.ui.text import strip_ansi

RUNNER = ROOT / "tools" / "tests" / "run_tests.py"

FAKE_TESTS = '''
import unittest

class Example(unittest.TestCase):
    def test_passes(self):
        self.assertEqual(1 + 1, 2)

    def test_fails(self):
        self.assertIn("rama", ["main"])

    def test_breaks(self):
        raise ValueError("roto")
'''


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="tests falsos "))
        self.addCleanup(shutil.rmtree, self.folder, True)
        (self.folder / "test_example.py").write_text(FAKE_TESTS, encoding="utf-8")
        self.env = dict(os.environ, ORBIT_MENU_CONFIG=str(self.folder / "datos" / "proyectos.json"))

    def run_tests(self, *arguments):
        return subprocess.run([sys.executable, str(RUNNER), "--start-dir", str(self.folder), "--no-color",
                               *arguments], capture_output=True, text=True, encoding="utf-8", env=self.env,
                              cwd=ROOT, timeout=120)


class TerminalCommandTests(FolderTestCase):
    def test_results_in_plain_words_first_and_details_at_the_end(self):
        result = self.run_tests()
        self.assertEqual(result.returncode, 1)
        out = result.stdout
        self.assertIn("Fallaron 2 de 3 pruebas.", out)
        self.assertIn("Pasaron 1.", out)
        self.assertIn("Por qué: No apareció 'rama'.", out)
        self.assertIn("Por qué: El programa se detuvo con un error inesperado (ValueError).", out)
        plain, _, detail = out.partition("Detalle técnico")
        self.assertNotIn("Traceback", plain)
        self.assertIn("Traceback", detail)

    def test_failed_ones_are_remembered_and_can_be_repeated(self):
        self.run_tests()
        saved = json.loads((self.folder / "datos" / "tests" / "ultimos_fallos.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(saved["failed"]),
                         ["test_example.Example.test_breaks", "test_example.Example.test_fails"])
        again = self.run_tests("--failed")
        self.assertIn("Fallaron 2 de 2 pruebas.", again.stdout)

    def test_when_all_pass_failed_has_nothing_to_repeat(self):
        (self.folder / "test_example.py").write_text(
            "import unittest\nclass A(unittest.TestCase):\n    def test_ok(self):\n        pass\n", encoding="utf-8")
        result = self.run_tests()
        self.assertEqual(result.returncode, 0)
        self.assertIn("Pasó la única prueba. Todo funciona.", result.stdout)
        self.assertIn("No hay fallos guardados", self.run_tests("--failed").stdout)

    def test_list_and_unknown_group(self):
        listed = self.run_tests("--list").stdout
        for key, _, _ in R.GROUPS:
            self.assertIn(key, listed)
        wrong = self.run_tests("--group", "inventado")
        self.assertEqual(wrong.returncode, 2)
        self.assertIn("No conozco estos grupos: inventado", wrong.stdout)

    def test_json_report_for_the_menu(self):
        report_path = self.folder / "report.json"
        self.run_tests("--json", str(report_path))
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["total"], 3)
        self.assertEqual({item["kind"] for item in report["failed"]}, {"failure", "error"})


class ReasonTests(unittest.TestCase):
    def test_common_failures_become_plain_sentences(self):
        self.assertEqual(R.reason("failure", "AssertionError", "«Hacer commit» is not on screen:\n..."),
                         "En la pantalla no apareció «Hacer commit».")
        self.assertEqual(R.reason("failure", "AssertionError", "'a' != 'b'"), "Salió 'a', y se esperaba 'b'.")
        self.assertEqual(R.reason("failure", "AssertionError", "False is not true"),
                         "Algo que debía cumplirse no se cumplió.")
        self.assertEqual(R.reason("error", "ScriptExhausted", "x"),
                         "La pantalla se quedó esperando más teclas o clics: algo no terminó como debía.")
        self.assertEqual(R.reason("failure", "AssertionError", "algo raro"), "El resultado no fue el esperado.")

    def test_every_test_module_belongs_to_a_group(self):
        modules = {p.stem for p in (ROOT / "tools" / "tests").glob("test_*.py")}
        grouped = {m for _, _, names in R.GROUPS for m in names}
        self.assertEqual(modules - grouped, set())

    def test_every_test_has_a_description_in_spanish(self):
        import unittest as u
        suite = u.TestLoader().discover(str(ROOT / "tools" / "tests"), top_level_dir=str(ROOT / "tools" / "tests"))
        missing = []

        def walk(item):
            for test in item:
                if isinstance(test, u.TestSuite):
                    walk(test)
                elif not R.has(f"tests.descriptions.{test.id()}"):
                    missing.append(test.id())
        walk(suite)
        self.assertEqual(missing, [])


class ToolsMenuTests(UITestCase):
    """The Herramientas screens, with a stand-in for the test program that answers at once."""

    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(prefix="herramientas "))
        self.addCleanup(shutil.rmtree, self.folder, True)
        old_runner = tests_menu.RUNNER
        self.addCleanup(setattr, tests_menu, "RUNNER", old_runner)
        old_config = os.environ["ORBIT_MENU_CONFIG"]
        os.environ["ORBIT_MENU_CONFIG"] = str(self.folder / "datos" / "proyectos.json")
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", old_config)

    def stand_in(self, report, events=()):
        """A test program that writes the given events (and its report) at once."""
        script = self.folder / "falso_runner.py"
        lines = [f"@orbit {json.dumps(e, ensure_ascii=False)}" for e in events]
        script.write_text(textwrap.dedent(f'''
            import json, sys
            arguments = sys.argv[1:]
            for line in {lines!r}:
                print(line)
            with open(arguments[arguments.index("--json") + 1], "w", encoding="utf-8") as f:
                json.dump({report!r}, f)
            with open(r"{self.folder / 'argumentos.txt'}", "w", encoding="utf-8") as f:
                f.write(" ".join(arguments))
        '''), encoding="utf-8")
        tests_menu.RUNNER = script

    def arguments(self):
        return (self.folder / "argumentos.txt").read_text(encoding="utf-8").split()

    FAILED = [{"id": "test_git.X.test_y", "group": "git", "description": "Borrar una rama", "kind": "failure",
               "reason": "En la pantalla no apareció «Hecho».", "detail": "Traceback...",
               "file": "tools/tests/test_git.py", "line": 142}]
    EVENTS = [{"kind": "plan", "groups": [{"key": "git", "name": "Menú de Git", "count": 3}]},
              {"kind": "result", "id": "test_git.X.test_a", "group": "git", "outcome": "ok", "description": "a"},
              {"kind": "result", "id": "test_git.X.test_b", "group": "git", "outcome": "ok", "description": "b"},
              {"kind": "result", "id": "test_git.X.test_y", "group": "git", "outcome": "fail",
               "description": "Borrar una rama", "reason": "En la pantalla no apareció «Hecho».",
               "file": "tools/tests/test_git.py", "line": 142},
              {"kind": "done", "seconds": 0.5}]

    def test_run_all_shows_the_tests_live_and_then_the_results(self):
        self.stand_in({"total": 3, "failed": self.FAILED, "skipped": 0, "expected": 0, "seconds": 0.5}, self.EVENTS)
        session = self.install(wait_for("Ver detalle"), assert_on_screen("✘ Menú de Git"),
                               assert_on_screen("●●●"), assert_on_screen("2/3"),
                               assert_on_screen("✘ Menú de Git · Borrar una rama"),
                               assert_on_screen("tools/tests/test_git.py:142"), on_text("Ver detalle"),
                               wait_for("Resultado de los tests"), assert_on_screen("Fallaron 1 de 3"),
                               assert_on_screen("Por qué: En la pantalla no apareció «Hecho»."),
                               on_text("Volver al menú"))
        tests_menu.run_all()
        self.assertEqual(self.terminal.log, [])  # the menu's terminal was never stopped or restarted
        self.assertNotIn("--group", self.arguments())
        self.assertIn("--events", self.arguments())
        said = "\n".join(strip_ansi(line.text) for line in session.transcript.lines)
        self.assertIn("Fallaron 1 de 3", said)

    def test_run_only_the_failing_test_again(self):
        self.stand_in({"total": 3, "failed": self.FAILED, "skipped": 0, "expected": 0, "seconds": 0.5}, self.EVENTS)
        self.install(wait_for("Repetir solo este"), on_text("Repetir solo este"), wait_for("Repitiendo un test"),
                     wait_for("Volver al menú"), on_text("Volver al menú"))
        tests_menu.run_all()
        self.assertEqual(self.arguments()[:2], ["--ids", "test_git.X.test_y"])

    def test_open_the_failing_test_in_the_editor(self):
        from unittest import mock
        self.stand_in({"total": 3, "failed": self.FAILED, "skipped": 0, "expected": 0, "seconds": 0.5}, self.EVENTS)
        with mock.patch.object(tests_menu, "open_at_line") as opener:
            self.install(wait_for("Abrir en el editor"), on_text("Abrir en el editor"),
                         assert_on_screen("Abrí tools/tests/test_git.py"), wait_for("Volver al menú"),
                         on_text("Volver al menú"))
            tests_menu.run_all()
        path, line, editor = opener.call_args[0]
        self.assertEqual((Path(path).name, line), ("test_git.py", 142))

    def test_run_one_group(self):
        events = [{"kind": "plan", "groups": [{"key": "git", "name": "Menú de Git", "count": 1}]},
                  {"kind": "result", "id": "test_git.X.test_a", "group": "git", "outcome": "ok", "description": "a"}]
        self.stand_in({"total": 1, "failed": [], "skipped": 0, "expected": 0, "seconds": 0.1}, events)
        self.install(assert_on_screen("Grupos de tests"), on_text("Menú de Git"),
                     wait_for("Pasó el único test"), on_text("Volver al menú"),
                     assert_on_screen("Grupos de tests"), esc())
        tests_menu.run_group()
        self.assertEqual(self.arguments()[:2], ["--group", "git"])

    def test_repeat_failed_without_saved_failures(self):
        session = self.install()
        tests_menu.run_failed()
        said = "\n".join(strip_ansi(line.text) for line in session.transcript.lines)
        self.assertIn("No hay fallos guardados", said)

    def test_repeat_failed_passes_the_saved_list(self):
        R.save_last_failures(["test_git.X.test_y"])
        self.stand_in({"total": 1, "failed": [], "skipped": 0, "expected": 0, "seconds": 0.1})
        self.install(wait_for("Volver al menú"), on_text("Volver al menú"))
        tests_menu.run_failed()
        self.assertIn("--failed", self.arguments())

    def test_missing_report_is_explained(self):
        script = self.folder / "sin_reporte.py"
        script.write_text("print('nada')\n", encoding="utf-8")
        tests_menu.RUNNER = script
        session = self.install(wait_for("Ver detalle"), on_text("Ver detalle"), wait_for("no dejaron su resultado"),
                               enter())
        tests_menu.run_all()
        said = "\n".join(strip_ansi(line.text) for line in session.transcript.lines)
        self.assertIn("no dejaron su resultado", said)

if __name__ == "__main__":
    unittest.main()
