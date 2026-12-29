"""The project's packages: which ones are out of date and changing them, with the tool of each technology."""

import json
import re
import subprocess
from collections import namedtuple

from orbit import stacks, ui
from orbit.core import project as P
from orbit.i18n import about, t
from orbit.project import runner
from orbit.stacks import INSTALL, OTHER, Task
from orbit.ui import style
from orbit.ui.dialogs import Button
from orbit.ui.menu_screen import back, item, section

# Each value is a command; the names go at the end of add, remove and update. The ones that begin with `read` turn
# what their command writes into something to choose from, and without them it is shown as it comes:
# read (outdated): [(name, version now, new version)].  read_has (has): [(name, version)] of what is installed.
# read_lacks (lacks): [name] of what the project asks for and is not there.
# find: function (name) -> command, and read_find: function (name, exit code, text) -> [(name, version, what it is)], the
# one with that name first, and maybe others like it.
FIELDS = (
    """name listing outdated update_all add remove update suffix read has read_has lacks read_lacks find read_find"""
)
Tool = namedtuple("Tool", FIELDS, defaults=(None, None, None, None, "", *[None] * 7))
ITS_OWN = ("pip", "setuptools", "wheel")  # what every Python has, that nobody added


def _pip(output):
    return [(p["name"], p["version"], p["latest_version"]) for p in json.loads(output or "[]")]


def _npm(output):
    return [
        (name, p.get("current", "—"), p["latest"])
        for name, p in sorted(json.loads(output or "{}").items())
        if isinstance(p, dict) and "latest" in p and p.get("current") != p["latest"]
    ]


def _pip_has(output):
    return [(p["name"], p["version"]) for p in json.loads(output or "[]") if p["name"] not in ITS_OWN]


def _pip_would_install(output):
    return [p["metadata"] for p in json.loads(output)["install"]]


def _pip_find(name, code, output):
    """pip says nothing of the ones that are already there."""
    if code:
        return []
    found = [(p["name"], p["version"], p.get("summary", "")) for p in _pip_would_install(output)]
    return found or [(name, "", t("deps.already"))]


def _npm_has(output):
    return [(name, p.get("version", "")) for name, p in sorted(_npm_tree(output).items()) if p.get("version")]


def _npm_lacks(output):
    return [name for name, p in sorted(_npm_tree(output).items()) if p.get("missing") or p.get("invalid")]


def _npm_tree(output):
    data = json.loads(output or "{}")
    data = data[0] if isinstance(data, list) and data else data  # pnpm: one for each folder
    return {**data.get("dependencies", {}), **data.get("devDependencies", {})}


def _npm_find(name, code, output):
    if code:
        return []
    found = json.loads(output)
    found = found[-1] if isinstance(found, list) else found
    return [(found["name"], found["version"], found.get("description") or "")]


def _cargo_find(name, code, output):
    """«serde = "1.0.2"    # A framework to…», the closest ones first."""
    found = re.findall(r'^(\S+) = "([^"]+)"\s*(?:# (.*))?$', output, re.M) if not code else []
    return sorted(found, key=lambda one: one[0] != name)


def _python(_folder):
    pip = ["python", "-m", "pip"]
    dry = [*pip, "install", "--dry-run", "--quiet", "--disable-pip-version-check", "--report", "-"]
    asks = (_folder / "requirements.txt").is_file()
    return Tool(
        "pip",
        [*pip, "list", "--disable-pip-version-check"],
        [*pip, "list", "--outdated", "--format=json", "--disable-pip-version-check"],
        None,
        [*pip, "install"],
        [*pip, "uninstall", "-y"],
        [*pip, "install", "--upgrade"],
        read=_pip,
        has=[*pip, "list", "--format=json", "--disable-pip-version-check"],
        read_has=_pip_has,
        lacks=[*dry, "-r", "requirements.txt"] if asks else None,
        read_lacks=lambda output: [p["name"] for p in _pip_would_install(output)],
        find=lambda name: [*dry, "--no-deps", name],
        read_find=_pip_find,
    )


