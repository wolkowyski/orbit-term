"""Knowing what a folder is made with and what can be done in it, from the files each kind of project has."""

import json
import os
import unittest

from support import TempRepo

from orbit import stacks
from orbit.stacks import BUILD, CHECK, INSTALL, OTHER, START, TEST


class LookTests(unittest.TestCase):
    def look(self, files):
        folder = TempRepo(init=False)
        self.addCleanup(folder.cleanup)
        for name, content in files.items():
            folder.write(name, content if isinstance(content, str) else json.dumps(content))
        return stacks.look(folder.path)

    def commands(self, files, kind):
        return [" ".join(task.command) for task in self.look(files).tasks if task.kind == kind]

    def test_an_empty_folder_and_one_that_is_not_there(self):
        self.assertEqual((self.look({}).main(), self.look({}).tasks), (None, []))
        self.assertEqual(stacks.look("/not/there").tasks, [])

    def test_node_scripts_with_the_package_manager_of_the_project(self):
        package = {"scripts": {"build": "vite build", "test": "vitest", "dev": "vite", "predev": "x", "lint": "eslint"}}
        for lock, tool in ((None, "npm"), ("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun")):
            files = {"package.json": package, **({lock: ""} if lock else {})}
            self.assertEqual(self.commands(files, START), [f"{tool} run dev"])
            self.assertEqual(self.commands(files, TEST), [f"{tool} run test"])
            self.assertEqual(self.commands(files, INSTALL), [f"{tool} install"])
        self.assertEqual(self.look({"package.json": package}).main().name, "Node.js")

    def test_the_test_script_npm_writes_by_itself_is_not_a_test(self):
        package = {"scripts": {"test": 'echo "Error: no test specified" && exit 1'}}
        self.assertEqual(self.commands({"package.json": package}, TEST), [])

    def test_python_with_pytest_or_with_unittest(self):
        files = {"main.py": "", "tests/test_a.py": ""}
        self.assertEqual(self.commands(files, START), ["python main.py"])
        self.assertEqual(self.commands(files, TEST), ["python -m unittest discover -s tests"])
        for extra in (
            {"pyproject.toml": "[tool.pytest.ini_options]\n"},
            {"requirements.txt": "pytest==8\n"},
            {"tests/conftest.py": ""},
        ):
            self.assertEqual(self.commands({**files, **extra}, TEST), ["python -m pytest"])
        self.assertEqual(self.commands({"manage.py": ""}, START), ["python manage.py runserver"])
        self.assertEqual(self.commands({"pyproject.toml": "", "uv.lock": ""}, INSTALL), ["uv sync"])

    def test_the_other_languages(self):
        for files, start, test in (
            ({"Cargo.toml": "[package]\nname='a'\n", "src/main.rs": ""}, ["cargo run"], ["cargo test"]),
            (
                {"Cargo.toml": "[[bin]]\nname='a'\n[[bin]]\nname='b'\n"},
                ["cargo run --bin a", "cargo run --bin b"],
                ["cargo test"],
            ),
            ({"go.mod": "module x\n", "main.go": "package main\n"}, ["go run ."], ["go test -json ./..."]),
            (
                {"go.mod": "module x\n", "cmd/api/main.go": "package main\n"},
                ["go run ./cmd/api"],
                ["go test -json ./..."],
            ),
            ({"pom.xml": "<artifactId>spring-boot-starter</artifactId>"}, ["mvn spring-boot:run"], ["mvn test"]),
            ({"build.gradle": "plugins { id 'application' }"}, ["gradle run"], ["gradle test"]),
            ({"App.csproj": ""}, ["dotnet run"], ["dotnet test"]),
            ({"mix.exs": ""}, ["mix run"], ["mix test"]),
            ({"pubspec.yaml": "dependencies:\n  flutter:\n    sdk: flutter\n"}, ["flutter run"], ["flutter test"]),
            ({"compose.yaml": ""}, ["docker compose up"], []),
            ({"index.html": ""}, ["python -m http.server 8000 --bind 127.0.0.1"], []),
        ):
            self.assertEqual((self.commands(files, START), self.commands(files, TEST)), (start, test), files)

    def test_the_tool_that_comes_with_the_project_goes_before_the_one_of_the_computer(self):
        wrapper = {"mvnw": "", "mvnw.cmd": "", "pom.xml": ""}
        self.assertEqual(self.commands(wrapper, TEST), [".\\mvnw.cmd test" if os.name == "nt" else "./mvnw test"])

    def test_makefile_and_justfile(self):
        make = {"Makefile": "CC := gcc\n.PHONY: run\nrun: build\n\t./a\nbuild:\n\tcc a.c\nlint:\nvar ::= x\n%.o: %.c\n"}
        self.assertEqual(
            [(t.name, t.kind) for t in self.look(make).tasks], [("run", START), ("build", BUILD), ("lint", CHECK)]
        )
        just = {"justfile": "name := 'x'\n\n# starts it\ndev port='80':\n  x\n@test:\n  y\n[private]\nhelp:\n"}
        self.assertEqual(
            [(t.name, t.kind) for t in self.look(just).tasks], [("dev", START), ("test", TEST), ("help", OTHER)]
        )

    def test_two_projects_in_one_repository(self):
        look = self.look(
            {
                "backend/go.mod": "module x\n",
                "frontend/package.json": {"scripts": {"dev": "vite"}},
                "docs/index.html": "",
                "node_modules/a/package.json": {"scripts": {"start": "x"}},
            }
        )
        self.assertEqual([s.name for s in look.stacks], ["Go", "Node.js"])
        self.assertEqual([(t.folder, t.name) for t in look.tasks if t.kind == START], [("frontend", "dev")])
        self.assertEqual(look.first(TEST).folder, "backend")

    def test_broken_files_only_mean_fewer_tasks(self):
        for name, content in (
            ("package.json", "{ broken"),
            ("package.json", "[]"),
            ("package.json", '{"scripts": 3}'),
            ("Cargo.toml", "[[["),
            ("pyproject.toml", "tool = 3"),
            ("deno.json", "nothing"),
            ("package.json", b"\xff\xfe".decode("latin-1")),
        ):
            self.assertTrue(self.look({name: content}).stacks, (name, content))

    def test_without_any_manifest_the_language_of_most_files(self):
        look = self.look({"a/one.hs": "", "a/b/two.hs": "", "three.pl": "", "README.md": ""})
        self.assertEqual((look.main().name, look.tasks), ("Haskell", []))

    def test_what_counts_as_a_project_when_looking_for_them(self):
        for files, expected in (
            ({"Cargo.toml": ""}, True),
            ({".git/HEAD": ""}, True),
            ({"photo.png": ""}, False),
            ({"loose.py": ""}, False),
            ({"index.html": ""}, False),
        ):
            folder = TempRepo(init=False)
            self.addCleanup(folder.cleanup)
            for name, content in files.items():
                folder.write(name, content)
            self.assertEqual(stacks.is_project(folder.path), expected, files)


if __name__ == "__main__":
    unittest.main()
