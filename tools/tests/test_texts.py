"""The user's texts: they live in menu/lang/<language>, every key the code uses exists, English has all of
them, and a new language is only a new folder."""
import ast
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT
from menu import i18n

MENU = ROOT / "menu"
SPANISH = re.compile(r"[áéíóúñ¿¡ÁÉÍÓÚÑ]")
KEY = re.compile(r"^[a-z_]+(\.[A-Za-z0-9_@.]+)+$")
NOT_KEYS = {"menu.py.bak", "menu.py.tmp", "message.txt", "sequence.py", "editor.py", "report.json",
            "proyectos.json", "recientes.json", "ultimos_fallos.json", "run_tests.py", "main.py"}


def code_files():
    return [p for p in MENU.rglob("*.py")]


def literals():
    """Every string literal of the menu's code that is not a docstring."""
    found = []
    for path in code_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docstrings.add(id(first.value))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                found.append((path, node))
    return found


class LanguageFilesTests(unittest.TestCase):
    def setUp(self):
        i18n.load("es")
        self.texts = i18n.read_language("es")
        self.groups = {p.stem for p in (i18n.LANG_DIR / "es").glob("*.json")}

    def test_spanish_and_english_exist_and_every_file_is_valid_json(self):
        self.assertEqual(i18n.available_languages(), ["en", "es"])
        for path in i18n.LANG_DIR.glob("*/*.json"):
            json.loads(path.read_text(encoding="utf-8"))

    def test_english_has_every_text_with_the_same_blanks(self):
        english = i18n.read_language("en")
        problems = [key for key in self.texts if key not in english]
        for key, value in self.texts.items():
            if isinstance(value, str) and key in english:
                if set(re.findall(r"{(\w+)}", value)) != set(re.findall(r"{(\w+)}", english[key])):
                    problems.append(f"{key}: different blanks")
        problems += [f"{key}: only in English" for key in english if key not in self.texts]
        self.assertEqual(problems, [])

    def test_every_key_used_by_the_code_exists(self):
        missing = []
        for path, node in literals():
            value = node.value
            if KEY.match(value.rstrip(".")) and value.split(".", 1)[0] in self.groups and value not in NOT_KEYS:
                prefix = value if value.endswith(".") else value + "."
                if value not in self.texts and not any(k.startswith(prefix) for k in self.texts):
                    missing.append(f"{path.name}: {value}")
        self.assertEqual(missing, [])

    def test_placeholders_match_the_values_given(self):
        problems = []
        for path in code_files():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "t"
                        and node.args and isinstance(node.args[0], ast.Constant)):
                    key = node.args[0].value
                    text = self.texts.get(key)
                    if not isinstance(text, str):
                        continue
                    needed = set(re.findall(r"{(\w+)}", text)) - {"app"}
                    given = {k.arg for k in node.keywords}
                    if needed != given:
                        problems.append(f"{path.name}: {key} needs {sorted(needed)}, gets {sorted(given)}")
        self.assertEqual(problems, [])

    def test_no_user_text_is_written_in_the_code(self):
        spanish = [f"{path.name}: {node.value!r}" for path, node in literals() if SPANISH.search(node.value)]
        self.assertEqual(spanish, [])

    def test_texts_load_and_fill_their_values(self):
        self.assertEqual(i18n.t("common.choose_option"), "Elige una opción: ")
        self.assertEqual(i18n.t("git.branch_created", name="x"), "Listo. Ahora estás en la rama 'x'.")
        self.assertEqual(i18n.t("no.such.key"), "<no.such.key>")


class NewLanguageTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="lang "))
        shutil.copytree(i18n.LANG_DIR / "es", self.folder / "es")
        (self.folder / "xx").mkdir()
        (self.folder / "xx" / "common.json").write_text(json.dumps({"yes": "Yes"}), encoding="utf-8")
        self._old = i18n.LANG_DIR
        i18n.LANG_DIR = self.folder

    def tearDown(self):
        i18n.LANG_DIR = self._old
        i18n.load("es")
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_a_new_folder_is_a_new_language_and_missing_texts_fall_back_to_spanish(self):
        self.assertEqual(i18n.load("xx"), "xx")
        self.assertEqual(i18n.t("common.yes"), "Yes")
        self.assertEqual(i18n.t("common.no"), "No")

    def test_unknown_language_uses_spanish(self):
        self.assertEqual(i18n.load("zz"), "es")
