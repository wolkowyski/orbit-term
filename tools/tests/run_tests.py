"""Runs the menu's tests. From the «Pykito Menu» folder:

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


class Collector(unittest.TestResult):
    """Remembers every result and prints one character per test, like unittest: . passed, F failed,
    E error, s skipped, x known failure."""

    def __init__(self, stream):
        super().__init__()
        self.stream = stream
        self.items = []
        self.passed = 0

    def _mark(self, char):
        self.stream.write(char)
        self.stream.flush()

    def _add(self, test, kind, error):
        exception_type, value, tb = error
        detail = "".join(traceback.format_exception(exception_type, value, tb))
        test_id = test.id()
        self.items.append({
            "id": test_id, "group": R.group_of(test_id), "description": R.describe(test_id), "kind": kind,
            "reason": R.reason(kind, exception_type.__name__, str(value)), "detail": detail,
        })

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed += 1
        self._mark(".")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._add(test, "failure", err)
        self._mark("F")

    def addError(self, test, err):
        super().addError(test, err)
        self._add(test, "error", err)
        self._mark("E")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._mark("s")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._mark("x")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._mark("u")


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


def run(start=HERE, groups=(), ids=(), stream=None, json_path=None):
    stream = stream or sys.stdout
    import support  # noqa: F401  (switches the tests to a temporary home)
    suite = collect(start, groups, ids)
    result = Collector(stream)
    began = time.monotonic()
    real_stdout = sys.stdout
    sys.stdout = io.StringIO()  # a test printing something must not mix with the progress characters
    try:
        suite.run(result)
    finally:
        sys.stdout = real_stdout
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
    parser = argparse.ArgumentParser(description=t("tests.cli_description"))
    parser.add_argument("--group", action="append", default=[], help=t("tests.cli_group"))
    parser.add_argument("--failed", action="store_true", help=t("tests.cli_failed"))
    parser.add_argument("--list", action="store_true", help=t("tests.cli_list"))
    parser.add_argument("--ids", nargs="*", default=[], help=t("tests.cli_ids"))
    parser.add_argument("--start-dir", default=str(HERE), help=t("tests.cli_start_dir"))
    parser.add_argument("--json", dest="json_path", help=t("tests.cli_json"))
    parser.add_argument("--no-color", action="store_true", help=t("tests.cli_no_color"))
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
    print(t("tests.running"))
    report = run(Path(args.start_dir), args.group, ids, json_path=args.json_path)
    style.set_enabled(colors)  # the tests switch colors on and off while they run
    if not args.json_path:
        for line in R.summary_lines(report):
            print(line)
    return 0 if not report["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
