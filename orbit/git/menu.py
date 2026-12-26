"""The Git menu: its options are the ones of the catalog, in sections."""

import shutil

from orbit import actions, catalog, ui
from orbit.core import project as P
from orbit.git import repo, versions
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import back, item, section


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


def git_menu():
    if not ensure_repository():
        return
    focus = None
    while (P.folder() / ".git").exists():
        ui.clear()
        rows = []
        for more, sections in ((False, catalog.GIT_SECTIONS), (True, catalog.GIT_MORE)):
            for title, options in sections:
                rows.append(section(t(title), more=more))
                for action_id, label, _, danger in options:
                    action = actions.get(action_id)
                    if action.when is None or action.when():
                        rows.append(item(action_id, t(label), danger=danger, about=action.about(), more=more))
        rows.append(back())
        header = [style.head(P.current.name, t("git.menu_name"), right=style.green(repo.current_branch()))]
        if repo.merging():
            header += [style.yellow(t("git.merge_half_done")), ""]
        choice = ui.menu(rows, header=header, shortcuts={"ctrl+k": "@search"}, focus=focus)
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice == "@search":
            from orbit.app import search_everything

            search_everything()
        else:
            actions.run(choice)
    ui.say(style.gray(t("git.repository_gone")))
    ui.pause()
