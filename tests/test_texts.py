"""The user's texts: they live in orbit/lang/<language>, every key the code uses exists, the languages have the same
ones, and a new language is only a new folder."""

import ast
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT

from orbit import i18n

SPANISH = re.compile(r"[áéíóúñ¿¡ÁÉÍÓÚÑ]")
KEY = re.compile(r"[a-z_]+\.[a-z0-9_]+")
# Words with a dot in the middle that are not texts: names of files, Git settings and tasks of other tools.
NOT_KEYS = re.compile(r".*\.(py|json|md|txt|toml|yaml|rs|go|gradle|exs|ps|get|update)|orbit\..*|branch\..*")


def read(language):
    """All the texts of a language as {"group.key": value}."""
    return {
        f"{path.stem}.{key}": value
        for path in (i18n.LANG_DIR / language).glob("*.json")
        for key, value in json.loads(path.read_text(encoding="utf-8")).items()
    }


def blanks(value):
    """The {names} of a text (or of each one of a list)."""
    return set(re.findall(r"\{(\w+)[:}]", " ".join(value) if isinstance(value, list) else value))


def code():
    return [(path, ast.parse(path.read_text(encoding="utf-8"))) for path in (ROOT / "orbit").rglob("*.py")]


def literals():
    """Every string of the code that is not a docstring."""
    for path, tree in code():
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                yield path, node.value


class LanguagesTests(unittest.TestCase):
    def test_every_language_has_the_same_texts_with_the_same_blanks(self):
        english = read("en")
        self.assertEqual(i18n.available_languages(), ["en", "es"])
        for language in i18n.available_languages():
            texts = read(language)
            self.assertEqual(sorted(set(english) ^ set(texts)), [], language)
            self.assertEqual([k for k in texts if blanks(texts[k]) != blanks(english[k])], [], language)

    def test_every_text_the_code_asks_for_exists(self):
        texts = read("en")
        groups = {key.split(".")[0] for key in texts}
        missing = {
            f"{path.name}: {value}"
            for path, value in literals()
            if KEY.fullmatch(value)
            and value.split(".")[0] in groups
            and not NOT_KEYS.fullmatch(value)
            and value not in texts
        }
        self.assertEqual(sorted(missing), [])

    def test_no_text_is_left_unused(self):
        used = {value for _, value in literals()}
        starts = tuple(value for value in used if re.fullmatch(r"[a-z_]+\.", value)) + ("common.language_name",)
        self.assertEqual([key for key in read("en") if key not in used and not key.startswith(starts)], [])

    def test_the_blanks_are_filled_with_what_the_text_needs(self):
        texts, problems = read("en"), []
        for path, tree in code():
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "id", "") == "t"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(texts.get(node.args[0].value), str)
                ):
                    needed = blanks(texts[node.args[0].value]) - {"app"}
                    given = {k.arg for k in node.keywords}
                    if needed != given:
                        problems.append(f"{path.name}: {node.args[0].value} needs {needed}, gets {given}")
        self.assertEqual(problems, [])

    def test_no_user_text_is_written_in_the_code(self):
        self.assertEqual([f"{path.name}: {value!r}" for path, value in literals() if SPANISH.search(value)], [])


class UsingTextsTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.load, "es")
        i18n.load("es")

    def test_values_and_plurals(self):
        self.assertEqual(i18n.t("git.branch_created", name="x"), "Listo. Ahora estás en la rama 'x'.")
        self.assertEqual(i18n.t("list.projects", n=1), "1 proyecto")
        self.assertEqual(i18n.t("list.projects", n=2), "2 proyectos")
        self.assertIn("{n}", read("es")["sync.force_warning"])
        self.assertIn("3 commits dejan", i18n.t("sync.force_warning", n=3))
        self.assertEqual(i18n.t("common.not_there"), "<common.not_there>")

    def test_a_new_folder_is_a_new_language_and_what_it_lacks_is_in_english(self):
        folder = Path(tempfile.mkdtemp(prefix="lang "))
        self.addCleanup(shutil.rmtree, folder, True)
        self.addCleanup(setattr, i18n, "LANG_DIR", i18n.LANG_DIR)
        shutil.copytree(i18n.LANG_DIR / "en", folder / "en")
        (folder / "xx").mkdir()
        (folder / "xx" / "common.json").write_text(json.dumps({"yes": "Oui"}), encoding="utf-8")
        i18n.LANG_DIR = folder
        self.assertEqual(i18n.load("xx"), "xx")
        self.assertEqual((i18n.t("common.yes"), i18n.t("common.no")), ("Oui", "No"))
        self.assertEqual(i18n.t("main.option_start"), "Start the program")


if __name__ == "__main__":
    unittest.main()
