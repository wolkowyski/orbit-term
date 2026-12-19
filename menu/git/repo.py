"""Questions about the repository that several Git options share."""
import fnmatch
import re
from contextlib import contextmanager
from pathlib import Path

from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.git.runner import run, colored_lines
from menu.i18n import t
from menu.ui import style

OLD_MARKER = "# Entornos virtuales (Pykito Menu)"   # written by the menu before its new name


def excluded_names():
    project = P.current
    excluded = list(project.excluded) if project else []
    return excluded + environment_folders()


def environment_folders(environments=None, base=None):
    """Folders of the virtual environments that are inside the project (relative, with /). An environment is
    not part of the project: it does not go to Git, to zips, and is not removed when undoing changes."""
    base = Path(base) if base is not None else P.folder()
    if environments is None:
        environments = P.current.environments if P.current else []
    folders = []
    for environment in environments:
        path = Path(environment["carpeta"])
        if path.is_absolute():
            try:
                path = path.resolve().relative_to(base.resolve())
            except (ValueError, OSError):
                continue
        folders.append(path.as_posix())
    return folders


def pathspec():
    """Paths for Git that leave out the excluded files and the environments: their changes do not count as
    project changes and they are never touched when undoing or going back. Names Git already ignores are left
    out of the list (excluding them changes nothing, and «git add» would warn about them in English)."""
    names = excluded_names()
    ignored = set(run("check-ignore", "--", *names).lines) if names else set()
    return ["--", ".", *[f":(exclude,literal){name}" for name in names if name not in ignored]]


PYTHON_IGNORES = ["__pycache__/", "*.py[cod]"]   # what Python writes by itself; it never goes to Git


def ensure_gitignore(base, environments=()):
    """Adds the environment folders and the files Python writes by itself (__pycache__, .pyc) to the project's
    .gitignore (creating it if needed), so no Git tool uploads them. Only adds what is missing, at the end.
    Returns (what was added, warning or "")."""
    base = Path(base)
    folders = environment_folders(environments, base)
    path = base / ".gitignore"
    try:
        raw = path.read_bytes() if path.is_file() else b""
    except OSError as error:
        return [], t("git.gitignore_read_failed", error=error)
    text = raw.decode("utf-8", "replace")
    patterns = [l.strip().strip("/") for l in text.splitlines() if l.strip() and not l.lstrip().startswith(("#", "!"))]
    missing = [f for f in folders if not any(fnmatch.fnmatch(f, p) for p in patterns)]
    python = [p for p in PYTHON_IGNORES
              if p.strip("/") not in patterns and not (p.startswith("*.py") and "*.pyc" in patterns)]
    if not missing and not python:
        return [], ""
    newline = "\r\n" if b"\r\n" in raw else "\n"
    added = "" if not raw or raw.endswith(b"\n") else newline
    if missing:
        marker = f"# Entornos virtuales ({C.APP_NAME})"
        if marker not in text and OLD_MARKER not in text:
            added += ("" if not added and not raw else newline) + marker + newline
        added += "".join(f"/{f}/{newline}" for f in missing)
    if python:
        marker = f"# Python ({C.APP_NAME})"
        if marker not in text:
            added += ("" if not added and not raw else newline) + marker + newline
        added += "".join(f"{p}{newline}" for p in python)
    try:
        with open(path, "ab") as file:
            file.write(added.encode("utf-8"))
    except OSError as error:
        return [], t("git.gitignore_write_failed", error=error)
    return missing + python, ""


def new_files():
    """Files Git does not know yet (without the excluded or ignored ones)."""
    excluded = excluded_names()
    folders = tuple(name.rstrip("/") + "/" for name in excluded)
    return [f for f in run("ls-files", "--others", "--exclude-standard").lines
            if f not in excluded and not f.startswith(folders)]


