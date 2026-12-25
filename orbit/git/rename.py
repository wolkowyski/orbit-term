"""Renaming a commit (the last one or an older one), taking care of tags and branches, and undoing it."""

import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from orbit import constants as C
from orbit import ui
from orbit.core import project as P
from orbit.git import repo
from orbit.git.pickers import choose_branch, choose_commit
from orbit.git.runner import environment as runner_environment
from orbit.git.runner import run
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import item

# Helper scripts Git runs during the rebase. They get their data from environment variables.
_SEQUENCE_SCRIPT = """import os, sys
path = sys.argv[-1]
target = os.environ["ORBIT_RENAME_HASH"]


def matches(h):
    return bool(h) and (target.startswith(h) or h.startswith(target))


out = []
with open(path, encoding="utf-8") as file:
    lines = file.read().splitlines(keepends=True)
for line in lines:
    parts = line.split()
    if len(parts) >= 2 and parts[0] == "pick" and matches(parts[1]):
        line = line.replace("pick", "reword", 1)
    elif len(parts) >= 3 and parts[0] == "merge" and parts[1] == "-C" and matches(parts[2]):
        line = line.replace("-C", "-c", 1)
    out.append(line)
with open(path, "w", encoding="utf-8") as file:
    file.write("".join(out))
"""

_MESSAGE_SCRIPT = """import os, shutil, sys
shutil.copyfile(os.environ["ORBIT_RENAME_MSG"], sys.argv[-1])
"""


def message_body(message):
    """What a commit message says after its first line (and the blank line after it)."""
    lines = message.strip("\n").splitlines()
    return "\n".join(lines[1:]).strip("\n")


def signatures(*range_args):
    """{hash: signature} of the commits in the range. The signature has neither the message nor the parents,
    so each old commit can be paired with its rewritten version."""
    out = run("log", "--format=%H|%T|%an|%ae|%ad", "--date=raw", *range_args).lines
    return dict(line.split("|", 1) for line in out if "|" in line)


def pair(old, new):
    """({old hash: new hash}, {hashes that could not be paired for sure})."""
    repeated = Counter(old.values())
    by_signature = {}
    for new_hash, signature in new.items():
        by_signature.setdefault(signature, []).append(new_hash)
    mapping, unsure = {}, set()
    for old_hash, signature in old.items():
        candidates = by_signature.get(signature, [])
        if len(candidates) == 1 and repeated[signature] == 1:
            mapping[old_hash] = candidates[0]
        else:
            unsure.add(old_hash)
    return mapping, unsure


def branch_tips():
    out = run("for-each-ref", "refs/heads", "--format=%(refname:short)|%(objectname)").lines
    return dict(line.rsplit("|", 1) for line in out if "|" in line)


def rename_commit():
    """Option 10: rename a commit, or undo an earlier rename (back to the backup)."""
    action = ui.menu(
        [
            item("1", t("git.rename_one")),
            item("2", t("git.rename_undo"), danger=True),
            item("0", t("common.cancel"), keep=True),
        ],
        header=[style.head(P.current.name, t("git.option_rename"))],
    )
    if action == "1":
        rename_one()
    elif action == "2":
        restore_backup()


