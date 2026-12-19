"""The project's panel: a summary at the top of a project's menu (branch, unsaved changes, last commit,
version and how the last tests went). Three ways of drawing the same facts."""
from menu.i18n import t
from menu.project.status import ago
from menu.ui import style
from menu.ui.text import cut, width

STYLES = ("tarjeta", "barra", "tablero")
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


def _chip(text, bar):
    return f"{bar} {text} {style.RESET}" if style.enabled() else f"[{text}]"


def bar(f):
    chips = [_chip(f["name"], style.HIGHLIGHT)]
    if f["branch"] is not None:
        chips.append(_chip(f"⎇ {f['branch']}", style.BOX))
        mark = "●" if f["changes_color"] == "yellow" else "✓"
        chips.append(_chip(style.color(f["changes_color"], f"{mark} {f['changes']}"), style.BOX))
    if f["version"]:
        chips.append(_chip(f"v{f['version']}", style.BOX))
    chips.append(_chip(style.color(f["tests_color"], f["tests"]), style.BOX))
    line = " ".join(chips)
    second = ""
    if f["branch"] is not None:
        second = style.gray(t("panel.last") + " ") + _commit_text(f, WIDTH - width(t("panel.last")) - 1)
    lines = [line]
    if second:
        lines.append(second)
    size = max(width(x) for x in lines)
    return [_pad(x, size) for x in lines]


def board(f):
    columns = []
    if f["branch"] is not None:
        columns.append((t("panel.branch"), style.cyan(f["branch"])))
        columns.append((t("panel.changes_title"), style.color(f["changes_color"], f["changes"])))
    columns.append((t("panel.version"), f["version"] or style.gray(t("panel.no_version"))))
    columns.append((t("panel.tests"), style.color(f["tests_color"], f["tests"])))
    cell = max(14, max(max(width(a), width(b)) for a, b in columns) + 3)
    heads = "".join(_pad(style.gray(a.upper()), cell) for a, _ in columns)
    values = "".join(_pad(b, cell) for _, b in columns)
    size = cell * len(columns)
    rule = style.gray("─" * size)
    lines = [_pad(style.cyan(f["name"]), size), rule, _pad(heads, size), _pad(values, size)]
    if f["branch"] is not None:
        lines.append(_pad(style.gray(t("panel.last") + " ") + _commit_text(f, size - width(t("panel.last")) - 1), size))
    else:
        lines.append(_pad(style.gray(t("panel.no_git")), size))
    lines.append(rule)
    return lines


RENDERERS = {"tarjeta": card, "barra": bar, "tablero": board}


def draw(status, name, kind="tarjeta"):
    return RENDERERS.get(kind, card)(facts(status, name))
