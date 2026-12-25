"""Creating the repository, commits, version tags and release zips."""

import os
from pathlib import Path

from orbit import ui
from orbit.core import project as P
from orbit.core import validators as V
from orbit.git import changes, repo
from orbit.git.runner import run, translate_error, translate_output
from orbit.i18n import t
from orbit.system import open_in_explorer
from orbit.ui import clip, style
from orbit.ui.dialogs import Button


def initialize():
    """Creates the repository. All the data is asked first: the repository is created only when everything is
    ready, so cancelling halfway does not leave a folder with half a Git. Returns None (the user said No),
    False (cancelled or failed) or True."""
    ui.say(style.yellow(t("git.init_not_repository")))
    if not ui.confirm(t("git.init_question")):
        return None
    new = {}
    for key, question in repo.IDENTITY:
        # Before the repository exists only the global settings count: inside another repository a plain
        # «git config» would read that repository's.
        if not run("config", "--global", "--get", key).out:
            value = ui.ask_text(t("git.identity_title"), t(question))
            if not value:
                ui.say(t("git.init_cancelled"))
                return False
            new[key] = value
    message = ui.ask_text(
        t("git.first_commit_title"), t("git.first_commit_field"), value=t("git.first_commit_default")
    ) or t("git.first_commit_default")
    created = run("init")
    if not created.ok:  # without this, the next commands would act on a repository of a parent folder
        ui.say(style.red(t("git.init_failed")))
        ui.say(style.red(created.error))
        return False
    run("symbolic-ref", "HEAD", "refs/heads/main")  # instead of «init -b»: works with Git older than 2.28
    for key, value in new.items():
        run("config", key, value)
    repo.ensure_gitignore(P.folder(), P.current.environments)
    run("add", *repo.pathspec())
    commit = run("commit", "-m", message)
    if commit.ok:
        ui.say(style.green(t("git.first_commit_done", message=message)))
        return True
    # Nothing to save (empty folder, or everything ignored): the first commit is made empty.
    if not repo.has_commits():
        empty = run("commit", "--allow-empty", "-m", message)
        if empty.ok:
            ui.say(style.yellow(t("git.first_commit_empty")))
            ui.say(style.green(t("git.first_commit_done", message=message)))
            return True
        commit = empty
    ui.say(style.red(t("git.first_commit_failed")))
    ui.say(style.red(translate_output(translate_error(commit.error))))
    return True


def make_commit():
    files = changes.read()
    if not files and not repo.merging():
        ui.say(t("git.nothing_to_save"))
        return
    commit_files([name for name, _ in files], everything=True)


def _can_add_to_last():
    """The last commit can still be changed without bothering anybody: it is only on this computer."""
    return (
        repo.has_commits()
        and not repo.merging()
        and not run("branch", "-r", "--contains", "HEAD", "--format=%(refname:short)").words
    )


def commit_files(names, everything):
    """Saves those files in a commit; the message is typed under their list."""
    marked = [name for name in repo.files_with_conflict_marks() if name in names]
    if marked:
        ui.say(style.yellow(t("git.conflict_marks")))
        for name in marked:
            ui.say(f"   - {name}")
        ui.say(style.gray(t("git.conflict_marks_hint")))
        return
    if not everything and repo.merging():
        ui.say(style.yellow(t("git.merge_needs_everything")))
        return
    buttons = [Button(t("common.save"), "ok", True)]
    if _can_add_to_last():
        buttons.append(Button(t("git.add_to_last"), "amend"))
    key, message = ui.dialog(
        t("git.commit_title"),
        [t("git.commit_files", n=len(names)), "", *(f"   {name}" for name in names)],
        [*buttons, Button(t("common.cancel"), "no")],
        field=t("git.commit_field"),
        validate=_message,
        esc="no",
    )
    if key == "no":
        ui.say(t("common.cancelled"))
        return
    if not repo.ensure_identity():
        return
    how = ["--amend", "--no-edit"] if key == "amend" else ["-m", message]
    if everything:
        added = run("add", *repo.pathspec())
        done = run("commit", *how, show=True) if added.ok else added
    else:
        added = run("add", names=names)
        done = run("commit", *how, "--only", show=True, names=names) if added.ok else added
    if done.ok:
        ui.say(style.green("✔ " + t("git.commit_done")))
    elif not added.ok:
        ui.say(style.red(added.error))