def _node(folder):
    names = {entry.name for entry in folder.iterdir()}
    tool = stacks.package_manager(names, stacks.read_json(folder / "package.json"))
    install = [tool, "install" if tool == "npm" else "add"]
    json_too = tool in ("npm", "pnpm")
    return Tool(
        tool,
        ["bun", "pm", "ls"] if tool == "bun" else [tool, "list"],
        [tool, "outdated", *(["--json"] if json_too else [])],
        None,
        install,
        [tool, "uninstall" if tool == "npm" else "remove"],
        install,
        "@latest",
        _npm if json_too else None,
        [tool, "ls", "--json", "--depth=0"] if json_too else None,
        _npm_has,
        [tool, "ls", "--json", "--depth=0"] if tool == "npm" else None,
        _npm_lacks,
        (lambda name: [tool, "view", name, "name", "version", "description", "--json"]) if json_too else None,
        _npm_find,
    )


TOOLS = {
    "python": _python,
    "node": _node,
    "rust": Tool(
        "cargo",
        ["cargo", "tree", "--depth", "1"],
        ["cargo", "update", "--dry-run"],
        ["cargo", "update"],
        ["cargo", "add"],
        ["cargo", "remove"],
        has=["cargo", "metadata", "--no-deps", "--format-version=1"],
        read_has=lambda output: sorted(
            {(d["name"], d["req"]) for package in json.loads(output)["packages"] for d in package["dependencies"]}
        ),
        find=lambda name: ["cargo", "search", name, "--limit", "6"],
        read_find=_cargo_find,
    ),
    "go": Tool(
        "go",
        ["go", "list", "-m", "all"],
        ["go", "list", "-u", "-m", "all"],
        ["go", "get", "-u", "./..."],
        ["go", "get"],
    ),
    "php": Tool(
        "composer",
        ["composer", "show"],
        ["composer", "outdated"],
        ["composer", "update"],
        ["composer", "require"],
        ["composer", "remove"],
        has=["composer", "show", "--direct", "--format=json"],
        read_has=lambda output: [(p["name"], p["version"]) for p in json.loads(output or "{}").get("installed", [])],
    ),
    "ruby": Tool(
        "bundler",
        ["bundle", "list"],
        ["bundle", "outdated"],
        ["bundle", "update"],
        ["bundle", "add"],
        ["bundle", "remove"],
    ),
    "dotnet": Tool(
        "dotnet",
        ["dotnet", "list", "package"],
        ["dotnet", "list", "package", "--outdated"],
        None,
        ["dotnet", "add", "package"],
        ["dotnet", "remove", "package"],
    ),
    "dart": Tool(
        "dart",
        ["dart", "pub", "deps", "--style=compact"],
        ["dart", "pub", "outdated"],
        ["dart", "pub", "upgrade"],
        ["dart", "pub", "add"],
        ["dart", "pub", "remove"],
    ),
    "elixir": Tool("mix", ["mix", "deps"], ["mix", "hex.outdated"], ["mix", "deps.update", "--all"]),
}


def places():
    """[(tool, folder, its install task or None)] of the project and of the folders inside it with their own."""
    found = []
    everything = stacks.look(P.folder()).tasks
    for inside in dict.fromkeys(["", *(task.folder for task in everything)]):
        for stack in stacks.look(P.folder() / inside).stacks:
            tool = TOOLS.get(stack.id)
            tool = tool(P.folder() / inside) if callable(tool) and not isinstance(tool, Tool) else tool
            if tool:
                install = next(
                    (
                        task
                        for task in everything
                        if task.kind == INSTALL and task.folder == inside and task.source == stack.name
                    ),
                    None,
                )
                if install or not inside:
                    found.append((tool, inside, install))
    return found


