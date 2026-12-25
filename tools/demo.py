"""Opens Orbit with a few made-up projects, to look around without touching yours:

    python tools/demo.py          (add --lang es to see it in Spanish)

They are real repositories, in different languages, in a temporary folder that is deleted when Orbit closes. Your list
of projects and your settings are not used."""

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DAY = 86400
AUTHORS = (("Ana Ferro", "ana@example.com"), ("Leo Paz", "leo@example.com"))

NODE = """{
  "name": "solar-dashboard",
  "version": "2.3.0",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "test": "vitest",
    "lint": "eslint ."
  }
}
"""
CHART = """import { scale } from "./scale.js";

// TODO: remember the last panel that was open
export function chart(points, { width = 640, height = 200 } = {}) {
  const x = scale([0, points.length - 1], [0, width]);
  const y = scale([0, Math.max(...points)], [height, 0]);
  return points.map((point, i) => `${x(i)},${y(point)}`).join(" ");
}
"""
CHART_NOW = CHART.replace("[0, Math.max(...points)]", "[Math.min(0, ...points), Math.max(...points)]").replace(
    "  return points", '  if (points.length === 0) return "";\n  return points'
)
RECIPES = '''"""Recipes and how to change them for more people."""


def scale(ingredients, people, to):
    return {name: round(amount * to / people, 2) for name, amount in ingredients.items()}
'''
TEST = """import time
import unittest

from recipes import scale


class {name}Tests(unittest.TestCase):
    pass


def check(n):
    def test(self):
        time.sleep(0.03)
        self.assertEqual(scale({{"flour": 100}}, 4, 4 + n)["flour"], {expected})
    return test


for n in range({count}):
    setattr({name}Tests, f"test_{{n:02}}_people", check(n))
"""

# name: (files, messages in English and in Spanish). The last message is the newest commit.
PROJECTS = {
    "solar-dashboard": (
        {"package.json": NODE, "src/chart.js": CHART, "src/scale.js": "export const scale = (d, r) => (v) => r[0];\n"},
        ("feat: panels by hour", "fix: round the kilowatts", "feat: compare two days", "perf: draw only what changed"),
        (
            "feat: paneles por hora",
            "fix: redondear los kilovatios",
            "feat: comparar dos días",
            "perf: dibujar lo que cambió",
        ),
    ),
    "recipe-box": (
        {
            "pyproject.toml": '[project]\nname = "recipe-box"\nversion = "1.4.0"\n',
            "recipes.py": RECIPES,
            "main.py": "import recipes\n",
        },
        ("feat: scale for more people", "test: odd amounts", "fix: grams with decimals", "feat: export to PDF"),
        (
            "feat: calcular para más personas",
            "test: cantidades raras",
            "fix: gramos con decimales",
            "feat: exportar a PDF",
        ),
    ),
    "tide-api": (
        {"go.mod": "module example.com/tide\n\ngo 1.22\n", "main.go": "package main\n\nfunc main() {}\n"},
        ("feat: tides of the week", "fix: time zone of the port", "docs: how to deploy"),
        ("feat: mareas de la semana", "fix: huso horario del puerto", "docs: cómo publicarla"),
    ),
    "pixel-forge": (
        {"Cargo.toml": '[package]\nname = "pixel-forge"\nversion = "0.9.2"\n', "src/main.rs": "fn main() {}\n"},
        ("feat: layers", "perf: undo without copying", "fix: save on exit"),
        ("feat: capas", "perf: deshacer sin copiar", "fix: guardar al salir"),
    ),
    "ticket-desk": (
        {"pom.xml": "<project><artifactId>spring-boot-starter-web</artifactId></project>\n"},
        ("feat: assign a ticket", "fix: repeated e-mails"),
        ("feat: asignar un ticket", "fix: correos repetidos"),
    ),
    "chess-notes": ({"Makefile": "run:\n\t./chess\ntest:\n\t./check\n"}, ("Openings",), ("Aperturas",)),
    "landing": ({"index.html": "<h1>Hello</h1>\n"}, ("First version",), ("Primera versión",)),
}

# What the older commits say: one of these things, in one of these ways.
THINGS = (
    ("sign-in page", "CSV export", "dark mode", "search box", "settings page", "date picker", "error messages")
    + ("offline mode", "print view", "notifications", "keyboard shortcuts"),
    ("inicio de sesión", "exportación a CSV", "modo oscuro", "buscador", "página de ajustes", "selector de fechas")
    + ("mensajes de error", "modo sin conexión", "vista de impresión", "notificaciones", "atajos de teclado"),
)
WAYS = (
    ("feat: {}", "fix: {} on small screens", "test: {}", "docs: {}", "fix: {} with long texts", "style: {}"),
    ("feat: {}", "fix: {} en pantallas chicas", "test: {}", "docs: {}", "fix: {} con textos largos", "style: {}"),
)


def git(folder, *args, given=None):
    subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, input=given)


