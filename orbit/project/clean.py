"""Freeing space: what the tools make by themselves and can make again (caches, builds, downloaded packages)."""

import os
from pathlib import Path, PurePosixPath

from orbit import ui
from orbit.core import files
from orbit.core import project as P
from orbit.git.runner import file_names, ignored
from orbit.i18n import t
from orbit.ui import style

# folder: what brings it back (text key)
CACHES = {
    "__pycache__": "alone",
    ".pytest_cache": "alone",
    ".mypy_cache": "alone",
    ".ruff_cache": "alone",
    ".tox": "alone",
    ".nox": "alone",
    "htmlcov": "alone",
    "coverage": "alone",
    ".cache": "alone",
    ".parcel-cache": "alone",
    ".turbo": "alone",
    ".zig-cache": "alone",
    ".dart_tool": "install",
    "node_modules": "install",
    "vendor": "install",
    "deps": "install",
    "Pods": "install",
    "target": "build",
    "build": "build",
    "dist": "build",
    "out": "build",
    "bin": "build",
    "obj": "build",
    ".next": "build",
    ".nuxt": "build",
    ".svelte-kit": "build",
    ".gradle": "build",
    "_build": "build",
    "zig-out": "build",
    "DerivedData": "build",
}
SURE = frozenset(name for name, how in CACHES.items() if how == "alone") | {"node_modules"}


def candidates(project=None):
    """The folders with one of those names. «build» or «vendor» may be the user's own work, so those only count when
    Git ignores them; and nothing with a file that Git keeps is ever offered."""
    project = project or P.folder()
    found, pending = [], [project]
    while pending:
        folder = pending.pop()
        try:
            inside = [e for e in os.scandir(folder) if e.is_dir(follow_symlinks=False)]
        except OSError:
            continue
        for entry in inside:
            if entry.name in CACHES:
                found.append(Path(entry.path))
            elif entry.name != ".git" and not (Path(entry.path) / "pyvenv.cfg").is_file():
                pending.append(Path(entry.path))
    names = {path.relative_to(project).as_posix(): path for path in found}
    left_out = ignored(list(names), cwd=project) if (project / ".git").exists() else set()
    tracked = file_names("ls-files", "--cached", cwd=project)
    kept = {parent.as_posix() for name in tracked for parent in PurePosixPath(name).parents}
    return [
        path for name, path in sorted(names.items()) if name not in kept and (name in left_out or path.name in SURE)
    ]


def size_of(folder):
    total, pending = 0, [folder]
    while pending:
        try:
            for entry in os.scandir(pending.pop()):
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                else:
                    total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total


def written(size):
    """1 536 000 -> «1.5 MB»."""
    for unit in ("B", "KB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"


def clean():
    found = ui.wait(t("clean.looking"), lambda: [(path, size_of(path)) for path in candidates()])
    if found is None:
        return
    found = sorted((pair for pair in found if pair[1]), key=lambda pair: -pair[1])
    if not found:
        ui.say(style.green("✓ " + t("clean.nothing")))
        return
    things = [
        (path.relative_to(P.folder()).as_posix() + "/", f"{t('clean.' + CACHES[path.name])}   {written(size):>9}")
        for path, size in found
    ]
    marked = ui.check(
        things,
        lambda n: t("clean.go", n=n),
        header=[
            style.head(P.current.name, t("code.option_clean"), right=written(sum(size for _, size in found))),
            *ui.hint(t("clean.intro")),
        ],
        marked=[i for i, (path, _) in enumerate(found) if CACHES[path.name] == "alone"],
    )
    if not marked:
        return
    ui.clear()
    freed = 0
    for i in marked:
        path, size = found[i]
        try:
            files.remove_tree(path)
            freed += size
        except OSError as error:  # something has it open
            ui.say(style.red(t("clean.failed", name=path.name, error=error)))
    ui.say(style.green("✓ " + t("clean.done", size=written(freed))))
