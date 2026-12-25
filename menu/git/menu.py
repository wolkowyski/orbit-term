"""The Git menu: the first 18 options keep the order and numbers they always had (the help texts refer to them
by number); the trash and GitHub come after them. Grouped in sections, with search, recent actions and Ctrl+K."""
import shutil

from menu import actions, ui
from menu.core import project as P
from menu.git import branches, changes, history, rename, repo, sync, trash_menu, versions
from menu.i18n import t
from menu.ui import style
from menu.ui.menu_screen import item, section

AREA = "git.menu_name"
SECTIONS = {  # the section that starts at each number
    "1": "git.section_versions", "4": "git.section_changes", "7": "git.section_history",
    "13": "git.section_branches", "18": "git.section_maintenance", "20": "git.section_github",
}
OPTIONS = [  # (number, action id, text key, function, dangerous)
    ("1", "git:commit", "git.option_commit", versions.make_commit, False),
    ("2", "git:tag", "git.option_tag", versions.tag_version, False),
    ("3", "git:zip", "git.option_zip", versions.create_zip, False),
    ("4", "git:status", "git.option_status", changes.show_status, False),
    ("5", "git:diff", "git.option_diff", changes.show_diff, False),
    ("6", "git:discard", "git.option_discard", changes.discard_changes, True),
    ("7", "git:history", "git.option_history", history.show_history, False),
    ("8", "git:show_commit", "git.option_show_commit", history.show_commit, False),
    ("9", "git:revert", "git.option_revert", history.revert_to_commit, False),
    ("10", "git:rename", "git.option_rename", rename.rename_commit, False),
    ("11", "git:recover", "git.option_recover", history.recover_commits, False),
    ("12", "git:delete_last", "git.option_delete_last", history.delete_last_commits, True),
    ("13", "git:branches", "git.option_branches", branches.show_branches, False),
    ("14", "git:new_branch", "git.option_new_branch", branches.create_branch, False),
    ("15", "git:switch_branch", "git.option_switch_branch", branches.switch_branch, False),
    ("16", "git:merge", "git.option_merge", branches.merge_branch, False),
    ("17", "git:delete_branch", "git.option_delete_branch", branches.delete_branch, True),
    ("18", "git:delete_repo", "git.option_delete_repo", branches.delete_repository, True),
    ("19", "git:trash", "git.option_trash", trash_menu.trash_menu, False),
    ("20", "git:upload", "git.option_upload", sync.upload, False),
    ("21", "git:download", "git.option_download", sync.download, False),
    ("22", "git:connection", "git.option_connection", sync.connection, False),
]


def _section_of(number):
    current = None
    for start, key in SECTIONS.items():
        if int(number) >= int(start):
            current = key
    return current


def _in_repository(function):
    """Git options reached from the general search also need Git and a repository."""
    def call():
        if ensure_repository():
            function()
    return call


for _number, _id, _label, _function, _danger in OPTIONS:
    actions.register(_id, _label, _in_repository(_function), path=(AREA, _section_of(_number)), danger=_danger)


def git_available():
    if shutil.which("git") is None:
        ui.say(style.red(t("git.not_installed")))
        ui.say(t("git.install_hint"))
        return False
    return True


def ensure_repository():
    """True if the project folder has a repository (it offers to create one when it does not)."""
    if not git_available():
        return False
    if (P.folder() / ".git").exists():
        return True
    created = versions.initialize()
    if created:
        ui.pause()  # to read the result of the first commit before the menu is drawn again
    return bool(created)


def entries():
    rows = []
    for number, action_id, label, _, danger in OPTIONS:
        if number in SECTIONS:
            rows.append(section(t(SECTIONS[number])))
        rows.append(item(number, t(label), danger=danger))
    rows.append(item("0", t("git.back_to_main"), keep=True))
    return rows


def git_menu(open_search=None):
    """The Git menu. If the folder has no repository yet, it offers to create one."""
    if not git_available():
        ui.pause()
        return
    if not (P.folder() / ".git").exists():
        created = versions.initialize()
        if created is None:   # the user said No: straight back to the menu
            return
        ui.pause()
        if not created:
            return
    while True:
        ui.clear()
        header = [style.title(t("git.menu_name")) + t("git.current_branch", name=style.green(repo.current_branch()))]
        if repo.merging():
            header.append(style.yellow(t("git.merge_half_done")))
        header.append("")
        choice = ui.menu(entries(), header=header, shortcuts={"ctrl+k": "@search"})
        if choice == "0":
            return
        if choice == "@search":
            if open_search:
                open_search()
        else:
            action_id = next(o[1] for o in OPTIONS if o[0] == choice)
            ui.clear()
            actions.run(action_id)
        if not (P.folder() / ".git").exists():
            ui.say(style.gray(t("git.repository_gone")))
            ui.pause()
            return
