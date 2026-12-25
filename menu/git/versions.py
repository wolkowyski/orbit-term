"""Creating the repository, commits, version tags and release zips."""
import os
from pathlib import Path

from menu import ui
from menu.core import project as P
from menu.core import validators as V
from menu.git import repo
from menu.git.runner import run, translate_error, translate_output
from menu.i18n import t
from menu.system import open_in_explorer
from menu.ui import clip, style
from menu.ui.dialogs import Button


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
    message = ui.ask_text(t("git.first_commit_title"), t("git.first_commit_field"),
                          value=t("git.first_commit_default")) or t("git.first_commit_default")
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
    if not repo.has_changes() and not repo.merging():
        ui.say(t("git.nothing_to_save"))
        return
    marked = repo.files_with_conflict_marks()
    if marked:
        ui.say(style.yellow(t("git.conflict_marks")))
        for name in marked:
            ui.say(f"   - {name}")
        ui.say(style.gray(t("git.conflict_marks_hint")))
        return

    def validate(text):
        if not text:
            raise ValueError(t("git.commit_message_empty"))
        return text
    # A screen of its own: the changes above (scroll with the wheel) and the message typed below.
    key, message = ui.dialog(t("git.commit_title"), repo.status_lines(),
                             [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
                             field=t("git.commit_field"), validate=validate, esc="no")
    if key != "ok":
        ui.say(t("common.cancelled"))
        return
    if not repo.ensure_identity():
        return
    run("add", *repo.pathspec(), show=True)
    run("commit", "-m", message, show=True)


def tag_version():
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    existing = run("tag", "--list").words
    version = ui.ask(t("git.tag_question"), lambda v: V.version_number(
        v, extra=lambda x: t("git.tag_exists", version=x) if x in existing else None))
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
        t("git.releases_title", name=P.current.name), lines,
        [Button(t("git.releases_once"), "once", True), Button(t("git.releases_keep"), "keep", True),
         Button(t("common.cancel"), "cancel")],
        field=t("git.releases_field"), value=initial, validate=lambda v: Path(V.plain_existing_folder(v)),
        esc="cancel", hint=t("git.releases_enter_hint"))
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
    ui.choose("", [t("git.zip_copy_path"), t("git.zip_open_folder"), t("git.zip_exit")], initial=2,
              actions={0: lambda: clip.copy(str(archive.parent)), 1: open_folder})


def create_zip():
    """Creates the version zip using ONLY what is saved in the last commit."""
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    if repo.has_changes():
        ui.say(style.yellow(t("git.zip_unsaved_warning")))
        if not ui.confirm(t("git.continue_anyway")):
            return
    project = P.current
    saved = project.releases
    if saved and Path(saved).is_dir():
        target = Path(saved)
    else:
        warning = t("git.releases_missing", path=saved) if saved else t("git.releases_none")
        chosen = ask_releases_folder(warning, initial=saved)
        if chosen is None:
            ui.say(t("common.cancelled"))
            return
        target, keep = chosen
        if keep:
            try:
                project.set("releases", str(target))
                ui.say(style.green(t("git.releases_saved", path=target)))
            except (OSError, ValueError) as error:
                ui.say(style.red(t("git.releases_save_failed", error=error)))
                ui.say(style.gray(t("git.releases_this_time")))
    version = ui.ask(t("git.zip_version_question"), V.version_number)
    if not version:
        return
    archive = target / f"{project.name} {version}.zip"
    if archive.exists():
        choice = ui.choose(t("git.zip_exists", name=archive.name), [t("git.overwrite"), t("common.cancel")],
                           initial=1)
        if choice != 0:
            ui.say(t("git.zip_kept"))
            return
    unfinished = archive.with_suffix(".tmp")   # the old zip stays until the new one is complete
    try:
        if run("archive", "--format=zip", f"--prefix={project.name}/", "-o", str(unfinished), "HEAD",
               *repo.pathspec(), show=True).ok:
            os.replace(unfinished, archive)
            ui.say(style.green(t("git.zip_done", path=archive)))
            offer_location(archive)
    except OSError as error:  # for example, the old zip is open in another program
        ui.say(style.red(t("git.zip_replace_failed", error=error)))
    finally:
        unfinished.unlink(missing_ok=True)
