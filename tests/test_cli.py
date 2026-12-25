"""The command line, run as a separate program with its own list of projects."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import ROOT, TempDataMixin

from orbit import __version__, cli
from orbit.core import project as P
from orbit.core import store


class CommandLineTests(TempDataMixin, unittest.TestCase):
    def setUp(self):
        self.use_temp_data()
        self.folder = Path(tempfile.mkdtemp(prefix="mi proyecto "))
        (self.folder / "main.py").write_text("import sys; print('¡hola ñandú!'); sys.exit(4)", encoding="utf-8")
        (self.folder / "package.json").write_text('{"scripts": {"lint": "x"}}', encoding="utf-8")
        P.projects = [store.new_project("Demo", self.folder), store.new_project("Mudado", self.folder / "no")]
        store.save(P.projects)

    def orbit(self, *arguments, cwd=None, given=""):
        # Without PYTHONUTF8: what it writes through a pipe has to be UTF-8 also on Windows.
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        done = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), *arguments],
            capture_output=True,
            cwd=cwd or ROOT,
            env=env,
            input=given.encode(),
        )
        return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")

    def test_version_and_help(self):
        self.assertEqual(self.orbit("--version")[1].strip(), f"orbit {__version__}")
        self.assertIn("agrega una carpeta a la lista", self.orbit("--help")[1])

    def test_the_list_says_the_state_of_each_one(self):
        code, out, _ = self.orbit("--list")
        self.assertEqual(code, 0)
        self.assertIn("Demo", out)
        self.assertIn("no encuentro su carpeta", out)

    def test_running_gives_back_the_code_of_the_program(self):
        code, out, _ = self.orbit("demo", "--run")
        self.assertEqual((code, out.strip()), (4, "¡hola ñandú!"))
        self.assertEqual(self.orbit("--run", "main.py", cwd=self.folder)[0], 4)  # the project of this folder

    def test_tasks_and_what_cannot_be_done(self):
        self.assertIn("npm run lint", self.orbit("demo", "--tasks")[1])
        for arguments in (("no-esta",), ("demo", "--run", "nada"), ("mudado", "--tasks"), ("--add", "no/existe")):
            code, _, error = self.orbit(*arguments)
            self.assertEqual(code, 2, arguments)
            self.assertTrue(error.strip(), arguments)

    def test_adding_this_folder(self):
        other = Path(tempfile.mkdtemp(prefix="nuevo "))
        (other / "go.mod").write_text("module x", encoding="utf-8")
        code, out, _ = self.orbit("--add", cwd=other)
        self.assertEqual(code, 0)
        self.assertIn("Está hecho con Go", out)
        self.assertEqual(len(json.loads((self.data / "proyectos.json").read_text(encoding="utf-8"))["proyectos"]), 3)

    def test_without_a_console_it_works_with_typed_answers(self):
        """Old: in Git Bash or through a pipe, the bars of the board closed the program on Windows."""
        code, out, _ = self.orbit(given="1\n0\nq\n")
        self.assertEqual(code, 0)
        self.assertIn("Hasta luego", out)

    def test_a_project_by_its_name_its_beginning_or_its_folder(self):
        (self.folder / "src").mkdir()
        self.assertEqual(cli.find("DEMO")["nombre"], "Demo")
        self.assertEqual(cli.find("mud")["nombre"], "Mudado")
        self.assertEqual(cli.find(str(self.folder / "src"))["nombre"], "Demo")
        self.assertIsNone(cli.find("x"))


if __name__ == "__main__":
    unittest.main()
