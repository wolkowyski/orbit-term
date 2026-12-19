"""The project's panel: a summary at the top of a project's menu (branch, unsaved changes, last commit,
version and how the last tests went), drawn as a card."""
from menu.i18n import t
from menu.project.status import ago
from menu.ui import style
from menu.ui.text import cut, width

WIDTH = 66


def facts(status, name):
    """The texts and colors the three styles share."""
    f = {"name": name}
    if status.has_git:
        f["branch"] = status.branch
        f["changes"] = (t("panel.changes", n=status.changes) if status.changes else t("panel.no_changes"))
        f["changes_color"] = "yellow" if status.changes else "green"
        if status.commit:
            when = f" · {ago(status.commit_time)}" if status.commit_time else ""
            f["commit"] = (status.commit, status.subject, when)
        else:
            f["commit"] = None
    else:
        f["branch"] = None
    f["version"] = status.version
    if status.tests is None:
        f["tests"], f["tests_color"] = t("panel.tests_never"), "gray"
    else:
        passed, when = status.tests
        f["tests"] = t("panel.tests_passed" if passed else "panel.tests_failed", when=ago(when))
        f["tests_color"] = "green" if passed else "red"
    return f


def _pad(text, size):
    text = cut(text, size) if width(text) > size else text
    return text + " " * (size - width(text))


def _commit_text(f, room):
    if not f.get("commit"):
        return style.gray(t("panel.no_commits"))
    commit, subject, when = f["commit"]
    rest = room - width(commit) - 1 - width(when)
    return style.yellow(commit) + " " + cut(subject, max(4, rest)) + style.gray(when)


def card(f):
    inner = WIDTH - 4
    title = f" {f['name']} "
    top = style.gray("╭─") + style.cyan(title) + style.gray("─" * max(0, inner - width(title) + 1) + "╮")
    rows = []
    if f["branch"] is not None:
        rows.append(f"{style.gray(t('panel.branch'))} {style.cyan(f['branch'])}   "
                    f"{style.color(f['changes_color'], '● ' + f['changes'])}")
        rows.append(f"{style.gray(t('panel.last'))} " + _commit_text(f, inner - width(t('panel.last')) - 1))
    else:
        rows.append(style.gray(t("panel.no_git")))
    version = f["version"] or t("panel.no_version")
    rows.append(f"{style.gray(t('panel.version'))} {version}   {style.gray(t('panel.tests'))} "
                + style.color(f["tests_color"], f["tests"]))
    body = [style.gray("│ ") + _pad(r, inner) + style.gray(" │") for r in rows]
    bottom = style.gray("╰" + "─" * (inner + 2) + "╯")
    return [top, *body, bottom]


def draw(status, name):
    return card(facts(status, name))
