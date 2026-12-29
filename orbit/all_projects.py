"""What is done with all the projects of the list at the same time: seeing if there is something new on GitHub, and how
much of the space that they take can be freed."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from orbit import home, ui
from orbit.core import project as P
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import back, item

AT_ONCE = 6  # projects looked at in parallel


def _with_all(projects, function):
    with ThreadPoolExecutor(AT_ONCE) as pool:
        return list(pool.map(function, projects))


def news():
    """What GitHub has that is not here, project by project. Only looks: nothing of any project changes."""
    from orbit.app import open_project
    from orbit.git import sync

    projects = [p for p in P.projects if (Path(p["folder"]) / ".git").exists()]
    if not projects:
        ui.say(t("tools.no_git_projects"))
        return
    answers = ui.wait(t("tools.asking"), _with_all, [p["folder"] for p in projects], sync.news_of)
    if answers is None:
        return
    home.read_again()
    order = {"behind": 0, "failed": 1, "same": 2, "alone": 3}
    found = sorted(zip(projects, answers, strict=True), key=lambda one: (order[one[1][0]], one[0]["name"].casefold()))
    said = {
        "behind": lambda n: style.yellow(t("panel.github_behind", n=n)),
        "failed": lambda _: style.red(t("tools.no_answer")),
        "same": lambda _: style.green("✓ " + t("tools.nothing_new")),
        "alone": lambda _: style.gray(t("tools.not_there")),
    }
    rows = [item(str(n), p["name"], said[how](count)) for n, (p, (how, count)) in enumerate(found, 1)]
    _choose(rows, "tools.news", lambda n: open_project(found[n][0]))


def space():
    """How much each project could free. Choosing one says what, and lets one mark it."""
    from orbit.project import clean

    projects = [p for p in P.projects if Path(p["folder"]).is_dir()]

    def freed(folder):
        try:
            return sum(map(clean.size_of, clean.candidates(Path(folder))))
        except OSError:
            return 0

    while True:
        sizes = ui.wait(t("clean.looking"), _with_all, [p["folder"] for p in projects], freed)
        found = sorted(zip(projects, sizes or (), strict=False), key=lambda one: -one[1])
        found = [(project, size) for project, size in found if size]
        if sizes is None:
            return
        if not found:
            ui.say(style.green("✓ " + t("clean.nothing")))
            return
        rows = [item(str(n), p["name"], clean.written(size)) for n, (p, size) in enumerate(found, 1)]

        def one(number, found=found):
            P.activate(found[number][0])
            try:
                clean.clean()
            finally:
                P.deactivate()

        if not _choose(rows, "tools.space", one, right=clean.written(sum(size for _, size in found)), once=True):
            return


def _choose(rows, title, do, right="", once=False):
    """A list of projects. `once`: after doing something with one the list has to be made again."""
    focus = None
    while True:
        ui.clear()
        header = [style.head(t("list.tools"), t(title), right=style.gray(right))]
        focus = ui.menu([*rows, back()], header=header, focus=focus, numbers=True)
        if focus == "0":
            return False
        ui.clear()
        do(int(focus) - 1)
        ui.pause_if_unseen()
        if once:
            return True
