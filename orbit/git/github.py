"""What is on GitHub: pull requests, issues and the automatic checks, through GitHub's own program (gh)."""

import json
import subprocess
from datetime import datetime

from orbit import ui
from orbit.core import project as P
from orbit.git import repo
from orbit.git.runner import run
from orbit.i18n import about, t
from orbit.project.open_with import web_address
from orbit.project.status import ago
from orbit.system import open_page
from orbit.ui import style
from orbit.ui.menu_screen import back, item


def ask(*args):
    """What gh answers, as data. None if it could not (and it says why)."""
    try:
        process = subprocess.Popen(
            ["gh", *args], cwd=P.folder(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
    except OSError as error:
        ui.say(style.red(t("run.could_not_run", error=error)))
        return None
    written = ui.wait_process(process, t("sync.talking"))
    if written is None:
        return None
    try:
        if process.returncode == 0:
            return json.loads(written[0].decode("utf-8", "replace") or "[]")
    except ValueError:
        pass
    ui.say(style.red(t("github.failed")))
    ui.say(style.gray(written[1].decode("utf-8", "replace").strip()))
    return None


def github_menu():
    if not web_address():
        ui.say(style.yellow(t("sync.not_connected")))
        return
    focus = None
    while True:
        ui.clear()
        rows = [
            item("1", t("github.pulls"), about=about("github:pulls")),
            item("2", t("github.issues"), about=about("github:issues")),
            item("3", t("github.checks"), about=about("github:checks")),
            item("4", t("github.new_pull"), about=about("github:new_pull")),
            item("5", t("open.web"), about=web_address()),
        ]
        choice = ui.menu(
            [*rows, back()],
            header=[style.head(P.current.name, "GitHub", right=style.green(repo.current_branch()))],
            focus=focus,
            numbers=True,
        )
        if choice == "0":
            return
        focus = choice
        ui.clear()
        {"1": pulls, "2": issues, "3": checks, "4": new_pull, "5": lambda: open_page(web_address())}[choice]()
        ui.pause_if_unseen()


def _when(text):
    try:
        return ago(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return ""


def _browse(rows, title):
    """A list whose rows open in the browser. rows: [(text, beside, address)]"""
    if not rows:
        ui.say(style.green("✓ " + t("github.nothing")))
        return
    focus = None
    while True:
        focus = ui.menu(
            [*(item(str(n), text, extra) for n, (text, extra, _) in enumerate(rows, 1)), back()],
            header=[style.head(P.current.name, "GitHub", title), style.gray(t("github.opens")), ""],
            focus=focus,
        )
        if focus == "0":
            return
        open_page(rows[int(focus) - 1][2])


def pulls():
    found = ask("pr", "list", "--limit", "50", "--json", "number,title,author,isDraft,url,updatedAt,reviewDecision")
    if found is not None:
        _browse(
            [
                (
                    f"#{p['number']}  {p['title']}",
                    " · ".join(
                        filter(
                            None,
                            [
                                t("github.draft")
                                if p["isDraft"]
                                else t(f"github.{p['reviewDecision'].lower()}")
                                if p.get("reviewDecision")
                                else "",
                                p["author"]["login"],
                                _when(p["updatedAt"]),
                            ],
                        )
                    ),
                    p["url"],
                )
                for p in found
            ],
            t("github.pulls"),
        )


def issues():
    found = ask("issue", "list", "--limit", "50", "--json", "number,title,author,url,updatedAt,labels")
    if found is not None:
        _browse(
            [
                (
                    f"#{i['number']}  {i['title']}",
                    " · ".join(
                        [*(label["name"] for label in i["labels"][:2]), i["author"]["login"], _when(i["updatedAt"])]
                    ),
                    i["url"],
                )
                for i in found
            ],
            t("github.issues"),
        )


def checks():
    found = ask(
        "run", "list", "--limit", "30", "--json", "displayTitle,workflowName,headBranch,status,conclusion,url,updatedAt"
    )
    if found is None:
        return
    marks = {
        "success": style.green("✓"),
        "failure": style.red("✘"),
        "cancelled": style.gray("■"),
        "": style.yellow("●"),
    }
    _browse(
        [
            (
                f"{marks.get(r['conclusion'], style.gray('·'))}  {r['displayTitle']}",
                f"{r['workflowName']} · {r['headBranch']} · {_when(r['updatedAt'])}",
                r["url"],
            )
            for r in found
        ],
        t("github.checks"),
    )


def new_pull():
    """The page that starts a pull request with the current branch, once it is uploaded."""
    branch = repo.current_branch()
    if not repo.on_a_branch():
        return
    if not run("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}").ok:
        ui.say(style.yellow(t("sync.branch_not_there", branch=branch)))
        return
    open_page(f"{web_address()}/compare/{branch}?expand=1")
    ui.say(style.green(t("open.opened", name=t("github.pull_of", branch=branch))))
