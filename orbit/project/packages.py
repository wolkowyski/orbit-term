"""The project's packages: which ones are out of date and changing them, with the tool of each technology."""

import json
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

# Each value is a command; the names go at the end of add, remove and update. read: turns what `outdated` writes into
# [(name, version now, new version)], for the tools that can say it in JSON; the others are shown as they come.
Tool = namedtuple(
    "Tool",
    "name listing outdated update_all add remove update suffix read",
    defaults=(None, None, None, None, "", None),
)


def _pip(output):
    return [(p["name"], p["version"], p["latest_version"]) for p in json.loads(output or "[]")]


def _npm(output):
    return [
        (name, p.get("current", "—"), p["latest"])
        for name, p in sorted(json.loads(output or "{}").items())
        if isinstance(p, dict) and "latest" in p and p.get("current") != p["latest"]
    ]


def _python(_folder):
    pip = ["python", "-m", "pip"]
    return Tool(
        "pip",
        [*pip, "list", "--disable-pip-version-check"],
        [*pip, "list", "--outdated", "--format=json", "--disable-pip-version-check"],
        None,
        [*pip, "install"],
        [*pip, "uninstall", "-y"],
        [*pip, "install", "--upgrade"],
        read=_pip,
    )


def _node(folder):
    names = {entry.name for entry in folder.iterdir()}
    tool = stacks.package_manager(folder, names, stacks.read_json(folder / "package.json"))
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
                ("deps.install", install and (lambda task=install: runner.run_task(task))),
                ("deps.outdated", lambda tool=tool, inside=inside: outdated(tool, inside)),
                ("deps.list", lambda tool=tool, inside=inside: _run(tool.listing, inside)),
                ("deps.add", tool.add and (lambda tool=tool, inside=inside: change("deps.add", tool.add, inside))),
                (
                    "deps.remove",
                    tool.remove and (lambda tool=tool, inside=inside: change("deps.remove", tool.remove, inside)),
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
    runner.run_task(Task(command[0], command, OTHER, inside))


def change(title, command, inside):
    """Adds or removes the packages the user types."""
    key, names = ui.dialog(
        t(title),
        [t("deps.which"), (t("deps.which_hint"), "gray")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("deps.names"),
        validate=package_names,
        esc="no",
    )
    if key == "ok":
        ui.clear()
        _run([*command, *names], inside)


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
