"""Renaming a commit (the last one or an older one), taking care of tags and branches, and undoing it."""

import shutil
import subprocess
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from orbit import constants as C
from orbit import ui
from orbit.core import project as P
from orbit.core import python
from orbit.git import repo
from orbit.git.pickers import choose_branch, choose_commit
from orbit.git.runner import environment as runner_environment
from orbit.git.runner import run
from orbit.i18n import t
from orbit.ui import style
from orbit.ui.menu_screen import back, item

EDITOR = Path(__file__).resolve().parent / "rename_editor.py"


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
    action = None
    while True:
        action = ui.menu(
            [
                item("1", t("git.rename_one")),
                item("2", t("git.rename_undo"), danger=True),
                back(),
            ],
            header=[style.head(P.current.name, t("git.option_rename"))],
            focus=action,
            numbers=True,
        )
        if action == "0":
            return
        ui.clear()
        rename_one() if action == "1" else restore_backup()
        ui.pause_if_unseen()


class Plan(NamedTuple):
    """What renaming a commit touches: the commits that are made again and the names that point at them."""

    target: str
    old_message: str
    body: str  # the rest of the message, which is kept
    base: str | None  # the commit before it; None when it is the first one
    is_last: bool
    with_merges: bool
    affected: set
    branch: str
    tags: list  # [(name, commit)]
    annotated: list
    tips: dict  # {branch: commit}
    movable: list  # other branches that end in one of those commits
    apart: list  # other branches that have the commit and work of their own: they keep the old one

    @property
    def commits(self):
        """Which commits are made again, as the arguments «git log» wants."""
        return ["-1", "HEAD"] if self.is_last else [f"{self.base}..HEAD"] if self.base else ["HEAD"]


def _study(target):
    parent = run("rev-parse", "--verify", "--quiet", f"{target}^")
    base = parent.out if parent.ok else None
    is_last = target == run("rev-parse", "HEAD").out
    affected = {target}
    if not is_last:
        affected |= set(run("rev-list", "--ancestry-path", f"{target}..HEAD").words)
    tags, annotated = repo.tags_on(affected)
    own, tips = repo.current_branch(), branch_tips()

    def other(branch):
        return branch != own and not branch.startswith(C.BACKUP_BRANCHES)

    movable = [b for b, h in tips.items() if other(b) and h in affected]
    containing = run("branch", "--contains", target, "--format=%(refname:short)").words
    plan = Plan(
        target=target,
        old_message=run("log", "-1", "--format=%s", target).out,
        body=message_body(run("log", "-1", "--format=%B", target).out),
        base=base,
        is_last=is_last,
        with_merges=False,
        affected=affected,
        branch=own,
        tags=tags,
        annotated=annotated,
        tips=tips,
        movable=movable,
        apart=[b for b in containing if other(b) and b not in movable],
    )
    return plan._replace(with_merges=not is_last and bool(run("rev-list", "--merges", *plan.commits).out))


def _confirm(plan, new_message):
    """Says everything that is going to change. Several commits need a word typed; the last one, a yes."""
    lines = [
        t("git.rename_old_line", message=plan.old_message),
        t("git.rename_new_line", message=new_message),
        "",
    ]
    if plan.is_last:
        lines.append(t("git.rename_last_note"))
    else:
        lines += [(t("git.rename_rewrite_count", n=len(plan.affected)), "warning"), t("git.rename_codes_change")]
    published = run("branch", "-r", "--contains", plan.target, "--format=%(refname:short)").words
    tags, annotated, apart = ", ".join(n for n, _ in plan.tags), ", ".join(plan.annotated), ", ".join(plan.apart)
    for applies, line, color in (
        (plan.with_merges, t("git.rename_merges_kept"), "yellow"),
        (tags, t("git.rename_tags_move", names=tags), "yellow"),
        (annotated, t("git.rename_annotated", names=annotated), "warning"),
        (apart, t("git.rename_branches_kept", names=apart), "yellow"),
        (plan.body, t("git.rename_body_kept"), "gray"),
        (published, t("git.rename_published", names=", ".join(published)), "warning"),
    ):
        if applies:
            lines.append((line, color))
    if plan.is_last:
        return ui.yes_no(t("git.rename_title_one"), lines)
    return ui.confirm_typing(t("git.rename_title_many"), lines, t("git.word_rename"))