def _message(text):
    if not text:
        raise ValueError(t("git.commit_message_empty"))
    return text


def tag_version():
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    existing = run("tag", "--list").words
    version = ui.ask(
        t("git.tag_question"),
        lambda v: V.version_number(v, extra=lambda x: t("git.tag_exists", version=x) if x in existing else None),
    )
    if version and run("tag", version, show=True).ok:
        ui.say(style.green(t("git.tag_done", version=version)))


def ask_releases_folder(warning="", initial=""):
    """Asks where to save the zip (the path can be pasted with Ctrl+V). Returns (folder, keep) or None.
    `keep` is True to remember it as the project's releases folder; otherwise it is used only this time."""
    lines = []
    if warning:
        lines += [(warning, "yellow"), ""]
    lines += [t("git.releases_question"), (t("git.releases_hint"), "gray")]
    key, folder = ui.dialog(
        t("git.releases_title", name=P.current.name),
        lines,
        [
            Button(t("git.releases_once"), "once", True),
            Button(t("git.releases_keep"), "keep", True),
            Button(t("common.cancel"), "cancel"),
        ],
        field=t("git.releases_field"),
        value=initial,
        validate=lambda v: Path(V.plain_existing_folder(v)),
        esc="cancel",
        hint=t("git.releases_enter_hint"),
    )
    if key == "cancel":
        return None
    return folder, key == "keep"


def offer_location(archive):
    """Shows where the zip is. «Copiar» and «Abrir» keep the options open; «Salir» closes them."""
    ui.say(t("git.zip_file", path=archive))
    ui.say(t("git.zip_folder", path=archive.parent))

    def open_folder():
        open_in_explorer(archive.parent)
        return ""

    ui.choose(
        "",
        [t("git.zip_copy_path"), t("git.zip_open_folder"), t("git.zip_exit")],
        initial=2,
        actions={0: lambda: clip.copy(str(archive.parent)), 1: open_folder},
    )


def _releases_folder():
    """Where the zips of the project go: the folder of its settings or, without one, the one the user chooses."""
    saved = P.current.releases
    if saved and Path(saved).is_dir():
        return Path(saved)
    chosen = ask_releases_folder(
        t("git.releases_missing", path=saved) if saved else t("git.releases_none"), initial=saved
    )
    if chosen is None:
        return None
    target, keep = chosen
    if keep:
        try:
            P.current.set("releases", str(target))
            ui.say(style.green(t("git.releases_saved", path=target)))
        except (OSError, ValueError) as error:
            ui.say(style.red(t("git.releases_save_failed", error=error)))
            ui.say(style.gray(t("git.releases_this_time")))
    return target


def create_zip():
    """Creates the version zip using ONLY what is saved in the last commit."""
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    if repo.has_changes():
        ui.say(style.yellow(t("git.zip_unsaved_warning")))
        if not ui.confirm(t("git.continue_anyway")):
            return
    target = _releases_folder()
    if target is None:
        ui.say(t("common.cancelled"))
        return
    project = P.current
    version = ui.ask(t("git.zip_version_question"), V.version_number)
    if not version:
        return
    archive = target / f"{project.name} {version}.zip"
    if archive.exists():
        choice = ui.choose(t("git.zip_exists", name=archive.name), [t("git.overwrite"), t("common.cancel")], initial=1)
        if choice != 0:
            ui.say(t("git.zip_kept"))
            return
    unfinished = archive.with_suffix(".tmp")  # the old zip stays until the new one is complete
    try:
        if run(
            "archive",
            "--format=zip",
            f"--prefix={project.name}/",
            "-o",
            str(unfinished),
            "HEAD",
            *repo.pathspec(),
            show=True,
        ).ok:
            os.replace(unfinished, archive)
            ui.say(style.green(t("git.zip_done", path=archive)))
            offer_location(archive)
    except OSError as error:  # for example, the old zip is open in another program
        ui.say(style.red(t("git.zip_replace_failed", error=error)))
    finally:
        unfinished.unlink(missing_ok=True)
