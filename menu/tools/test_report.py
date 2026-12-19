"""The menu's own tests as the user sees them: groups, plain descriptions, and why something failed."""
import json
import re

from menu.core import store
from menu.i18n import t, has
from menu.ui import style

# (key, text key, test modules). The key is what `--group` takes in the terminal.
GROUPS = [
    ("piezas", "tests.group_pieces", ["test_pieces"]),
    ("busqueda", "tests.group_search", ["test_search"]),
    ("scroll", "tests.group_scroll", ["test_scroll"]),
    ("raton", "tests.group_mouse", ["test_mouse"]),
    ("pantallas", "tests.group_screens", ["test_screens"]),
    ("git", "tests.group_git", ["test_git", "test_history"]),
    ("navegacion", "tests.group_navigation", ["test_navigation"]),
    ("atajos", "tests.group_shortcuts", ["test_shortcuts"]),
    ("textos", "tests.group_texts", ["test_texts"]),
    ("proyectos", "tests.group_projects", ["test_projects"]),
    ("terminal", "tests.group_terminal", ["test_terminal"]),
    ("herramientas", "tests.group_tools", ["test_tools", "test_live"]),
    ("errores", "tests.group_bugs", ["test_bugs", "test_review"]),
    ("papelera", "tests.group_trash", ["test_trash"]),
    ("github", "tests.group_github", ["test_sync"]),
    ("apariencia", "tests.group_looks", ["test_looks"]),
]


def group_of(test_id):
    module = test_id.split(".", 1)[0]
    return next((key for key, _, modules in GROUPS if module in modules), "otros")


def group_name(key):
    return next((t(name) for k, name, _ in GROUPS if k == key), t("tests.group_other"))


def describe(test_id):
    key = f"tests.descriptions.{test_id}"
    if has(key):
        return t(key)
    name = test_id.rsplit(".", 1)[-1]
    return name.removeprefix("test_").replace("_", " ").capitalize()


def failures_file():
    return store.data_folder() / "tests" / "ultimos_fallos.json"


def read_last_failures(path=None):
    try:
        data = json.loads((path or failures_file()).read_text(encoding="utf-8"))
        return [x for x in data.get("failed", []) if isinstance(x, str)]
    except (OSError, ValueError, AttributeError):
        return []


def save_last_failures(ids, path=None):
    path = path or failures_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"failed": ids}, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def _short(value, limit=70):
    value = " ".join(value.split())
    return value if len(value) <= limit else value[:limit - 3] + "..."


def reason(kind, exception_type, message):
    """Why a test failed, in plain words. `kind` is "failure" (the result was not the expected one) or
    "error" (the program stopped with an unexpected error)."""
    if kind == "error":
        if exception_type == "ScriptExhausted":
            return t("tests.reason_waiting")
        return t("tests.reason_error", kind=exception_type)
    first = message.strip().splitlines()[0] if message.strip() else ""
    patterns = [
        (r"^«(.+)» is not on screen", lambda m: t("tests.reason_not_on_screen", text=_short(m.group(1)))),
        (r"^(.+) not found in (.+)$", lambda m: t("tests.reason_missing", text=_short(m.group(1)))),
        (r"^(.+) unexpectedly found in (.+)$", lambda m: t("tests.reason_unexpected", text=_short(m.group(1)))),
        (r"^False is not true", lambda m: t("tests.reason_false")),
        (r"^True is not false", lambda m: t("tests.reason_true")),
        (r"^(.+) is not None", lambda m: t("tests.reason_not_none", value=_short(m.group(1)))),
        (r"^(.+) != (.+)$", lambda m: t("tests.reason_equal", got=_short(m.group(1)), expected=_short(m.group(2)))),
        (r"^(.+) == (.+)$", lambda m: t("tests.reason_same", value=_short(m.group(1)))),
    ]
    for pattern, build in patterns:
        match = re.match(pattern, first)
        if match:
            return build(match)
    return t("tests.reason_generic")


def summary_lines(report):
    """The results screen: how many passed, which failed and why (and the technical detail at the end)."""
    total, failed = report["total"], report["failed"]
    passed = total - len(failed) - report.get("skipped", 0)
    lines = [""]
    if total == 0:
        lines.append(style.yellow(t("tests.none_ran")))
    elif not failed:
        lines.append(style.green(t("tests.all_passed_one") if total == 1 else t("tests.all_passed", total=total)))
    else:
        lines.append(style.red(t("tests.some_failed", failed=len(failed), total=total)))
        lines.append(style.green(t("tests.passed_count", passed=passed)))
    if report.get("expected"):
        lines.append(style.yellow(t("tests.known_failures", count=report["expected"])))
    if report.get("skipped"):
        lines.append(style.gray(t("tests.skipped", count=report["skipped"])))
    lines.append(style.gray(t("tests.duration", seconds=f"{report.get('seconds', 0):.1f}")))
    if failed:
        lines += ["", style.cyan(t("tests.failed_title")), ""]
        for number, item in enumerate(failed, 1):
            lines.append(style.red(f"{number}. ") + f"{group_name(item['group'])}: {item['description']}")
            lines.append("   " + style.yellow(t("tests.why", reason=item["reason"])))
        lines += ["", style.gray(t("tests.detail_title")), ""]
        for number, item in enumerate(failed, 1):
            lines.append(style.gray(f"{number}. {item['id']}"))
            lines += [style.gray("   " + line) for line in item["detail"].rstrip().splitlines()]
            lines.append("")
    return lines
