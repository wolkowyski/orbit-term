"""The command line: «orbit» opens the list of projects; the rest are shortcuts to do one thing without entering."""

import argparse
import sys
from pathlib import Path

from orbit import __version__, i18n
from orbit.constants import env
from orbit.core import python


def _parser(t):
    parser = argparse.ArgumentParser(prog="orbit", description=t("cli.about"), add_help=False)
    parser.add_argument("project", nargs="?", help=t("cli.project"))
    parser.add_argument("-h", "--help", action="help", help=t("cli.help"))
    parser.add_argument("-V", "--version", action="version", version=f"orbit {__version__}", help=t("cli.version"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-l", "--list", action="store_true", help=t("cli.list"))
    group.add_argument("-a", "--add", metavar=t("cli.folder"), nargs="?", const=".", help=t("cli.add"))
    group.add_argument("-r", "--run", metavar=t("cli.task"), nargs="?", const="", help=t("cli.run"))
    group.add_argument("-t", "--test", action="store_true", help=t("cli.test"))
    group.add_argument("--tasks", action="store_true", help=t("cli.tasks"))
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    python.release_libraries()
    if python.STANDALONE and argv[:1] == [python.FLAG]:
        python.run(argv[1:])
        return
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():  # through a pipe, Windows would use its old alphabet
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv:
        from orbit import app

        app.main()
        return
    from orbit.core import preferences

    preferences.load()
    i18n.load(env("LANG") or preferences.get("idioma") or None)
    options = _parser(i18n.t).parse_args(argv)
    try:
        code = _do(options)
    except KeyboardInterrupt:
        code = 130
    sys.exit(code)


def _do(options):
    from orbit import app, catalog
    from orbit.core import project as P
    from orbit.i18n import t
    from orbit.term.factory import plain_text_has_colors
    from orbit.ui import style

    catalog.load()
    style.use_theme("clasico")
    style.set_enabled(plain_text_has_colors())
    warning = P.load()
    if warning:
        print(warning, file=sys.stderr)
    if options.list:
        _print_list()
        return 0
    if options.add is not None:
        return _add(options.add)
    name = options.project
    if name is None and options.run and find(options.run):  # «orbit --run web»: the project, not a task
        name, options.run = options.run, ""
    data = find(name) if name else find(".")
    if data is None:
        print(t("cli.not_found", name=name or Path.cwd()), file=sys.stderr)
        print(t("cli.not_found_hint"), file=sys.stderr)
        return 2
    if not (options.tasks or options.test or options.run is not None):
        app.main(first=data)
        return 0
    if not Path(data["carpeta"]).is_dir():
        print(t("main.folder_gone", path=data["carpeta"]), file=sys.stderr)
        return 2
    P.activate(data)
    from orbit.project import runner

    if options.tasks:
        for task in runner.all_tasks():
            print(f"{task.folder + ':' if task.folder else ''}{task.name:<24} {style.gray(runner.shown(task))}")
        return 0
    task = _wanted_task(runner, options)
    if task is None:
        print(t("cli.no_task", name=options.run or data["nombre"]), file=sys.stderr)
        return 2
    return _run(runner, task)


def _wanted_task(runner, options):
    if options.test:
        return runner.tests_task()
    if not options.run:
        return runner.start_task()
    return next((k for k in runner.all_tasks() if options.run in (k.name, f"{k.folder}:{k.name}")), None)


def _run(runner, task):
    """Runs a task in this same terminal, with its keyboard, and returns its exit code."""
    import subprocess

    ready = runner.prepare(task)
    if ready is None:
        return 127
    command, folder, variables = ready
    return subprocess.run(command, cwd=folder, env=variables, shell=isinstance(command, str)).returncode


def find(name):
    """A project by its name (or the start of it) or by a folder that is it or is inside it."""
    from orbit.core import project as P

    folder = Path(name).resolve()
    if name in (".", "..") or any(c in name for c in "/\\") or folder.is_dir():
        inside = [p for p in P.projects if folder.is_relative_to(Path(p["carpeta"]).resolve())]
        if inside:
            return max(inside, key=lambda p: len(p["carpeta"]))
    wanted = name.casefold()
    exact = [p for p in P.projects if p["nombre"].casefold() == wanted]
    starts = [p for p in P.projects if p["nombre"].casefold().startswith(wanted)]
    return exact[0] if exact else starts[0] if len(starts) == 1 else None


def _print_list():
    from concurrent.futures import ThreadPoolExecutor

    from orbit.core import project as P
    from orbit.home import in_order
    from orbit.project import status
    from orbit.ui import panel
    from orbit.ui.text import pad, width

    projects = in_order(P.projects)
    names = max((width(p["nombre"]) for p in projects), default=0)
    with ThreadPoolExecutor(4) as readers:
        for project, state in zip(projects, readers.map(status.read, projects), strict=True):
            what = panel.brief(state) if state.exists else i18n.t("list.missing")
            tech = state.stack.name if state.stack else ""
            print(f"{pad(project['nombre'], names)}  {pad(tech, 10)}  {pad(what, 16)}  {project['carpeta']}")


def _add(folder):
    from orbit.core import validators as V
    from orbit.project import wizard
    from orbit.ui import style

    try:
        folder = V.project_folder(str(Path(folder).resolve()))
    except ValueError as error:
        print(style.red(str(error)), file=sys.stderr)
        return 2
    return 0 if wizard.add_folder(folder) else 1
