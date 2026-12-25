"""Questions about the repository that several Git options share."""
import fnmatch
import re
from contextlib import contextmanager
from pathlib import Path

from menu import constants as C
from menu import ui
from menu.core import project as P
from menu.git.runner import colored_lines, file_names, run
from menu.i18n import t
from menu.ui import style

# What the history shows. Not «--all»: that also brings what `git stash` keeps and Orbit's own trash, so commits just
# deleted would still be there.
EVERY_BRANCH = ("HEAD", "--branches", "--tags", "--remotes")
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
    return [f for f in file_names("ls-files", "--others", "--exclude-standard")
            if f not in excluded and not f.startswith(folders)]


@contextmanager
def keep_excluded():
    """Keeps the excluded files (and those of the excluded folders) during an operation that rewrites the disk
    (reset --hard, read-tree...)."""
    excluded = P.current.excluded if P.current else []
    kept = {}
    if excluded:
        for name in file_names("ls-files", "--cached", "--others", "--exclude-standard", "--",
                               *[f":(literal){name}" for name in excluded]):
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


def on_a_branch():
    """False (and it says so) when an old commit is open without being on any branch: what is done there would
    belong to nobody."""
    if run("symbolic-ref", "--quiet", "HEAD").ok:
        return True
    ui.say(style.yellow(t("git.not_on_a_branch")))
    return False


def merging():
    """True while a merge is half done (it ends with a commit, or by undoing the changes)."""
    return run("rev-parse", "--verify", "--quiet", "MERGE_HEAD").ok


def files_with_conflict_marks():
    """Files of a merge half done that still have Git's marks (<<<<<<<) inside."""
    marked = []
    for name in file_names("diff", "--name-only", "--diff-filter=U"):
        try:
            content = (P.folder() / name).read_bytes()
        except OSError:
            continue
        if content.startswith(b"<<<<<<< ") or b"\n<<<<<<< " in content:
            marked.append(name)
    return marked


def branch_ages():
    """{branch: when it was created}: the mark the menu saves when creating it; if there is none, the first entry
    of its history of changes; if that is gone too, the date of its last commit."""
    ages = {}
    for line in run("for-each-ref", "--format=%(committerdate:unix) %(refname:short)", "refs/heads").lines:
        stamp, _, name = line.partition(" ")
        ages[name] = int(stamp) if stamp.isdigit() else 0
    first = {}
    for line in run("log", "-g", "--branches", "--date=unix", "--format=%gD").lines:
        found = re.fullmatch(r"(?:refs/heads/)?(.+)@\{(\d+)\}", line)
        if found:
            name, stamp = found.group(1), int(found.group(2))
            first[name] = min(stamp, first.get(name, stamp))
    ages.update((name, stamp) for name, stamp in first.items() if name in ages)
    for line in run("config", "--get-regexp", r"^branch\..*\.creado$").lines:
        key, _, stamp = line.rpartition(" ")
        name = key[len("branch."):-len(".creado")]
        if name in ages and stamp.isdigit():
            ages[name] = int(stamp)
    return ages


def list_branches():
    """The branches, newest (created last) first, like the commits."""
    ages = branch_ages()
    return sorted(ages, key=lambda name: -ages[name])


def branch_own_commits():
    """Hashes of the commits that belong to this branch: those of its main line (what came with a merge does
    not count), minus those also in an older branch (a shared base belongs to the branch created first).
    Backup branches do not count."""
    current, ages = current_branch(), branch_ages()
    older = [f"refs/heads/{name}" for name, age in ages.items()
             if name != current and not name.startswith(C.BACKUP_BRANCH_PREFIX) and age < ages.get(current, 0)]
    return set(run("rev-list", "--first-parent", "HEAD", "--not", *older).words)


def commits_outside():
    """Hashes of the commits that some branch or tag has and the current branch does not."""
    return set(run("rev-list", "--all", "--not", "HEAD").words)


def tags_on(commits):
    """([(name, commit)] of the simple tags on those commits, [names] of the annotated ones)."""
    simple, annotated = [], []
    for line in run("for-each-ref", "refs/tags",
                    "--format=%(refname:short)|%(objecttype)|%(objectname)|%(*objectname)").lines:
        name, kind, own, pointed = line.rsplit("|", 3)
        if kind == "commit" and own in commits:
            simple.append((name, own))
        elif kind == "tag" and pointed in commits:
            annotated.append(name)
    return simple, annotated


def is_other_branch(full_hash, refs, outside, current):
    """True if the commit is drawn gray: it is not in the current branch, or it carries another branch's name
    and not the current one."""
    if full_hash in outside:
        return True
    branches = [r.strip().replace("HEAD -> ", "") for r in refs.split(",") if r.strip()]
    branches = [r for r in branches if r not in ("HEAD", f"origin/{current}", "origin/HEAD")
                and not r.startswith("tag: ")]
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
