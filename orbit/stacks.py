"""What a folder is made with and what can be done in it. Orbit reads the files each kind of project already has
(package.json, Cargo.toml, a Makefile...) and turns them into tasks: «npm run dev», «cargo test»... Nothing here runs
anything or draws anything; the rest of Orbit asks `look(folder)`.

To teach Orbit another tool: one line in STACKS (how to recognize it) and one function in TASKS_OF (what it can do)."""

import json
import os
import re
import shutil
import subprocess
import tomllib
from collections import namedtuple
from itertools import islice
from pathlib import Path

START, TEST, BUILD, CHECK, INSTALL, OTHER = "start", "test", "build", "check", "install", "other"
KINDS = (START, TEST, BUILD, CHECK, INSTALL, OTHER)

# command: a list (one program and its arguments) or a text, for what the user wrote (it goes through the shell).
# folder: where it runs, inside the project ("" is the project itself). live: how to read its results while it runs.
Task = namedtuple("Task", "name command kind folder source live", defaults=(OTHER, "", "", ""))
Stack = namedtuple("Stack", "id name color files")

STACKS = (
    Stack(
        "python",
        "Python",
        "yellow",
        (
            "pyproject.toml",
            "requirements.txt",
            "setup.py",
            "Pipfile",
            "pytest.ini",
            "tox.ini",
            "manage.py",
            "main.py",
            "*.py",
        ),
    ),
    Stack("node", "Node.js", "green", ("package.json",)),
    Stack("deno", "Deno", "green", ("deno.json", "deno.jsonc")),
    Stack("rust", "Rust", "red", ("Cargo.toml",)),
    Stack("go", "Go", "cyan", ("go.mod",)),
    Stack("maven", "Java", "red", ("pom.xml",)),
    Stack("gradle", "Gradle", "cyan", ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")),
    Stack("dotnet", ".NET", "cyan", ("*.sln", "*.slnx", "*.csproj", "*.fsproj", "*.vbproj")),
    Stack("php", "PHP", "cyan", ("composer.json",)),
    Stack("ruby", "Ruby", "red", ("Gemfile",)),
    Stack("elixir", "Elixir", "cyan", ("mix.exs",)),
    Stack("dart", "Dart", "cyan", ("pubspec.yaml",)),
    Stack("swift", "Swift", "yellow", ("Package.swift",)),
    Stack("zig", "Zig", "yellow", ("build.zig",)),
    Stack("cmake", "C/C++", "cyan", ("CMakeLists.txt",)),
    Stack("just", "just", "gray", ("justfile", "Justfile", ".justfile")),
    Stack("make", "Make", "gray", ("Makefile", "makefile", "GNUmakefile")),
    Stack("compose", "Docker", "cyan", ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml")),
    Stack("web", "Web", "yellow", ("index.html",)),
)
# Folders that are never the project's own work: they are not looked into, counted or searched.
NOT_OURS = frozenset(
    (
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        "target",
        "dist",
        "build",
        "out",
        "bin",
        "obj",
        "vendor",
        ".next",
        ".nuxt",
        ".svelte-kit",
        ".turbo",
        ".gradle",
        ".idea",
        ".vs",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "coverage",
        ".dart_tool",
        "_build",
        "deps",
        ".zig-cache",
        "zig-out",
        "Pods",
        "DerivedData",
        ".terraform",
        ".cache",
    )
)
MOST_SUBFOLDERS = 12
ENVIRONMENTS = (".venv", "venv", "env")  # where Python's virtual environments usually are

_WORDS = {
    START: ("dev", "start", "serve", "run", "up", "watch", "preview", "server"),
    TEST: ("test", "tests", "e2e", "spec"),
    BUILD: ("build", "compile", "bundle", "dist", "package"),
    CHECK: ("lint", "format", "fmt", "typecheck", "type-check", "check", "clippy", "validate"),
    INSTALL: ("install", "setup", "bootstrap", "deps"),
}


def kind_of(name):
    """What a script does, by its name: «test:unit» is a test."""
    first = re.split(r"[:\-_./ ]", name.lower())[0]
    return next((kind for kind, words in _WORDS.items() if name.lower() in words or first in words), OTHER)


class Look:
    """What is known of a project's folder: `stacks` (the main one first) and `tasks`."""

    def __init__(self, stacks, tasks):
        self.stacks, self.tasks = stacks, tasks

    def main(self):
        return self.stacks[0] if self.stacks else None

    def first(self, kind):
        """The task that stands for «start» or «tests»: the first of its kind, the project's own folder first."""
        return next((task for task in self.tasks if task.kind == kind), None)


def own_tasks(data):
    """The commands that the user added to a project. `data`: how it is saved."""
    return [Task(c["name"], c["command"], kind_of(c["name"]), c["folder"]) for c in data["commands"]]


def chosen(data, setting, kind, tasks):
    """The task for «start» or for the tests: what the settings say or, without that, the first one of its kind. One of
    the user's own goes first, unless its program is not there."""
    if data[setting]:
        return Task(data[setting], data[setting], kind)
    own = [task for task in own_tasks(data) if not missing(task, data)]
    return next((task for task in [*own, *tasks] if task.kind == kind), None)


def written(task):
    """How a task is written beside a menu: the command, and where it runs if it is not the project's folder."""
    command = task.command if isinstance(task.command, str) else subprocess.list2cmdline(task.command)
    return f"{command}  ({task.folder}/)" if task.folder else command


# What a shell does by itself: there is no program to look for.
_SHELL = frozenset(
    re.findall(
        r"\S+",
        ". alias assoc bg break call case cd chdir cls color copy date del dir do echo endlocal erase eval exec exit "
        "export fg for ftype function goto if jobs kill let local md mkdir mklink move path pause popd printf prompt "
        "pushd rd read rem ren rename rmdir select set setlocal shift source start test time title trap type ulimit "
        "umask unset until ver verify vol wait while",
    )
)


def missing(task, data):
    """The program of a task that is not in the computer, or "". When it cannot be known, it is taken as there. `data`:
    how its project is saved."""
    command = task.command
    if isinstance(command, str):
        words = [word for word in command.split() if not re.fullmatch(r"\w+=\S*", word)]
        program = words[0] if words else ""
        if program.lower() in _SHELL:
            return ""
    else:
        program = command[0]
    if program == "python" or not re.fullmatch(r"[\w.+-]+", program):
        return ""
    where = Path(data["folder"]) / task.folder
    environments = [where / name for name in ENVIRONMENTS]
    environments += [Path(data["folder"]) / environment["folder"] for environment in data["environments"]]
    inside = [where, where / "node_modules" / ".bin"]
    inside += [environment / ("Scripts" if os.name == "nt" else "bin") for environment in environments]
    path = os.pathsep.join([*map(str, inside), os.environ.get("PATH", "")])
    return "" if shutil.which(program, path=path) else program


def look(folder):
    """What the folder is made with, and its tasks. The folders right inside are looked at too («frontend» and
    «backend» in one repository)."""
    folder = Path(folder)
    names, inside = _names(folder)
    stacks = _recognize(names)
    tasks = _tasks(folder, "", names, stacks)
    found = 0
    for name in inside:
        if name in NOT_OURS or name.startswith(".") or found == MOST_SUBFOLDERS:
            continue
        sub_names, _ = _names(folder / name)
        # A folder with a few scripts of its own is not another project: there has to be a file that says so.
        sub_stacks = [s for s in _recognize(sub_names) if s.id != "web" and _says_so(s, sub_names)]
        if sub_stacks:
            found += 1
            stacks += [s for s in sub_stacks if s not in stacks]
            tasks += _tasks(folder / name, name, sub_names, sub_stacks)
    if not stacks:
        stacks = [s for s in [_by_extension(folder)] if s]
    tasks.sort(key=lambda task: KINDS.index(task.kind))  # stable: inside each kind they keep their order
    return Look(stacks, tasks)


# Languages by the end of the file name: for the statistics, and to say what a project without any manifest is.
LANGUAGES = {
    "py": "Python",
    "js": "JavaScript",
    "mjs": "JavaScript",
    "cjs": "JavaScript",
    "jsx": "JavaScript",
    "ts": "TypeScript",
    "tsx": "TypeScript",
    "vue": "Vue",
    "svelte": "Svelte",
    "astro": "Astro",
    "html": "HTML",
    "css": "CSS",
    "scss": "CSS",
    "sass": "CSS",
    "less": "CSS",
    "rs": "Rust",
    "go": "Go",
    "java": "Java",
    "kt": "Kotlin",
    "kts": "Kotlin",
    "scala": "Scala",
    "c": "C",
    "h": "C",
    "cpp": "C++",
    "cc": "C++",
    "cxx": "C++",
    "hpp": "C++",
    "cs": "C#",
    "fs": "F#",
    "vb": "Visual Basic",
    "php": "PHP",
    "rb": "Ruby",
    "ex": "Elixir",
    "exs": "Elixir",
    "erl": "Erlang",
    "dart": "Dart",
    "swift": "Swift",
    "m": "Objective-C",
    "zig": "Zig",
    "hs": "Haskell",
    "lhs": "Haskell",
    "ml": "OCaml",
    "clj": "Clojure",
    "lisp": "Lisp",
    "pl": "Prolog",
    "pro": "Prolog",
    "pas": "Pascal",
    "dpr": "Pascal",
    "st": "Smalltalk",
    "lua": "Lua",
    "r": "R",
    "jl": "Julia",
    "sql": "SQL",
    "sh": "Shell",
    "bash": "Shell",
    "ps1": "PowerShell",
    "bat": "Batch",
    "tf": "Terraform",
    "gd": "GDScript",
    "asm": "Assembly",
    "s": "Assembly",
    "ipynb": "Jupyter",
    "tex": "LaTeX",
    "md": "Markdown",
    "yml": "YAML",
    "yaml": "YAML",
    "toml": "TOML",
    "json": "JSON",
    "xml": "XML",
}
NOT_CODE = frozenset(("Markdown", "YAML", "TOML", "JSON", "XML"))


def language_of(name):
    return LANGUAGES.get(name.rpartition(".")[2].lower()) if "." in name else None


def _by_extension(folder):
    """For a folder without any file that says what it is: the language most of its first files are in."""
    counts = {}
    for name in islice(own_files(folder), 400):
        language = language_of(name)
        if language and language not in NOT_CODE:
            counts[language] = counts.get(language, 0) + 1
    return Stack("files", max(counts, key=counts.get), "gray", ()) if counts else None


def own_files(folder):
    """The project's own files (as text, relative with /), without what its tools make or download."""
    pending = [""]
    while pending:
        inside = pending.pop(0)
        files, folders = _names(Path(folder) / inside)
        prefix = f"{inside}/" if inside else ""
        yield from (prefix + name for name in sorted(files))
        pending += [prefix + name for name in folders if name not in NOT_OURS and not name.startswith(".")]


def _names(folder):
    files, folders = [], []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                (folders if entry.is_dir(follow_symlinks=False) else files).append(entry.name)
    except OSError:
        pass
    return set(files), sorted(folders, key=str.casefold)


def _matches(pattern, names):
    if pattern.startswith("*"):
        return any(name.endswith(pattern[1:]) for name in names)
    return pattern in names


def _recognize(names):
    found = [stack for stack in STACKS if any(_matches(pattern, names) for pattern in stack.files)]
    # A page or some loose script do not say what a project is if something else does.
    strong = [s for s in found if s.id != "web" and _says_so(s, names)]
    return strong or found


def _says_so(stack, names):
    return any(not pattern.startswith("*.py") and _matches(pattern, names) for pattern in stack.files)


def _tasks(folder, inside, names, stacks):
    tasks = []
    for stack in stacks:
        try:
            for task in TASKS_OF[stack.id](folder, names):
                tasks.append(task._replace(folder=inside, source=task.source or stack.name))
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            pass  # a file half written or with an odd shape: the project just has fewer tasks
    return tasks


# --------------------------------------------------------------------------- reading files


def _text(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def read_json(path):
    try:
        data = json.loads(_text(path))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def read_toml(path):
    try:
        return tomllib.loads(_text(path))
    except tomllib.TOMLDecodeError:
        return {}


def _wrapper(names, name, fallback):
    """The copy of the tool that comes with the project (mvnw, gradlew), or the one of the computer."""
    script = f"{name}.cmd" if name == "mvnw" else f"{name}.bat"
    if os.name == "nt":
        return f".\\{script}" if script in names else fallback
    return f"./{name}" if name in names else fallback


# --------------------------------------------------------------------------- one function per tool


def _python_starts(folder, names):
    if "manage.py" in names:
        yield Task("runserver", ["python", "manage.py", "runserver"], START)
    for name in ("main.py", "app.py", "run.py", "server.py", "__main__.py"):
        if name in names:
            yield Task(name, ["python", name], START)
    for entry in sorted(folder.glob("*/__main__.py")) + sorted(folder.glob("src/*/__main__.py")):
        package = entry.parent.name
        if package not in NOT_OURS:
            yield Task(f"-m {package}", ["python", "-m", package], START)


def _python(folder, names):
    project = read_toml(folder / "pyproject.toml") if "pyproject.toml" in names else {}
    tool = project.get("tool", {})
    yield from _python_starts(folder, names)
    for name in (project.get("project") or {}).get("scripts") or {}:
        yield Task(name, [name], START)
    for table in (tool.get("poe", {}).get("tasks"), tool.get("pdm", {}).get("scripts")):
        manager = "poe" if table is tool.get("poe", {}).get("tasks") else "pdm"
        for name in table or {}:
            if not name.startswith("_"):
                yield Task(name, [manager, *(["run"] if manager == "pdm" else []), name], kind_of(name))
    yield from _python_tests(folder, names, tool)
    if "ruff" in tool or "ruff.toml" in names:
        yield Task("ruff", ["ruff", "check", "."], CHECK)
    if "mypy" in tool or "mypy.ini" in names:
        yield Task("mypy", ["mypy", "."], CHECK)
    if "uv.lock" in names:
        yield Task("uv sync", ["uv", "sync"], INSTALL)
    elif "poetry.lock" in names:
        yield Task("poetry install", ["poetry", "install"], INSTALL)
    elif "requirements.txt" in names:
        yield Task("pip install", ["python", "-m", "pip", "install", "-r", "requirements.txt"], INSTALL)
    elif "build-system" in project:
        yield Task("pip install -e", ["python", "-m", "pip", "install", "-e", "."], INSTALL)


TEST_FOLDERS = ("tests", "test", "tools/tests")


def _python_tests(folder, names, tool):
    declared = "".join(
        _text(folder / n)
        for n in names
        if n in ("pyproject.toml", "setup.cfg", "tox.ini", "Pipfile") or re.fullmatch(r"requirements.*\.txt", n)
    )
    if (
        "pytest.ini" in names
        or "conftest.py" in names
        or "pytest" in tool
        or re.search(r"\bpytest\b", declared)
        or any((folder / tests / "conftest.py").is_file() for tests in TEST_FOLDERS)
    ):
        yield Task("pytest", ["python", "-m", "pytest"], TEST, live="pytest")
        return
    where = python_tests_folder(folder)
    if where:
        yield Task("unittest", ["python", "-m", "unittest", "discover", "-s", where], TEST, live="unittest")


def python_tests_folder(folder):
    """The folder with test_*.py files, relative to the project; "" if there is none."""
    for where in (*TEST_FOLDERS, "."):
        if next((folder / where).glob("test*.py"), None) or (
            where != "." and next((folder / where).glob("*/test*.py"), None)
        ):
            return where
    return ""


def _node(folder, names):
    package = read_json(folder / "package.json")
    manager = package_manager(names, package)
    scripts = package.get("scripts") or {}
    order = {name: i for i, name in enumerate(_WORDS[START])}
    for name in sorted(scripts, key=lambda n: order.get(n, len(order))):
        if name.startswith(("pre", "post")) and name.removeprefix("pre").removeprefix("post") in scripts:
            continue  # they run by themselves around another one
        kind = kind_of(name)
        if kind == TEST and "no test specified" in str(scripts[name]):
            continue
        yield Task(name, [manager, "run", name], kind, live=_javascript_tests(scripts[name]) if kind == TEST else "")
    if not scripts and package.get("main") and (folder / package["main"]).is_file():
        yield Task(package["main"], ["node", package["main"]], START)
    yield Task(f"{manager} install", [manager, "install"], INSTALL)


def _javascript_tests(script):
    """Who runs the tests, to ask it for one line per test."""
    return next((tool for tool in ("vitest", "jest") if re.search(rf"\b{tool}\b", str(script))), "checks")


def package_manager(names, package=None):
    declared = str((package or {}).get("packageManager", "")).split("@")[0]
    if declared in ("npm", "pnpm", "yarn", "bun"):
        return declared
    return next(
        (
            tool
            for lock, tool in (
                ("pnpm-lock.yaml", "pnpm"),
                ("yarn.lock", "yarn"),
                ("bun.lock", "bun"),
                ("bun.lockb", "bun"),
            )
            if lock in names
        ),
        "npm",
    )


def _deno(folder, names):
    name = "deno.json" if "deno.json" in names else "deno.jsonc"
    text = re.sub(r"^\s*//.*$", "", _text(folder / name), flags=re.M)
    for task in json.loads(text or "{}").get("tasks") or {}:
        yield Task(task, ["deno", "task", task], kind_of(task))
    yield Task("deno test", ["deno", "test"], TEST)


def _rust(folder, names):
    cargo = read_toml(folder / "Cargo.toml")
    binaries = [b["name"] for b in cargo.get("bin", []) if "name" in b]
    if len(binaries) > 1:
        for name in binaries:
            yield Task(f"cargo run {name}", ["cargo", "run", "--bin", name], START)
    elif binaries or (folder / "src" / "main.rs").is_file():
        yield Task("cargo run", ["cargo", "run"], START)
    everything = ["--workspace"] if "workspace" in cargo else []
    yield Task("cargo test", ["cargo", "test", *everything], TEST, live="cargo")
    yield Task("cargo build", ["cargo", "build", "--release", *everything], BUILD)
    yield Task("cargo clippy", ["cargo", "clippy", *everything], CHECK)
    yield Task("cargo fmt", ["cargo", "fmt", "--check"], CHECK)


def _go(folder, names):
    if any(re.search(r"^package main\b", _text(folder / n), re.M) for n in names if n.endswith(".go")):
        yield Task("go run", ["go", "run", "."], START)
    for entry in sorted((folder / "cmd").glob("*/*.go")):
        task = Task(f"go run {entry.parent.name}", ["go", "run", f"./cmd/{entry.parent.name}"], START)
        if entry.name == "main.go":
            yield task
    yield Task("go test", ["go", "test", "-json", "./..."], TEST, live="go")
    yield Task("go build", ["go", "build", "./..."], BUILD)
    yield Task("go vet", ["go", "vet", "./..."], CHECK)
    yield Task("go mod tidy", ["go", "mod", "tidy"], INSTALL)


def _maven(folder, names):
    maven = _wrapper(names, "mvnw", "mvn")
    if "spring-boot" in _text(folder / "pom.xml"):
        yield Task("spring-boot:run", [maven, "spring-boot:run"], START)
    yield Task("mvn test", [maven, "test"], TEST)
    yield Task("mvn package", [maven, "package"], BUILD)


def _gradle(folder, names):
    gradle = _wrapper(names, "gradlew", "gradle")
    script = "".join(_text(folder / n) for n in names if n.startswith("build.gradle"))
    if "springframework.boot" in script:
        yield Task("bootRun", [gradle, "bootRun"], START)
    elif re.search(r"\bapplication\b", script):
        yield Task("gradle run", [gradle, "run"], START)
    yield Task("gradle test", [gradle, "test"], TEST)
    yield Task("gradle build", [gradle, "build"], BUILD)


def _dotnet(folder, names):
    if any(n.endswith("proj") for n in names):
        yield Task("dotnet run", ["dotnet", "run"], START)
    yield Task("dotnet test", ["dotnet", "test"], TEST)
    yield Task("dotnet build", ["dotnet", "build"], BUILD)


def _php(folder, names):
    if "artisan" in names:
        yield Task("artisan serve", ["php", "artisan", "serve"], START)
        yield Task("artisan test", ["php", "artisan", "test"], TEST)
    for name in read_json(folder / "composer.json").get("scripts") or {}:
        if not name.startswith(("pre-", "post-")):
            yield Task(name, ["composer", "run", name], kind_of(name))
    yield Task("composer install", ["composer", "install"], INSTALL)


def _ruby(folder, names):
    if (folder / "bin" / "rails").is_file():
        yield Task("rails server", ["bundle", "exec", "rails", "server"], START)
        yield Task("rails test", ["bundle", "exec", "rails", "test"], TEST)
    elif "Rakefile" in names:
        yield Task("rake", ["bundle", "exec", "rake"], OTHER)
    if (folder / "spec").is_dir():
        yield Task("rspec", ["bundle", "exec", "rspec"], TEST)
    yield Task("bundle install", ["bundle", "install"], INSTALL)


def _elixir(folder, names):
    phoenix = ":phoenix" in _text(folder / "mix.exs")
    yield Task("phx.server" if phoenix else "mix run", ["mix", "phx.server" if phoenix else "run"], START)
    yield Task("mix test", ["mix", "test"], TEST)
    yield Task("mix deps.get", ["mix", "deps.get"], INSTALL)


def _dart(folder, names):
    tool = "flutter" if re.search(r"^\s*sdk:\s*flutter", _text(folder / "pubspec.yaml"), re.M) else "dart"
    yield Task(f"{tool} run", [tool, "run"], START)
    yield Task(f"{tool} test", [tool, "test"], TEST)
    yield Task(f"{tool} pub get", [tool, "pub", "get"], INSTALL)


def _swift(folder, names):
    yield Task("swift run", ["swift", "run"], START)
    yield Task("swift test", ["swift", "test"], TEST)
    yield Task("swift build", ["swift", "build"], BUILD)


def _zig(folder, names):
    yield Task("zig build run", ["zig", "build", "run"], START)
    yield Task("zig build test", ["zig", "build", "test"], TEST)
    yield Task("zig build", ["zig", "build"], BUILD)


def _cmake(folder, names):
    yield Task("cmake", ["cmake", "-S", ".", "-B", "build"], INSTALL)
    yield Task("cmake build", ["cmake", "--build", "build"], BUILD)
    yield Task("ctest", ["ctest", "--test-dir", "build", "--output-on-failure"], TEST)


def _just(folder, names):
    text = _text(folder / next(n for n in names if n.lower().lstrip(".") == "justfile"))
    for name in _once(re.findall(r"^@?([A-Za-z][\w-]*)(?:[ \t]+[^:\n]*)?:(?!=)", text, re.M)):
        yield Task(name, ["just", name], kind_of(name))


def _make(folder, names):
    text = _text(folder / next(n for n in ("GNUmakefile", "makefile", "Makefile") if n in names))
    for name in _once(re.findall(r"^([A-Za-z][\w.-]*)[ \t]*:(?![:=])", text, re.M)):
        yield Task(name, ["make", name], kind_of(name))


def _compose(folder, names):
    yield Task("compose up", ["docker", "compose", "up"], START)
    for name in ("ps", "logs", "down"):
        yield Task(f"compose {name}", ["docker", "compose", name], OTHER)
    yield Task("compose build", ["docker", "compose", "build"], BUILD)


def _web(folder, names):
    yield Task("index.html", ["python", "-m", "http.server", "8000", "--bind", "127.0.0.1"], START)


def _once(names):
    return list(dict.fromkeys(names))


TASKS_OF = {
    "python": _python,
    "node": _node,
    "deno": _deno,
    "rust": _rust,
    "go": _go,
    "maven": _maven,
    "gradle": _gradle,
    "dotnet": _dotnet,
    "php": _php,
    "ruby": _ruby,
    "elixir": _elixir,
    "dart": _dart,
    "swift": _swift,
    "zig": _zig,
    "cmake": _cmake,
    "just": _just,
    "make": _make,
    "compose": _compose,
    "web": _web,
}


def is_project(folder):
    """Whether a folder looks like somebody's project (to find them all at once)."""
    names, inside = _names(folder)
    return ".git" in inside or any(_says_so(s, names) for s in STACKS if s.id != "web")
