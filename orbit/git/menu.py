"""The Git menu: how the repository is, the options of the catalog with a tab for each kind of thing, and a button with
what makes sense to do now."""

import shutil

from orbit import actions, catalog, ui
from orbit.core import project as P
from orbit.core import trash
from orbit.git import repo, stash, versions
from orbit.git.runner import run
from orbit.i18n import t
from orbit.project import status as state
from orbit.ui import panel, style
from orbit.ui.menu_screen import back, item, section
from orbit.ui.text import cut, width


def ensure_repository():
    """True if the project folder has a repository (it offers to create one when it does not)."""
    if shutil.which("git") is None:
        ui.say(style.red(t("git.not_installed")))
        ui.say(t("git.install_hint"))
        return False
    if (P.folder() / ".git").exists():
        return True
    created = versions.initialize()
    if created is not None:
        ui.pause()  # to read the result of the first commit before the menu is drawn again
    return bool(created)


def next_step(status):
    """(the action that makes sense now, what it would do), or None if everything is up to date."""
    if repo.merging():
        return "git:changes", t("git.next_merge")
    if status.behind:
        return "git:download", t("git.next_download", n=status.behind)
    if status.changes:
        return "git:commit", t("git.next_commit", n=status.changes)
    if status.ahead:
        return "git:upload", t("git.next_upload", n=status.ahead)
    if status.commit and not status.upstream:
        return "git:upload", t("git.next_first_upload")
    return None


def _beside(status):
    """What is known of some options: how much there is of each thing."""
    branches, aside = len(run("for-each-ref", "--format=%(refname)", "refs/heads").lines), len(stash.kept())
    changes = style.yellow(f"● {status.changes}") if status.changes else ""
    return {
        "git:commit": changes,
        "git:changes": changes,
        "git:stash": str(aside) if aside else "",
        "git:upload": style.cyan(f"↑{status.ahead}") if status.ahead else "",
        "git:download": style.red(f"↓{status.behind}") if status.behind else "",
        "git:branches": str(branches) if branches > 1 else "",
        "git:trash": str(kept) if (kept := len(trash.entries(P.current.folder_text))) else "",
    }


def _state(status):
    """How the repository is, in one row: what is not saved, what is not on GitHub and the last commit, that is cut if
    it does not fit. The branch is already at the top."""

    def row(columns):
        between = style.gray("  ·  ")
        first = between.join([panel.changes(status), panel.github(status)])
        commit = panel.last_commit(status, max(20, columns - width(first) - width(between)))
        return [cut(first + between + commit, columns), ""]

    return row


def git_menu():
    if not ensure_repository():
        return
    focus = None
    while (P.folder() / ".git").exists():
        ui.clear()
        status = state.read(P.current.data)
        rows, beside, step = [], _beside(status), next_step(status)
        for title, options in catalog.GIT_TABS:
            rows.append(section(t(title)))
            for action_id, label, _, danger in options:
                action = actions.get(action_id)
                if action.when is None or action.when():
                    extra = beside.get(action_id, "")
                    rows.append(item(action_id, t(label), extra, danger=danger, about=action.about()))
        if step:
            rows.append(item("@next", step[1], about=t("git.next_about"), foot=True))
        rows.append(back())
        header = [style.head(P.current.name, t("git.menu_name"), right=style.green(status.branch))]
        header.append(_state(status))
        if repo.merging():
            header += [style.yellow(t("git.merge_half_done")), ""]
        choice = ui.menu(
            rows,
            header=header,
            shortcuts={"ctrl+k": "@search"},
            keys_help=t("menu.help_bar_tabs"),
            focus=focus,
            tabs=True,
            numbers=True,
        )
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice == "@search":
            from orbit.app import search_everything

            search_everything()
        else:
            actions.run(step[0] if choice == "@next" else choice)
    ui.say(style.gray(t("git.repository_gone")))
    ui.pause()