def packages_menu():
    focus = None
    while True:
        ui.clear()
        rows, chosen = [], {}
        for tool, inside, install in places():
            rows.append(section(tool.name + (f" · {inside}/" if inside else "")))
            options = [
                (
                    "deps.install",
                    install and (lambda task=install, tool=tool, inside=inside: install_what_lacks(tool, inside, task)),
                ),
                ("deps.outdated", lambda tool=tool, inside=inside: outdated(tool, inside)),
                ("deps.list", lambda tool=tool, inside=inside: _run(tool.listing, inside)),
                ("deps.add", tool.add and (lambda tool=tool, inside=inside: add(tool, inside))),
                (
                    "deps.remove",
                    tool.remove and (lambda tool=tool, inside=inside: remove(tool, inside)),
                ),
                (
                    "deps.update_all",
                    tool.update_all and (lambda tool=tool, inside=inside: _run(tool.update_all, inside)),
                ),
            ]
            for name, function in options:
                if function:
                    number = str(len(chosen) + 1)
                    chosen[number] = function
                    rows.append(item(number, t(name), about=about(name.replace(".", ":"))))
        if not chosen:
            ui.say(t("deps.none"))
            return
        choice = ui.menu(
            [*rows, back()],
            focus=focus,
            numbers=True,
            header=[style.head(P.current.name, t("main.option_deps"))],
        )
        if choice == "0":
            return
        focus = choice
        ui.clear()
        chosen[choice]()
        ui.pause_if_unseen()


def _run(command, inside):
    """Returns whether it went well."""
    return runner.run_task(Task(command[0], command, OTHER, inside)) == 0


def _read(command, inside, said, read):
    """What a tool answers, already read, without showing it. None if it could not answer, or nobody wanted to wait."""
    ready = runner.prepare(Task(command[0], command, OTHER, inside))
    answer = ready and ui.wait(said, _output, *ready)
    try:
        return read(answer[1]) if answer else None
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None