def commit(ref, when, message, files, author, mark, parents):
    """One commit in the language of `git fast-import`, which makes hundreds of them in a moment."""
    lines = [f"commit {ref}", f"mark :{mark}", f"committer {author[0]} <{author[1]}> {int(when)} +0000"]
    lines += [f"data {len(message.encode())}", message]
    lines += [f"{word} :{parent}" for word, parent in zip(("from", "merge"), parents, strict=False)]
    for name, content in files.items():
        lines += [f"M 100644 inline {name}", f"data {len(content.encode())}", content]
    return "\n".join(lines) + "\n"


def repository(folder, files, messages, older, commits, last, seed):
    """A repository with `commits` commits, the last one `last` days ago, more and more seldom towards the past, and a
    branch that was merged."""
    chance, now, main = random.Random(seed), time.time(), "refs/heads/main"
    days = sorted((min(360, last + chance.expovariate(1 / 60)) for _ in range(commits)), reverse=True)
    days[-1] = last
    stream, mark = [], 0
    for n, day in enumerate(days):
        left = len(days) - n - 1
        message = messages[-1 - left] if left < len(messages) else older[(n * 7 + seed) % len(older)]
        changed = {**(files if n == 0 or left == 0 else {}), "CHANGES.txt": f"{n}\n"}
        when, author = now - day * DAY - 600 * left, AUTHORS[chance.random() < 0.2]
        parents = [mark] if mark else []
        if left == 2 and mark:
            stream.append(
                commit("refs/heads/idea", when - 1200, messages[0], {"idea.txt": "x\n"}, author, mark + 1, [mark])
            )
            parents, mark = [mark, mark + 1], mark + 1
        stream.append(commit(main, when, message, changed, author, mark + 1, parents))
        mark += 1
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.name", AUTHORS[0][0])
    git(folder, "config", "user.email", AUTHORS[0][1])
    git(folder, "fast-import", "--quiet", given="".join(stream).encode())
    git(folder, "reset", "-q", "--hard", "main")


def build(folder, language="en"):
    """Makes the projects and the data folder of Orbit. Returns the path of its proyectos.json."""
    from orbit.core import store

    code, data, saved = folder / "code", folder / "data", []
    amounts = {"solar-dashboard": (120, 0.1), "recipe-box": (90, 1), "tide-api": (60, 3), "pixel-forge": (75, 0.4)}
    spanish = language == "es"
    older = [way.format(thing) for thing in THINGS[spanish] for way in WAYS[spanish]]
    for seed, (name, (files, *messages)) in enumerate(PROJECTS.items()):
        files = dict(files)
        if name == "recipe-box":
            for group, count in (("Amounts", 34), ("Units", 26), ("Export", 18), ("Search", 41), ("Menus", 22)):
                expected = "100 if n == 13 else 25 * (4 + n)" if group == "Search" else "25 * (4 + n)"
                files[f"tests/test_{group.lower()}.py"] = TEST.format(name=group, count=count, expected=expected)
        commits, last = amounts.get(name, (14, 20 + 9 * seed))
        repository(code / name, files, messages[spanish], older, commits, last, seed)
        saved.append(store.new_project(name, code / name, favorito=name == "solar-dashboard"))
    git(code / "recipe-box", "tag", "v1.4.0", "main~3")
    solar, server = code / "solar-dashboard", folder / "server.git"
    git(folder, "clone", "-q", "--bare", str(solar), str(server))  # two commits that are not uploaded yet
    git(server, "update-ref", "refs/heads/main", "main~2")
    git(solar, "remote", "add", "origin", str(server))
    git(solar, "fetch", "-q")
    git(solar, "branch", "-q", "--set-upstream-to=origin/main")
    (solar / "src" / "chart.js").write_text(CHART_NOW, encoding="utf-8")
    (solar / "src" / "theme.js").write_text(
        'export const night = { back: "#0F1117", line: "#7DCFFF" };\n', encoding="utf-8"
    )
    (code / "pixel-forge" / "src" / "layers.rs").write_text("pub struct Layer;\n", encoding="utf-8")
    data.mkdir()
    now = time.time()
    contents = {
        "proyectos.json": {"version": 1, "proyectos": saved},
        "ajustes.json": {"tema": "nocturno", "idioma": language, "inicio_animado": True, "transiciones": True},
        "abiertos.json": {str(code / name): now - n * 3600 for n, name in enumerate(PROJECTS)},
        "pruebas.json": {
            str(solar): {"ok": True, "cuando": now - 7200, "historial": [True, True, False, True, True, True]},
            str(code / "tide-api"): {"ok": False, "cuando": now - 3 * DAY, "historial": [True, False]},
        },
    }
    for name, content in contents.items():
        (data / name).write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return data / "proyectos.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--lang", choices=("en", "es"), default="en")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="orbit demo ", ignore_cleanup_errors=True) as folder:
        os.environ["ORBIT_MENU_CONFIG"] = str(build(Path(folder), options.lang))
        os.environ["ORBIT_LANG"] = options.lang
        from orbit.app import main as orbit

        orbit()


if __name__ == "__main__":
    main()
