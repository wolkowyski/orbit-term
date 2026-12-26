"""Publishing a version, step by step: the new number, written where the project keeps it; what changed since the last
one; the commit, the tag and, if the user wants, the upload."""

import re
import time

from orbit import ui
from orbit.core import project as P
from orbit.git import repo, sync
from orbit.git.runner import run
from orbit.i18n import t
from orbit.project import version
from orbit.ui import style
from orbit.ui.dialogs import Button
from orbit.ui.menu_screen import back, item

# What a commit is about, by how its message starts (Conventional Commits): (words, text key of its group)
GROUPS = (
    (("feat", "feature"), "release.new"),
    (("fix", "bugfix", "hotfix"), "release.fixed"),
    (("perf",), "release.faster"),
    (("",), "release.other"),
)
NOT_FOR_USERS = ("chore", "ci", "test", "tests", "docs", "style", "refactor", "build")


def last_tag():
    return run("describe", "--tags", "--abbrev=0").out


def changes_since(tag):
    """{text key of a group: [messages]} of the commits after a tag (all of them without one). The ones that only
    matter to who writes the code are left out, unless there is nothing else."""
    subjects = run("log", "--no-merges", "--format=%s", f"{tag}..HEAD" if tag else "HEAD", "-n", "300").lines
    groups, inner = {}, []
    for subject in subjects:
        found = re.match(r"(\w+)(?:\([^)]*\))?(!)?:\s+(.+)", subject)
        kind, text = (found.group(1).lower(), found.group(3)) if found else ("", subject)
        if kind in NOT_FOR_USERS and not (found and found.group(2)):
            inner.append(text)
            continue
        key = next((key for words, key in GROUPS if kind in words), "release.other")
        groups.setdefault(key, []).append(text[:1].upper() + text[1:])
    return {key: groups[key] for _, key in GROUPS if key in groups} or ({"release.other": inner} if inner else {})


def suggested(current, groups):
    """Which of the next versions fits what changed: something new is a minor one."""
    options = version.next_versions(current)
    kinds = [kind for kind, _ in options]
    return kinds.index("minor") if "minor" in kinds and "release.new" in groups else 0


def notes(number, groups):
    lines = [f"## {number} · {time.strftime('%Y-%m-%d')}", ""]
    for key, messages in groups.items():
        lines += [f"### {t(key)}", "", *(f"- {message}" for message in messages), ""]
    return "\n".join(lines)


def publish():
    if not repo.has_commits():
        ui.say(style.red(t("git.no_commits_branch")))
        return
    if not repo.on_a_branch() or not repo.require_clean() or not repo.ensure_identity():
        return
    tag, place = last_tag(), version.find(P.current.data)
    current, groups = (place[1] if place else tag), changes_since(tag)
    if tag and not groups:
        ui.say(t("release.nothing_new", tag=tag))
        return
    number = _choose_number(current, groups, tag)
    if not number:
        return
    ui.clear()
    name = ("v" if not tag or tag.startswith("v") else "") + number.removeprefix("v")
    full_name = f"refs/tags/{name}"
    if run("rev-parse", "--verify", "--quiet", full_name).ok or not run("check-ref-format", full_name).ok:
        ui.say(style.red(t("git.tag_exists", version=name)))
        return
    changelog = P.folder() / "CHANGELOG.md"
    text = notes(number, groups)
    choice = _confirm(name, number, place, changelog, text)
    if choice == "no":
        ui.say(t("common.cancelled"))
        return
    error = _save(name, number, place, changelog, text)
    if error is not None:
        ui.say(style.red(t("release.failed", error=error)))
        return
    ui.say(style.green("✓ " + t("release.done", version=name)))
    if choice == "upload":
        sync.upload(asked=True)


def _choose_number(current, groups, tag):
    """The number of the new version, or None."""
    options = version.next_versions(current)
    rows = [item(str(n), number, t(f"release.{kind}")) for n, (kind, number) in enumerate(options, 1)]
    rows += [item("+", t("release.another"), foot=True), back(t("common.cancel"))]
    header = [
        style.head(P.current.name, t("git.option_release")),
        t("release.now", version=current or t("panel.no_version")),
        style.gray(t("release.commits_since", n=sum(map(len, groups.values())), tag=tag or "—")),
        "",
    ]
    choice = ui.menu(rows, header=header, focus=str(suggested(current, groups) + 1))
    if choice == "0":
        return None
    return options[int(choice) - 1][1] if choice != "+" else ui.ask_text(t("release.another"), "1.0.0")


def _confirm(name, number, place, changelog, text):
    """Shows what is going to be done and the notes. Returns "upload", "here" or "no"."""
    steps = [t("release.step_file", file=place[0].relative_to(P.folder()).as_posix(), version=number)] if place else []
    steps += [t("release.step_changelog")] if changelog.is_file() else []
    steps += [t("release.step_tag", tag=name)]
    buttons = [Button(t("release.go_upload"), "upload")] if sync.remote_url() else []
    choice, _ = ui.dialog(
        t("release.title", version=name),
        [*(f"   · {step}" for step in steps), "", *("   " + line for line in text.split("\n")[2:])],
        [*buttons, Button(t("release.go"), "here"), Button(t("common.cancel"), "no")],
        esc="no",
    )
    return choice


def _save(name, number, place, changelog, text):
    """Writes the version and its notes, and makes the commit and the tag. Returns None or, with the files as they
    were, the message of what failed ("" if it gave none)."""
    error = None
    try:
        if place:
            version.write(place, number.removeprefix("v"))
        if changelog.is_file():
            _add_to(changelog, text)
    except (OSError, UnicodeDecodeError) as problem:
        error = problem
    if error is None and repo.has_changes():
        run("add", *repo.pathspec())
        saved = run("commit", "-m", t("release.commit", version=name))
        error = None if saved.ok else saved.error
    if error is not None:
        with repo.keep_excluded():
            run("reset", "--hard", "HEAD")
        return error
    tagged = run("tag", "-a", "--cleanup=whitespace", name, "-m", name, "-m", text)
    return None if tagged.ok else tagged.error


def _add_to(path, text):
    """Puts the notes at the top of the changelog, under its title."""
    old = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in old else "\n"
    first = re.search(r"^## ", old, re.M)
    at = first.start() if first else len(old)
    path.write_bytes((old[:at] + text.replace("\n", newline) + newline + old[at:]).encode("utf-8"))
