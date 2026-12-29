"""The tests of a run one by one: the ones that failed, the ones that passed or all of them, with what is known of each
one beside the list: how it went, why, and its code. The first row has all the ones of the list together."""

from itertools import groupby

from orbit.core import project as P
from orbit.i18n import t
from orbit.project import code, highlight
from orbit.project.live_run import FAILED
from orbit.ui import style
from orbit.ui.split import SplitScreen
from orbit.ui.text import split_rows

TOGETHER = "@all"
MOST_CODE = 60  # lines of the code of a test that are shown
SIGNS = {"ok": ("✓", "green"), "skip": ("○", "yellow"), "fail": ("✘", "red"), "error": ("✘", "red")}
KINDS = (("live.failed", FAILED), ("live.passed", ("ok",)), ("live.skipped", ("skip",)))


def code_of(test):
    """The lines of a test in its file, with the number of the first one. It ends where another thing begins."""
    start = test.get("starts") or 0
    lines = code.read_lines(test["file"]) if test["file"] and start else []
    if not 0 < start <= len(lines):
        return [], 0
    margin = len(lines[start - 1]) - len(lines[start - 1].lstrip())
    end, opened = start, lines[start - 1].lstrip().startswith("@")  # a decorator goes before its function
    while end < len(lines) and end - start < MOST_CODE:
        line = lines[end]
        inside = len(line) - len(line.lstrip()) > margin or line.strip()[:1] in ("", ")", "}", "]")
        if not inside and not opened:
            break
        opened = opened and not inside
        end += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start - 1 : end], start


class ResultsScreen(SplitScreen):
    """Returns ("one" or "failed", names of tests) to run them again, or None."""

    list_part = 0.45

    def __init__(self, run, title, open_test=None, can_repeat=False, group=None):
        self.run, self.open_test, self.can_repeat = run, open_test, can_repeat
        self.kinds = [(name, kinds) for name, kinds in KINDS if any(test["outcome"] in kinds for test in run.tests)]
        self.kinds.append(("live.every", tuple(SIGNS)))
        self.tabs = [f"{t(name)} ({len(self._of(kinds))})" for name, kinds in self.kinds]
        super().__init__()
        self.crumbs, self.right = (P.current.name, t("live.title"), t("live.one_by_one")), style.gray(title)
        self.keys = {"enter": "open"} if open_test else {}
        self.keys_help, self.list_title = t("live.results_help"), t("live.tests")
        if group is not None:
            self._go_to(group)

    def _of(self, kinds):
        return [test for test in self.run.tests if test["outcome"] in kinds]

    def _shown(self):
        return self._of(self.kinds[self.tab][1])

    def _go_to(self, group):
        """Begins in the first test of a file."""
        keys = [key for _, key in self.rows() if key is not None]
        first = next((n for n, key in enumerate(keys) if key != TOGETHER and self.run.tests[key]["group"] == group), 0)
        self.selected = first

    # --- the list ---

    def rows(self):
        shown = self._shown()
        rows = [(style.cyan(t("live.together", n=len(shown))), TOGETHER)] if len(shown) > 1 else []
        numbers = {id(test): number for number, test in enumerate(self.run.tests)}
        for group, tests in groupby(sorted(shown, key=lambda test: test["group"]), key=lambda test: test["group"]):
            rows.append((style.gray(group), None))
            rows += [(f"  {self._sign(test)} {test['description']}", numbers[id(test)]) for test in tests]
        return rows

    @staticmethod
    def _sign(test):
        sign, color = SIGNS.get(test["outcome"], SIGNS["error"])
        return style.color(color, sign)

    # --- what is known of the marked one ---

    def title_of(self, key):
        return self.tabs[self.tab] if key == TOGETHER else self.run.tests[key]["group"]

    def detail(self, key, room):
        if key != TOGETHER:
            return self._about(self.run.tests[key], room, with_code=True)
        lines = []
        for test in self._shown():
            if test["outcome"] in FAILED:
                lines += [*self._about(test, room), style.soft_edge("─" * room), ""]
            else:
                lines.append(f"{self._sign(test)} {test['group']} · {test['description']}{self._time(test)}")
        return lines

    @staticmethod
    def _time(test):
        seconds = test.get("seconds")
        return style.gray(f"  {t('live.took', n=f'{seconds:.2f}')}") if isinstance(seconds, (int, float)) else ""

    def _about(self, test, room, with_code=False):
        said = t({"ok": "live.it_passed", "skip": "live.it_was_skipped"}.get(test["outcome"], "live.it_failed"))
        lines = [
            style.bold(test["description"]) + style.RESET,
            f"{self._sign(test)} {said}{self._time(test)}",
        ]
        if test["file"]:
            lines.append(style.gray(f"{test['file']}:{test['line'] or test.get('starts') or 1}"))
        lines.append("")
        if test["reason"]:
            lines += [style.yellow(row) for row in split_rows(test["reason"], room)] + [""]
        if test.get("trace"):
            lines += [style.gray(line) for line in test["trace"].splitlines()] + [""]
        written, first = code_of(test) if with_code else ([], 0)
        if written:
            digits = len(str(first + len(written)))
            painted = highlight.painted([line.expandtabs(4) for line in written], test["file"])
            lines += [style.section(t("live.its_code"), room)]
            for number, line in enumerate(painted, first):
                here = number == test["line"] and test["outcome"] in FAILED
                shown = str(number).rjust(digits)
                lines.append(f"{style.red(shown) if here else style.gray(shown)}  {line}")
        return lines

    # --- what can be done ---

    def options(self):
        """In an order that does not change; the ones that make no sense now are not there."""
        marked = self.run.tests[self.current()] if isinstance(self.current(), int) else None
        found = []
        if marked and marked["file"] and self.open_test:
            found.append(("open", t("live.open_test")))
        if marked and self.can_repeat:
            found.append(("one", t("live.rerun_this")))
        return found

    def act(self, action):
        marked = self.current()
        if not isinstance(marked, int):
            return
        test = self.run.tests[marked]
        if action == "one":
            self.finish(("again", test["id"]))
        elif test["file"] and self.open_test:
            self.message = style.gray(self.open_test({**test, "line": test["line"] or test.get("starts") or 1}))