def rename_one():
    if not repo.on_a_branch() or not repo.require_clean() or not repo.ensure_identity():
        return
    target = choose_commit(t("git.pick_commit_to_rename"), branch_only=True)
    if not target:
        return
    target = run("rev-parse", target).out
    head = run("rev-parse", "HEAD").out
    is_last = target == head
    parent = run("rev-parse", "--verify", "--quiet", f"{target}^")
    base = parent.out if parent.ok else None
    range_args = ["-1", "HEAD"] if is_last else ([f"{base}..HEAD"] if base else ["HEAD"])
    with_merges = (not is_last) and bool(run("rev-list", "--merges", *range_args).out)

    old_message = run("log", "-1", "--format=%s", target).out
    body = message_body(run("log", "-1", "--format=%B", target).out)
    ui.say("")
    ui.say(t("git.rename_current", message=style.yellow(old_message)))
    new_message = ui.ask(t("git.rename_question"))
    if not new_message:
        return

    old = signatures(*range_args)
    affected = {target}
    if not is_last:
        affected |= set(run("rev-list", "--ancestry-path", f"{target}..HEAD").words)
    tags, annotated = repo.tags_on(affected)
    tips = branch_tips()
    own_branch = repo.current_branch()

    def not_ours(branch):
        return branch == own_branch or branch.startswith(C.BACKUP_BRANCH_PREFIX)

    movable = [b for b, h in tips.items() if not not_ours(b) and h in affected]
    containing = run("branch", "--contains", target, "--format=%(refname:short)").words
    with_own_history = [b for b in containing if not not_ours(b) and b not in movable]

    warnings = [t("git.rename_old_line", message=old_message), t("git.rename_new_line", message=new_message), ""]
    if is_last:
        warnings.append(t("git.rename_last_note"))
    else:
        warnings += [(t("git.rename_rewrite_count", n=len(affected)), "warning"), t("git.rename_codes_change")]
        if with_merges:
            warnings.append((t("git.rename_merges_kept"), "yellow"))
    if tags:
        warnings.append((t("git.rename_tags_move", names=", ".join(n for n, _ in tags)), "yellow"))
    if annotated:
        warnings.append((t("git.rename_annotated", names=", ".join(annotated)), "warning"))
    if with_own_history:
        warnings.append((t("git.rename_branches_kept", names=", ".join(with_own_history)), "yellow"))
    if body:
        warnings.append((t("git.rename_body_kept"), "gray"))
    published = run("branch", "-r", "--contains", target, "--format=%(refname:short)").words
    if published:
        warnings.append((t("git.rename_published", names=", ".join(published)), "warning"))
    confirmed = (
        ui.yes_no(t("git.rename_title_one"), warnings)
        if is_last
        else ui.confirm_typing(t("git.rename_title_many"), warnings, t("git.word_rename"))
    )
    if not confirmed:
        ui.say(t("common.cancelled"))
        return
    to_move = []
    if movable and ui.confirm(t("git.rename_move_branches", names=", ".join(movable))):
        to_move = movable

    backup = None
    if not is_last:  # a backup only when several commits are rebuilt
        backup = f"{C.BACKUP_BRANCH_PREFIX}{datetime.now():%Y%m%d-%H%M%S}"
        if not run("branch", backup, "HEAD").ok:
            ui.say(style.red(t("git.rename_backup_failed")))
            return
        note = ["origen|" + own_branch]
        note += [f"tag|{n}|{h}" for n, h in tags]
        note += [f"rama|{n}|{tips[n]}" for n in to_move]
        run("config", f"branch.{backup}.description", "\n".join(note))

    full_message = new_message + ("\n\n" + body if body else "")
    if is_last:
        if not run("commit", "--amend", "-m", full_message).ok:
            ui.say(style.red(t("git.rename_failed_message")))
            return
    else:
        result = _rebase_rewording(target, base, full_message, with_merges)
        if result.returncode != 0:
            run("rebase", "--abort")
            run("branch", "-D", backup)
            ui.say(style.red(t("git.rename_failed")))
            ui.say((result.stdout + result.stderr).strip())
            return

    new = signatures(*range_args)
    mapping, unsure = pair(old, new)
    if len(new) != len(old):
        ui.say(style.red(t("git.rename_mismatch")))
        if backup:
            ui.say(t("git.rename_backup_where", name=backup))
        return
    moved, not_moved = [], []
    for name, commit in tags:
        if commit in unsure:
            not_moved.append(name)
        elif mapping[commit] != commit:
            run("tag", "-f", name, mapping[commit])
            moved.append(name)
    for name in to_move:
        commit = tips[name]
        if commit in unsure:
            not_moved.append(name)
        elif mapping[commit] != commit:
            run("branch", "-f", name, mapping[commit])
            moved.append(name)
    ui.say("")
    ui.say(style.green(t("git.rename_done", message=new_message)))
    if moved:
        ui.say(style.green(t("git.rename_moved", names=", ".join(moved))))
    if not_moved:
        ui.say(style.red(t("git.rename_not_moved", names=", ".join(not_moved))))
    if backup:
        ui.say(style.gray(t("git.rename_backup_note", name=backup)))


