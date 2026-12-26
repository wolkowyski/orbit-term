"""The list of everything Orbit can do: one line per action. Menus, Ctrl+K and the recent actions are built from it."""

from orbit.actions import register
from orbit.core import project as P

PROJECT, GIT, CODE, SETTINGS = "main.area", "git.menu_name", "code.title", "settings.title"


def uses_python():
    from orbit import stacks

    return any(stack.id == "python" for stack in stacks.look(P.folder()).stacks)


def has_gh():
    import shutil

    return shutil.which("gh") is not None


# The Git menu: (id, text key of the name, function, dangerous), under the text key of each section. First what is used
# every day; the rest is seen with «see more».
GIT_SECTIONS = [
    (
        "git.section_changes",
        [
            ("git:commit", "git.option_commit", "git.versions:make_commit", False),
            ("git:changes", "git.option_changes", "git.changes_screen:show", False),
            ("git:stash", "git.option_stash", "git.stash:stash_menu", False),
            ("git:discard", "git.option_discard", "git.changes:discard_changes", True),
        ],
    ),
    (
        "git.section_history",
        [
            ("git:history", "git.option_history", "git.history:show_history", False),
            ("git:search", "git.option_search", "git.history:search_commits", False),
            ("git:revert", "git.option_revert", "git.history:revert_to_commit", False),
        ],
    ),
    (
        "git.section_branches",
        [
            ("git:branches", "git.option_branches", "git.branches:show_branches", False),
            ("git:new_branch", "git.option_new_branch", "git.branches:create_branch", False),
            ("git:switch_branch", "git.option_switch_branch", "git.branches:switch_branch", False),
            ("git:merge", "git.option_merge", "git.branches:merge_branch", False),
        ],
    ),
    (
        "git.section_github",
        [
            ("git:upload", "git.option_upload", "git.sync:upload", False),
            ("git:download", "git.option_download", "git.sync:download", False),
            ("git:github", "git.option_github", "git.github:github_menu", False),
        ],
    ),
]
GIT_MORE = [
    (
        "git.section_versions",
        [
            ("git:release", "git.option_release", "git.release:publish", False),
            ("git:tag", "git.option_tag", "git.versions:tag_version", False),
            ("git:zip", "git.option_zip", "git.versions:create_zip", False),
        ],
    ),
    (
        "git.section_more_history",
        [
            ("git:summary", "git.option_summary", "git.changes:show_summary", False),
            ("git:show_commit", "git.option_show_commit", "git.history:choose_and_show", False),
            ("git:rename", "git.option_rename", "git.rename:rename_commit", False),
            ("git:recover", "git.option_recover", "git.history:recover_commits", False),
        ],
    ),
    (
        "git.section_maintenance",
        [
            ("git:connection", "git.option_connection", "git.sync:connection", False),
            ("git:trash", "git.option_trash", "git.trash_menu:trash_menu", False),
            ("git:delete_last", "git.option_delete_last", "git.history:delete_last_commits", True),
            ("git:delete_branch", "git.option_delete_branch", "git.branches:delete_branch", True),
            ("git:delete_repo", "git.option_delete_repo", "git.branches:delete_repository", True),
        ],
    ),
]
CODE_OPTIONS = [
    ("code:files", "code.option_files", "project.files_screen:show"),
    ("code:search", "code.option_search", "project.code:search_text"),
    ("code:todo", "code.option_todo", "project.code:show_marks"),
    ("code:stats", "code.option_stats", "project.code:show_statistics"),
    ("code:clean", "code.option_clean", "project.clean:clean"),
]
SETTINGS_GROUPS = [
    ("settings.group_general", ["name", "folder_text", "start", "tests_command", "separate_terminal"]),
    (
        "settings.group_version",
        ["version_file", "version_variable", "releases", "excluded", "notes_file", "version_and_notes"],
    ),
    ("settings.group_python", ["environments", "tests", "qt_variable"]),
    ("settings.group_editor", ["editor", "use_colors"]),
]


def load():
    """Registers every action (once)."""
    register("run:start", "main.option_start", "project.runner:start_program", path=(PROJECT,))
    register("run:tests", "main.option_tests", "project.runner:run_tests", path=(PROJECT,))
    register("run:commands", "main.option_commands", "project.commands:commands_menu", path=(PROJECT,))
    register("notes:open", "main.option_notes", "project.notes:notes_menu", path=(PROJECT,))
    register("open:menu", "main.option_open", "project.open_with:open_menu", path=(PROJECT,))
    for name in ("editor", "folder", "terminal", "web"):
        register(f"open:{name}", f"open.{name}", f"project.open_with:open_{name}", path=(PROJECT, "main.option_open"))
    register("deps:menu", "main.option_deps", "project.packages:packages_menu", path=(PROJECT,))
    register("venv:create", "venv.create_new", "project.venvs:create_and_register", path=(PROJECT,), when=uses_python)
    register("code:menu", "main.option_code", "project.code:code_menu", path=(PROJECT,), remember=False)
    for action_id, label, function in CODE_OPTIONS:
        register(action_id, label, function, path=(PROJECT, CODE))
    register("git:menu", "main.option_git", "git.menu:git_menu", path=(PROJECT,), remember=False)
    for title, options in [*GIT_SECTIONS, *GIT_MORE]:
        for action_id, label, function, danger in options:
            register(
                action_id,
                label,
                function,
                path=(GIT, title),
                danger=danger,
                before="git.menu:ensure_repository",
                when=has_gh if action_id == "git:github" else None,
            )
    register("search:menu", "main.search_title", "app:search_everything", path=(PROJECT,), remember=False)
    register("settings:menu", "main.option_settings", "project.settings_menu:settings_menu", path=(PROJECT,))
    for title, fields in SETTINGS_GROUPS:
        register(
            f"settings:group:{title}",
            title,
            "project.settings_menu:settings_group",
            args=(title,),
            path=(PROJECT, SETTINGS),
        )
        for field in fields:
            register(
                f"settings:edit:{field}",
                f"settings.{field}",
                "project.settings_menu:edit_one",
                args=(field,),
                path=(PROJECT, SETTINGS, title),
                keywords=f"settings.{field}_help",
            )