def _back_up(plan, to_move):
    """A branch with the commits as they were and, in its description, where each name pointed. Returns its name,
    or None if it could not be made."""
    name = f"{C.BACKUP_BRANCH}{datetime.now():%Y%m%d-%H%M%S}"
    if not run("branch", name, "HEAD").ok:
        ui.say(style.red(t("git.rename_backup_failed")))
        return None
    note = ["origin|" + plan.branch]
    note += [f"tag|{n}|{h}" for n, h in plan.tags]
    note += [f"branch|{n}|{plan.tips[n]}" for n in to_move]
    run("config", f"branch.{name}.description", "\n".join(note))
    return name


def _rewrite(plan, message, backup):
    if plan.is_last:
        if run("commit", "--amend", "-m", message).ok:
            return True
        ui.say(style.red(t("git.rename_failed_message")))
        return False
    result = _rebase_rewording(plan.target, plan.base, message, plan.with_merges)
    if result.returncode == 0:
        return True
    run("rebase", "--abort")
    run("branch", "-D", backup)
    ui.say(style.red(t("git.rename_failed")))
    ui.say((result.stdout + result.stderr).strip())
    return False


def _move_names(plan, to_move, mapping, unsure):
    """Points the tags and the branches at the new commits. Returns ([moved], [the ones that could not be])."""
    moved, not_moved = [], []
    names = [("tag", name, commit) for name, commit in plan.tags]
    names += [("branch", name, plan.tips[name]) for name in to_move]
    for kind, name, commit in names:
        if commit in unsure:
            not_moved.append(name)
        elif mapping[commit] != commit:
            run(kind, "-f", name, mapping[commit])
            moved.append(name)
    return moved, not_moved


def rename_one():
    if not repo.on_a_branch() or not repo.require_clean() or not repo.ensure_identity():
        return
    target = choose_commit(t("git.pick_commit_to_rename"), branch_only=True)
    if not target:
        return
    plan = _study(run("rev-parse", target).out)
    ui.say("")
    ui.say(t("git.rename_current", message=style.yellow(plan.old_message)))
    new_message = ui.ask(t("git.rename_question"))
    if not new_message:
        return
    if not _confirm(plan, new_message):
        ui.say(t("common.cancelled"))
        return
    movable = plan.movable
    to_move = movable if movable and ui.confirm(t("git.rename_move_branches", names=", ".join(movable))) else []
    old, backup = signatures(*plan.commits), None
    if not plan.is_last:  # a backup only when several commits are made again
        backup = _back_up(plan, to_move)
        if not backup:
            return
    if not _rewrite(plan, new_message + ("\n\n" + plan.body if plan.body else ""), backup):
        return
    new = signatures(*plan.commits)
    if len(new) != len(old):
        ui.say(style.red(t("git.rename_mismatch")))
        if backup:
            ui.say(t("git.rename_backup_where", name=backup))
        return
    moved, not_moved = _move_names(plan, to_move, *pair(old, new))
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
        program, *flag = python.own()
        editor = " ".join([f'"{Path(program).as_posix()}"', *flag, f'"{EDITOR.as_posix()}"'])
        environment = {
            **runner_environment(),
            "ORBIT_RENAME_HASH": target,
            "ORBIT_RENAME_MSG": message_file.as_posix(),
            "GIT_SEQUENCE_EDITOR": editor,
            "GIT_EDITOR": editor,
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
    if not [b for b in repo.list_branches() if b.startswith(C.BACKUP_BRANCHES)]:
        ui.say(t("git.backup_none_yet"))
        return
    name = choose_branch(
        t("git.pick_backup"), keep=lambda b: b.startswith(C.BACKUP_BRANCHES), empty_message=t("git.backup_none")
    )
    if not name:
        return
    note = run("config", "--get", f"branch.{name}.description").out
    data = [line.split("|") for line in note.splitlines() if "|" in line]
    origin = next((d[1] for d in data if d[0] in ("origin", "origen")), None)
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
        elif len(d) >= 3 and d[0] in ("branch", "rama") and d[1] != repo.current_branch():
            run("branch", "-f", d[1], d[2])
            returned.append(d[1])
    ui.say("")
    ui.say(style.green(t("git.backup_done")))
    if returned:
        ui.say(style.green(t("git.backup_returned", names=", ".join(returned))))
    ui.say(style.gray(t("git.backup_still_there", name=name)))
