"""GitHub (or any other server): connecting the project, uploading its commits and versions, bringing what is
there, and bringing a whole project the first time (clone). Everything is said in plain words, and Git never
waits for a password on the menu's screen: if the server asks to sign in, the menu explains how."""

import os
import re
import subprocess
from pathlib import Path

from orbit import ui
from orbit.core import files
from orbit.core import project as P
from orbit.git import repo
from orbit.git.branches import merge_into_current
from orbit.git.runner import Result, command, environment, result_of, run
from orbit.i18n import t
from orbit.ui import programs, style
from orbit.ui.dialogs import Button

REMOTE = "origin"
PATIENCE = 40  # seconds for a server to answer, when several are asked at the same time
GAVE_UP = "the user did not want to wait"
# What Git says when the server wants a sign-in (or the address is wrong): then the menu explains instead.
_SIGN_IN = (
    "could not read username",
    "authentication failed",
    "permission denied",
    "terminal prompts disabled",
    "repository not found",
    "host key verification failed",
    "could not read from remote repository",
    "invalid username or password",
)


_NO_CONNECTION = ("could not resolve host", "unable to access", "connection timed out", "network is unreachable")


def _network_env():
    """Git and SSH never stop to ask: the question would appear over the menu's screen, where nobody can answer."""
    more = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    if not (os.environ.get("GIT_SSH_COMMAND") or os.environ.get("GIT_SSH") or run("config", "core.sshCommand").out):
        more["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    return environment(**more)


def remote_run(*args):
    """Git with the server. While it takes, the screen says so and lets the user give up."""
    try:
        process = subprocess.Popen(
            command(args),
            cwd=P.folder(),
            env=_network_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        return Result(False, "", t("git.cannot_run", error=error))
    written = ui.wait_process(process, t("sync.talking"))
    return Result(False, "", GAVE_UP) if written is None else result_of(process.returncode, *written)


def explain_failure(result):
    """Says why talking to the server failed, in plain words."""
    error = result.error.lower()
    if result.error is GAVE_UP:
        ui.say(t("common.cancelled"))
    elif any(sign in error for sign in _SIGN_IN):
        ui.say(style.red(t("sync.sign_in_needed")))
        for line in t("sync.sign_in_help").split("\n"):
            ui.say(style.gray(line))
    elif any(sign in error for sign in _NO_CONNECTION):
        ui.say(style.red(t("sync.no_connection")))
    else:
        ui.say(style.red(t("sync.failed")))
        ui.say(result.error)


def remote_url():
    return run("remote", "get-url", REMOTE).out


def valid_url(value):
    value = value.strip()
    if re.match(r"^(https?|ssh|git|file)://\S+$", value) or re.match(r"^[\w.-]+@[\w.-]+:\S+$", value):
        return value
    if value and Path(value).expanduser().exists():
        return os.path.abspath(Path(value).expanduser())
    raise ValueError(t("sync.url_invalid"))


def name_from_url(url):
    """«https://github.com/ana/mi-app.git» -> «mi-app»."""
    return re.split(r"[/:\\]", url.rstrip("/\\"))[-1].removesuffix(".git")


def ensure_remote():
    """True if the project has a server; if not, offers to connect it now."""
    if remote_url():
        return True
    ui.say(style.yellow(t("sync.not_connected")))
    if not ui.confirm(t("sync.connect_now")):
        return False
    return connect()


def connect():
    """Asks its address and saves it. True if connected."""
    key, url = ui.dialog(
        t("sync.connect_title"),
        [t("sync.connect_intro"), "", (t("sync.connect_hint"), "hint")],
        [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("sync.url_field"),
        validate=valid_url,
        esc="no",
    )
    if key != "ok":
        ui.say(t("common.cancelled"))
        return False
    result = run("remote", "add", REMOTE, url)
    if not result.ok:
        ui.say(style.red(result.error))
        return False
    ui.say(style.green(t("sync.connected", url=url)))
    return True


def connection():
    """Connect the project, or see, change or remove its connection."""
    url = remote_url()
    if not url:
        if connect() and ui.confirm(t("sync.upload_now")):
            upload()
        return
    action = ui.choose(t("sync.connected_to", url=url), [t("sync.change_url"), t("sync.disconnect"), t("common.back")])
    if action == 0:
        key, new = ui.dialog(
            t("sync.connect_title"),
            [t("sync.change_intro")],
            [Button(t("common.save"), "ok", True), Button(t("common.cancel"), "no")],
            field=t("sync.url_field"),
            value=url,
            validate=valid_url,
            esc="no",
        )
        if key == "ok":
            run("remote", "set-url", REMOTE, new)
            ui.say(style.green(t("sync.connected", url=new)))
    elif action == 1 and ui.yes_no(
        t("sync.disconnect_title"), [t("sync.disconnect_intro", url=url), "", (t("sync.disconnect_safe"), "gray")]
    ):
        run("remote", "remove", REMOTE)
        ui.say(style.green(t("sync.disconnected")))


def _counts(upstream):
    counts = run("rev-list", "--left-right", "--count", f"{upstream}...HEAD").words
    return (int(counts[0]), int(counts[1])) if len(counts) == 2 else (0, 0)


def _tags_to_upload():
    local = set(run("tag", "--merged", "HEAD").words)
    listing = remote_run("ls-remote", "--tags", REMOTE)
    remote = {line.split("refs/tags/", 1)[1].removesuffix("^{}") for line in listing.lines if "refs/tags/" in line}
    return sorted(local - remote)


def upload(asked=False):
    """Uploads the current branch's commits (and its versions) to the server. `asked`: the user already said yes."""
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    if not repo.on_a_branch() or not ensure_remote():
        return
    branch = repo.current_branch()
    fetched = remote_run("fetch", "--quiet", REMOTE)
    if not fetched.ok:
        explain_failure(fetched)
        return
    upstream = f"{REMOTE}/{branch}"
    exists = run("rev-parse", "--verify", "--quiet", upstream).ok
    behind, ahead = _counts(upstream) if exists else (0, int(run("rev-list", "--count", "HEAD").out or 0))
    tags = _tags_to_upload()
    if repo.has_changes():
        ui.say(style.yellow(t("sync.unsaved_not_uploaded")))
    if behind and not ahead:
        ui.say(style.yellow(t("sync.behind_first", n=behind)))
        if ui.confirm(t("sync.bring_now")):
            download()
        return
    if not ahead and not tags:
        ui.say(style.green(t("sync.nothing_to_upload")))
        return
    if behind:
        choice = _both_moved(behind, ahead)
        if choice == "bring":
            download()
            return
        agreed = choice == "force"
    else:
        agreed = asked or _agree_to_upload(branch, f"{upstream}..HEAD" if exists else "HEAD", ahead, tags)
    if not agreed:
        ui.say(t("common.cancelled"))
        return
    _push(branch, tags, new=not exists, force=bool(behind))


def _both_moved(behind, ahead):
    """The server and this computer have commits the other lacks: "bring" them first, "force" (after typing a word,
    because it deletes the ones of the server) or None."""
    warning = (t("sync.force_warning", n=behind), "warning")
    choice, _ = ui.dialog(
        t("sync.upload_title"),
        [
            (t("sync.diverged", behind=behind, ahead=ahead), "yellow"),
            "",
            t("sync.diverged_bring_first"),
            "",
            warning,
        ],
        [Button(t("sync.bring_first"), "bring"), Button(t("sync.force"), "force"), Button(t("common.cancel"), "no")],
        esc="no",
    )
    if choice == "force" and not ui.confirm_typing(t("sync.force_title"), [warning], t("sync.word_force")):
        return None
    return choice if choice != "no" else None


def _agree_to_upload(branch, commits, ahead, tags):
    lines = [t("sync.will_upload", n=ahead, branch=branch), ""]
    lines += [f"   - {line}" for line in run("log", "--oneline", commits, "-n", "15").lines]
    if ahead > 15:
        lines.append(style.gray(t("sync.and_more", n=ahead - 15)))
    if tags:
        lines += ["", t("sync.tags_too", names=", ".join(tags))]
    return ui.yes_no(t("sync.upload_title"), lines)


def _push(branch, tags, new, force):
    args = ["push", "--force-with-lease" if force else "--quiet", REMOTE, branch]
    if new or not run("rev-parse", "--verify", "--quiet", "@{u}").ok:
        args.insert(1, "--set-upstream")
    pushed = remote_run(*args)
    if not pushed.ok:
        explain_failure(pushed)
        return
    ui.say(style.green(t("sync.uploaded", branch=branch, url=remote_url())))
    if tags:
        pushed = remote_run("push", "--quiet", REMOTE, *[f"refs/tags/{tag}" for tag in tags])
        if pushed.ok:
            ui.say(style.green(t("sync.tags_uploaded", names=", ".join(tags))))
        else:
            ui.say(style.red(t("sync.tags_not_uploaded", names=", ".join(tags))))
            explain_failure(pushed)


def download():
    """Brings what the server has for the current branch."""
    if not repo.on_a_branch() or not ensure_remote():
        return
    branch = repo.current_branch()
    fetched = remote_run("fetch", "--quiet", "--tags", REMOTE)
    if not fetched.ok:
        explain_failure(fetched)
        return
    upstream = f"{REMOTE}/{branch}"
    if not run("rev-parse", "--verify", "--quiet", upstream).ok:
        ui.say(style.yellow(t("sync.branch_not_there", branch=branch)))
        return
    behind, ahead = _counts(upstream)
    if not behind:
        ui.say(style.green(t("sync.nothing_to_bring")))
        return
    if not repo.require_clean():
        return
    incoming = run("log", "--oneline", f"HEAD..{upstream}", "-n", "15").lines
    ui.say(t("sync.will_bring", n=behind))
    for line in incoming:
        ui.say(f"   - {line}")
    if not ahead:
        if not ui.confirm(t("sync.bring_question")):
            ui.say(t("common.cancelled"))
            return
        with repo.keep_excluded():
            result = run("merge", "--ff-only", upstream)
        if result.ok:
            ui.say(style.green(t("sync.brought", n=behind)))
        else:
            ui.say(style.red(t("sync.failed")))
            ui.say(result.error)
        return
    ui.say("")
    ui.say(style.yellow(t("sync.both_changed", n=ahead)))
    if not ui.confirm(t("sync.merge_question")):
        ui.say(t("common.cancelled"))
        return
    if merge_into_current(upstream, branch):
        ui.say(t("sync.merge_then_upload"))


def news_of(folder):
    """("behind", commits that the server has and this folder does not), ("same", 0), ("alone", 0) if its branch is not
    on a server, or ("failed", 0). It can be asked of several folders at the same time."""
    if not run("rev-parse", "--verify", "--quiet", "@{u}", cwd=folder).ok:
        return "alone", 0
    try:
        done = subprocess.run(
            command(["fetch", "--quiet"]),
            cwd=folder,
            env=_network_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=PATIENCE,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "failed", 0
    if done.returncode:
        return "failed", 0
    behind = int(run("rev-list", "--count", "HEAD..@{u}", cwd=folder).out or 0)
    return ("behind", behind) if behind else ("same", 0)


def look_for_news():
    """Asks the server what there is, without touching anything of the project."""
    if not repo.on_a_branch() or not ensure_remote():
        return
    fetched = remote_run("fetch", "--quiet", "--tags", REMOTE)
    if not fetched.ok:
        explain_failure(fetched)
        return
    upstream = f"{REMOTE}/{repo.current_branch()}"
    behind = _counts(upstream)[0] if run("rev-parse", "--verify", "--quiet", upstream).ok else 0
    if behind:
        ui.tell(t("sync.there_is_news", n=behind), warn=True)
    else:
        ui.tell(t("sync.nothing_to_bring"))


def clone(parent):
    """Brings a whole project from the server into a new folder inside `parent`. Returns the folder, or
    None."""
    key, url = ui.dialog(
        t("sync.clone_title"),
        [t("sync.clone_intro"), "", (t("sync.connect_hint"), "hint")],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("sync.url_field"),
        validate=valid_url,
        esc="no",
    )
    if key != "ok":
        return None
    name = name_from_url(url)

    def free_folder(value):
        folder = Path(value).expanduser()
        if not folder.is_dir():
            raise ValueError(t("validate.folder_missing"))
        if (folder / name).exists():
            raise ValueError(t("sync.clone_exists", name=name))
        return folder

    key, folder = ui.dialog(
        t("sync.clone_title"),
        [t("sync.clone_where", name=name)],
        [Button(t("common.continue"), "ok", True), Button(t("common.cancel"), "no")],
        field=t("wizard.folder_field"),
        value=str(parent),
        validate=free_folder,
        esc="no",
    )
    if key != "ok":
        return None
    ui.clear()
    target = folder / name
    try:
        process = programs.start(command(["clone", "--progress", url, str(target)]), folder, _network_env())
    except OSError as error:
        ui.say(style.red(t("git.cannot_run", error=error)))
        ui.pause()
        return None
    stopped = ui.watch_process(process, header=[t("sync.cloning", url=url)], close_when_done=True)
    if stopped or process.wait() != 0:
        if stopped:
            ui.say(t("common.cancelled"))
            if target.is_dir():  # half a project
                files.remove_tree(target)
        else:
            explain_failure(Result(False, "", "\n".join(line.text for line in ui.current().transcript.lines)))
        ui.pause()
        return None
    ui.say(style.green(t("sync.cloned", folder=target)))
    return str(target)