def _output(command, folder, variables):
    """(exit code, what it writes)."""
    done = subprocess.run(
        command, cwd=folder, env=variables, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    return done.returncode, done.stdout.decode("utf-8", "replace")


def install_what_lacks(tool, inside, task):
    """Installs what the project asks for and is not there. If nothing is missing it says so: installing everything
    again is only for who wants to."""
    lacks = _read(tool.lacks, inside, t("deps.checking"), tool.read_lacks) if tool.lacks else None
    if lacks is None:
        runner.run_task(task)
        return
    if lacks:
        said = [t("deps.lacks", n=len(lacks)), "", *(f"   - {name}" for name in lacks)]
        buttons = [Button(t("deps.install_these", n=len(lacks)), "install"), Button(t("common.cancel"), "no")]
    else:
        said = [("✓ " + t("deps.nothing_lacks"), "ok")]
        buttons = [Button(t("deps.outdated"), "outdated"), Button(t("deps.install_anyway"), "install")]
        buttons.append(Button(t("common.back"), "no"))
    key, _ = ui.dialog(t("deps.install"), said, buttons, esc="no")
    ui.clear()
    if key == "install":
        runner.run_task(task)
    elif key == "outdated":
        outdated(tool, inside)


def _typed_names(title):
    key, names = ui.dialog(
        t(title),
        [t("deps.which"), (t("deps.which_hint"), "hint")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("deps.names"),
        validate=package_names,
        esc="no",
    )
    ui.clear()
    return names if key == "ok" else None


def add(tool, inside):
    """Looks for the packages that the user types and, seeing what each one is, adds the ones that are marked."""
    names = _typed_names("deps.add")
    if not names:
        return
    if tool.find:
        names = _found(tool, inside, names)
        ui.clear()
        if not names:
            return
    if _run([*tool.add, *names], inside):
        _write_down(tool, inside, names, added=True)


def _found(tool, inside, names):
    """The names to add, or None. Whatever the tool cannot say is added as it was typed."""
    asked = [(name, runner.prepare(Task(tool.name, tool.find(_alone(name)), OTHER, inside))) for name in names]
    if any(ready is None for _, ready in asked):
        return None

    def look():
        return [(name, tool.read_find(_alone(name), *_output(*ready))) for name, ready in asked]

    try:
        answers = ui.wait(t("deps.searching"), look)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return names
    if answers is None:
        return None
    things, chosen, marked = [], [], []
    for typed, found in answers:
        there = bool(found) and found[0][0].lower().replace("_", "-") == _alone(typed).lower().replace("_", "-")
        if not there:
            things.append((typed, style.red(t("deps.not_found"))))
            chosen.append(None)
        for number, (name, version, what) in enumerate(found):
            if there and number == 0:
                marked.append(len(things))
            elif there:
                break  # the others like it are only for the ones that were not found
            things.append((name, f"{style.green(version)}  {what}".strip()))
            chosen.append(typed if there else name)
    header = [style.head(P.current.name, t("deps.add"))]
    picked = ui.check(things, lambda n: t("deps.add_these", n=n), marked=marked, header=header)
    return [chosen[i] for i in picked or () if chosen[i]]


def _alone(name):
    """A package without its version: «vue@3», «django>=5», «uvicorn[standard]»."""
    return re.split(r"(?<!^)@|[<>=~!\[;]", name)[0]


def remove(tool, inside):
    """Takes out the ones that are marked among what is installed."""
    installed = _read(tool.has, inside, t("deps.looking_installed"), tool.read_has) if tool.has else None
    if installed is None:
        names = _typed_names("deps.remove")
    elif not installed:
        ui.say(t("deps.nothing_installed"))
        return
    else:
        header = [style.head(P.current.name, t("deps.remove"))]
        things = [(name, style.gray(version)) for name, version in installed]
        picked = ui.check(things, lambda n: t("deps.remove_these", n=n), marked=(), header=header)
        names = [installed[i][0] for i in picked or ()]
        ui.clear()
    if names and _run([*tool.remove, *names], inside):
        _write_down(tool, inside, names, added=False)


def _write_down(tool, inside, names, added):
    """pip installs and nothing else: what was added (or taken out) is left written in requirements.txt too, if the
    project has one and the user wants to. The other tools do it by themselves."""
    path = P.folder() / inside / "requirements.txt"
    if tool.name != "pip" or not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    lines = text.splitlines()
    alone = {_plain(name) for name in names}
    there = {_plain(line) for line in lines if line.strip() and not line.lstrip().startswith(("#", "-"))}
    changed = [name for name in names if (_plain(name) in there) != added]
    if not changed:
        return
    question = t("deps.write_down" if added else "deps.cross_out", names=", ".join(changed))
    if not ui.yes_no("requirements.txt", [question], focus=0):
        return
    lines = [*lines, *changed] if added else [line for line in lines if _plain(line) not in alone]
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        ui.tell(t("deps.written"))
    except OSError as error:
        ui.say(style.red(t("settings.save_failed", error=error)))


def _plain(name):
    """The same name however it is written, also with its version."""
    return re.sub(r"[-_.]+", "-", _alone(name.strip()).strip()).lower()


def package_names(text):
    names = text.replace(",", " ").split()
    if not names or any(name.startswith("-") for name in names):  # an option is not a package
        raise ValueError(t("deps.bad_names"))
    return names


def outdated(tool, inside):
    """Looks for new versions and updates the ones the user marks."""
    if tool.read is None:
        _run(tool.outdated, inside)
        return
    ready = runner.prepare(Task(tool.name, tool.outdated, OTHER, inside))
    if ready is None:
        return
    command, folder, variables = ready
    process = subprocess.Popen(
        command, cwd=folder, env=variables, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    written = ui.wait_process(process, t("deps.looking"))
    if written is None:
        return
    try:
        found = tool.read(written[0].decode("utf-8", "replace"))
    except (ValueError, KeyError, TypeError, AttributeError):
        ui.say(style.red(t("deps.failed")))
        ui.say(written[1].decode("utf-8", "replace").strip())
        return
    if not found:
        ui.say(style.green("✓ " + t("deps.all_new")))
        return
    marked = ui.check(
        [(name, f"{style.gray(now)} → {style.green(new)}") for name, now, new in found],
        lambda n: t("deps.update_these", n=n),
        marked=(),
        header=[style.head(P.current.name, t("deps.outdated"))],
    )
    if marked:
        ui.clear()
        _run([*tool.update, *(found[i][0] + tool.suffix for i in marked)], inside)
