"""Runs the menu's tests. From the menu's folder:

    python tools/tests/run_tests.py                 all the tests
    python tools/tests/run_tests.py --group git     one group (see --list)
    python tools/tests/run_tests.py --failed        only those that failed last time

The tests never use the real terminal, files or repositories."""
import argparse
import io
import json
import sys
import time
import traceback
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (str(ROOT), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

# Read where the last failures are kept BEFORE the tests switch to their temporary home.
from menu.tools import test_report as R  # noqa: E402

FAILURES_FILE = R.failures_file()


EVENT_PREFIX = "@orbit "   # with --events, one line per event for Orbit's live screen (see menu/tools/live_tests.py)


def emit(stream, kind, **data):
    stream.write(EVENT_PREFIX + json.dumps({"kind": kind, **data}, ensure_ascii=False) + "\n")
    stream.flush()


def where(test, tb):
    """(file, line) of the deepest frame of the traceback that is in the test's own file."""
    module = sys.modules.get(type(test).__module__)
    own = Path(getattr(module, "__file__", "") or "").resolve()
    found = ("", 0)
    for frame in traceback.extract_tb(tb):
        if Path(frame.filename).resolve() == own:
            found = (str(Path(frame.filename).resolve().relative_to(ROOT)) if own.is_relative_to(ROOT)
                     else frame.filename, frame.lineno)
    return found


class Collector(unittest.TestResult):
    """Remembers every result and prints one character per test, like unittest: . passed, F failed,
    E error, s skipped, x known failure. With `events`, it writes an «@orbit» line per result instead."""

    def __init__(self, stream, events=False):
        super().__init__()
        self.stream = stream
        self.events = events
        self.items = []
        self.passed = 0

    def _mark(self, char, test=None, outcome="ok", item=None):
        if not self.events:
            self.stream.write(char)
            self.stream.flush()
            return
        data = {"id": test.id(), "group": R.group_of(test.id()), "outcome": outcome,
                "description": R.describe(test.id())}
        if item:
            data.update(reason=item["reason"], file=item["file"], line=item["line"])
        emit(self.stream, "result", **data)

    def _add(self, test, kind, error):
        exception_type, value, tb = error
        detail = "".join(traceback.format_exception(exception_type, value, tb))
        test_id = test.id()
        file, line = where(test, tb)
        self.items.append({
            "id": test_id, "group": R.group_of(test_id), "description": R.describe(test_id), "kind": kind,
            "reason": R.reason(kind, exception_type.__name__, str(value)), "detail": detail,
            "file": file, "line": line,
        })
        return self.items[-1]

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed += 1
        self._mark(".", test)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._mark("F", test, "fail", self._add(test, "failure", err))

    def addError(self, test, err):
        super().addError(test, err)
        self._mark("E", test, "error", self._add(test, "error", err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._mark("s", test, "skip")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._mark("x", test)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._mark("u", test, "fail")


def collect(start, groups, ids):
    loader = unittest.TestLoader()
    if ids:
        return unittest.TestSuite(loader.loadTestsFromNames(ids))
    suite = loader.discover(str(start), top_level_dir=str(start))
    if not groups:
        return suite
    modules = {m for key, _, names in R.GROUPS if key in groups for m in names}
    selected = unittest.TestSuite()

    def walk(item):
        for test in item:
            if isinstance(test, unittest.TestSuite):
                walk(test)
            elif test.id().split(".", 1)[0] in modules:
                selected.addTest(test)
    walk(suite)
    return selected


def plan(suite):
    """How many tests each group has, in the order of the groups."""
    counts = {}

    def walk(item):
        for test in item:
            if isinstance(test, unittest.TestSuite):
                walk(test)
            else:
                group = R.group_of(test.id())
                counts[group] = counts.get(group, 0) + 1
    walk(suite)
    order = [key for key, _, _ in R.GROUPS] + sorted(set(counts) - {key for key, _, _ in R.GROUPS})
    return [{"key": key, "name": R.group_name(key), "count": counts[key]} for key in order if key in counts]


def run(start=HERE, groups=(), ids=(), stream=None, json_path=None, events=False):
    stream = stream or sys.stdout
    import support  # noqa: F401  (switches the tests to a temporary home)
    suite = collect(start, groups, ids)
    result = Collector(stream, events)
    if events:
        emit(stream, "plan", groups=plan(suite))
    began = time.monotonic()
    real_stdout = sys.stdout
    sys.stdout = io.StringIO()  # a test printing something must not mix with the progress characters
    try:
        suite.run(result)
    finally:
        sys.stdout = real_stdout
    if events:
        emit(stream, "done", seconds=time.monotonic() - began)
    else:
        stream.write("\n")
    report = {
        "total": result.testsRun, "failed": result.items, "skipped": len(result.skipped),
        "expected": len(result.expectedFailures), "seconds": time.monotonic() - began,
    }
    R.save_last_failures([item["id"] for item in result.items], FAILURES_FILE)
    if json_path:
        Path(json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main(argv=None):
    from menu.i18n import t
    from menu.ui import style
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # through a pipe, Windows would use cp1252
    parser = argparse.ArgumentParser(description=t("tests.cli_description"))
    parser.add_argument("--group", action="append", default=[], help=t("tests.cli_group"))
    parser.add_argument("--failed", action="store_true", help=t("tests.cli_failed"))
    parser.add_argument("--list", action="store_true", help=t("tests.cli_list"))
    parser.add_argument("--ids", nargs="*", default=[], help=t("tests.cli_ids"))
    parser.add_argument("--start-dir", default=str(HERE), help=t("tests.cli_start_dir"))
    parser.add_argument("--json", dest="json_path", help=t("tests.cli_json"))
    parser.add_argument("--no-color", action="store_true", help=t("tests.cli_no_color"))
    parser.add_argument("--events", action="store_true", help=t("tests.cli_events"))
    args = parser.parse_args(argv)
    style.set_enabled(sys.stdout.isatty() and not args.no_color)
    if args.list:
        for key, name, _ in R.GROUPS:
            print(f"  {key:<14} {t(name)}")
        return 0
    unknown = [g for g in args.group if g not in {key for key, _, _ in R.GROUPS}]
    if unknown:
        print(t("tests.cli_unknown_group", names=", ".join(unknown)))
        return 2
    ids = list(args.ids)
    if args.failed:
        ids = R.read_last_failures(FAILURES_FILE)
        if not ids:
            print(t("tests.no_saved_failures"))
            return 0
    colors = sys.stdout.isatty() and not args.no_color
    if not args.events:
        print(t("tests.running"))
    report = run(Path(args.start_dir), args.group, ids, json_path=args.json_path, events=args.events)
    style.set_enabled(colors)  # the tests switch colors on and off while they run
    if not args.json_path:
        for line in R.summary_lines(report):
            print(line)
    return 0 if not report["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
