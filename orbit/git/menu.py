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
        rows, chosen = [], {}
        for title, options in catalog.GIT_SECTIONS:
            rows.append(section(t(title)))
            for action_id, label, _, danger in options:
                action = actions.get(action_id)
                if action.when is None or action.when():
                    number = str(len(chosen) + 1)
                    chosen[number] = action_id
                    rows.append(item(number, t(label), danger=danger, about=action.about()))
        rows.append(back(t("main.back_to_project")))
        header = [style.head(P.current.name, t("git.menu_name"), right=style.green(repo.current_branch()))]
        if repo.merging():
            header += [style.yellow(t("git.merge_half_done")), ""]
        choice = ui.menu(rows, header=header, shortcuts={"ctrl+k": "@search"}, focus=focus, help_bar=t("git.help_bar"))
        if choice == "0":
            return
        focus = choice
        ui.clear()
        if choice == "@search":
            from orbit.app import search_everything

            search_everything()
        else:
            actions.run(chosen[choice])
    ui.say(style.gray(t("git.repository_gone")))
    ui.pause()