@contextmanager
def keep_excluded():
    """Keeps the excluded files during an operation that rewrites the disk (reset --hard, read-tree...)."""
    kept = {}
    for name in (P.current.excluded if P.current else []):
        path = P.folder() / name
        if path.is_file():
            kept[path] = path.read_bytes()
    try:
        yield
    finally:
        for path, data in kept.items():
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            except OSError as error:
                ui.say(style.red(t("git.keep_excluded_failed", name=path.name, error=error)))


def has_changes():
    result = run("status", "--porcelain", *pathspec())
    return result.ok and bool(result.out)


def require_clean():
    if has_changes():
        ui.say(style.yellow(t("git.unsaved_changes_first")))
        return False
    return True


def has_commits():
    return run("rev-parse", "--verify", "--quiet", "HEAD").ok


IDENTITY = (("user.name", "git.identity_name"), ("user.email", "git.identity_email"))


def ensure_identity():
    """Git needs a name and an e-mail for commits. They are saved only in this project."""
    for key, question in IDENTITY:
        if not run("config", key).out:
            value = ui.ask_text(t("git.identity_title"), t(question))
            if not value:
                ui.say(t("common.cancelled"))
                return False
            run("config", key, value)
    return True


def current_branch():
    return run("branch", "--show-current").out or t("git.no_branch")


def branch_created_at(name):
    """When the branch was created: the mark the menu saves when creating it; if there is none, the first
    entry of its history of changes; if that is gone too, the date of its last commit."""
    saved = run("config", "--get", f"branch.{name}.creado").out
    if saved.strip().isdigit():
        return int(saved)
    marks = re.findall(r"@\{(\d+)\}", run("reflog", "show", "--date=unix", f"refs/heads/{name}").out)
    if marks:
        return int(marks[-1])
    last = run("log", "-1", "--format=%ct", name).out
    return int(last) if last.strip().isdigit() else 0


def list_branches():
    """The branches, newest (created last) first, like the commits."""
    names = run("for-each-ref", "--format=%(refname:short)", "refs/heads").lines
    return sorted(names, key=lambda name: -branch_created_at(name))


def branch_own_commits():
    """Hashes of the commits that belong to this branch: those of its main line (what came with a merge does
    not count), minus those also in an older branch (a shared base belongs to the branch created first).
    Backup branches do not count."""
    current = current_branch()
    age = branch_created_at(current)
    older = [ref for ref in run("for-each-ref", "--format=%(refname:short)", "refs/heads").lines
             if ref != current and not ref.startswith(C.BACKUP_BRANCH_PREFIX) and branch_created_at(ref) < age]
    own = set(run("rev-list", "--first-parent", "HEAD").words)
    if not older:
        return own
    return own - set(run("rev-list", *older).words)


def is_other_branch(full_hash, refs, own, current):
    """True if the commit is drawn gray: it is not in the current branch, or it carries another branch's name
    and not the current one."""
    if full_hash not in own:
        return True
    branches = [r.strip().replace("HEAD -> ", "") for r in refs.split(",") if r.strip()]
    branches = [r for r in branches if r != "HEAD" and not r.startswith("tag: ")]
    return bool(branches) and current not in branches


def color_refs(refs, current):
    """A commit's labels: the current branch in cyan, other branches gray, tags yellow."""
    parts = []
    for ref in (r.strip() for r in refs.split(",")):
        if not ref:
            continue
        if ref in ("HEAD", f"HEAD -> {current}", current):
            parts.append(style.cyan(ref))
        elif ref.startswith("tag: "):
            parts.append(style.yellow(ref))
        else:
            parts.append(style.gray(ref))
    return style.gray(" (") + style.gray(", ").join(parts) + style.gray(")") if parts else ""


def status_lines():
    """The «which files changed» lines, with colors."""
    lines = [style.gray(t("git.status_legend")), ""]
    for line in colored_lines("status", "--porcelain", *pathspec()):
        code, path = line[:2], line[3:]  # not stripped: the first character can be a space of the code
        if "D" in code:
            code = style.red(code)
        elif "M" in code:
            code = style.yellow(code)
        lines.append(f"{code} {path}")
    return lines