def _rebase_rewording(target, base, message, with_merges):
    folder = Path(tempfile.mkdtemp(prefix="orbit_"))
    try:
        message_file = folder / "message.txt"
        message_file.write_text(message + "\n", encoding="utf-8")
        sequence = folder / "sequence.py"
        sequence.write_text(_SEQUENCE_SCRIPT, encoding="utf-8")
        editor = folder / "editor.py"
        editor.write_text(_MESSAGE_SCRIPT, encoding="utf-8")
        python = Path(sys.executable).as_posix()
        environment = {
            **runner_environment(),
            "ORBIT_RENAME_HASH": target,
            "ORBIT_RENAME_MSG": message_file.as_posix(),
            "GIT_SEQUENCE_EDITOR": f'"{python}" "{sequence.as_posix()}"',
            "GIT_EDITOR": f'"{python}" "{editor.as_posix()}"',
        }
        # The user's own Git settings must not change what this rebase does: joining «fixup!» commits, moving other
        # branches, writing «p» instead of «pick» or dropping the lines of the message that start with #.
        settings = [
            "rebase.autoSquash=false",
            "rebase.updateRefs=false",
            "rebase.abbreviateCommands=false",
            "rebase.missingCommitsCheck=ignore",
            "commit.cleanup=whitespace",
        ]
        # --autostash: an excluded file may be modified and Git does not rebuild commits with modified files;
        # this way it is set aside and put back by itself.
        args = ["git", *[part for s in settings for part in ("-c", s)], "rebase", "-i", "--autostash"]
        args += ["--rebase-merges"] if with_merges else []
        args += [base] if base else ["--root"]
        return subprocess.run(
            args,
            cwd=P.folder(),
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
        )
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def restore_backup():
    """Puts the current branch back as it was in a backup made when renaming commits."""
    if not repo.require_clean():
        return
    if not [b for b in repo.list_branches() if b.startswith(C.BACKUP_BRANCH_PREFIX)]:
        ui.say(t("git.backup_none_yet"))
        return
    name = choose_branch(
        t("git.pick_backup"), keep=lambda b: b.startswith(C.BACKUP_BRANCH_PREFIX), empty_message=t("git.backup_none")
    )
    if not name:
        return
    note = run("config", "--get", f"branch.{name}.description").out
    data = [line.split("|") for line in note.splitlines() if "|" in line]
    origin = next((d[1] for d in data if d[0] == "origen"), None)
    if origin and origin != repo.current_branch():
        ui.say(style.red(t("git.backup_other_branch", name=origin)))
        return
    lost = run("log", "--oneline", "--decorate", f"{name}..HEAD").out
    warnings = [t("git.backup_will_return", branch=repo.current_branch(), name=name)]
    if lost:
        warnings += ["", (t("git.backup_commits_leave"), "warning")] + lost.splitlines()
    if not ui.confirm_typing(t("git.backup_title"), warnings, t("git.word_undo")):
        ui.say(t("common.cancelled"))
        return
    with repo.keep_excluded():
        ok = run("reset", "--hard", name).ok
    if not ok:
        ui.say(style.red(t("git.backup_failed")))
        return
    returned = []
    for d in data:
        if len(d) >= 3 and d[0] == "tag":
            run("tag", "-f", d[1], d[2])
            returned.append(d[1])
        elif len(d) >= 3 and d[0] == "rama" and d[1] != repo.current_branch():
            run("branch", "-f", d[1], d[2])
            returned.append(d[1])
    ui.say("")
    ui.say(style.green(t("git.backup_done")))
    if returned:
        ui.say(style.green(t("git.backup_returned", names=", ".join(returned))))
    ui.say(style.gray(t("git.backup_still_there", name=name)))
