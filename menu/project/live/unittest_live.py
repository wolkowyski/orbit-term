"""Runs a project's tests with unittest and, besides unittest's usual output, writes one «@orbit» line per event
(the plan, each result, the end) so Orbit can draw them live. It runs with the project's own Python and imports
nothing from Orbit, so a module of the project can never be confused with one of Orbit's.

    python unittest_live.py START TOP [TEST]     (from the project's folder; TEST: only that test, by its id)
"""
import json
import os
import sys
import time
import traceback
import unittest

PREFIX = "@orbit "


def emit(kind, **data):
    sys.stdout.write(PREFIX + json.dumps({"kind": kind, **data}, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def every_test(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from every_test(item)
        else:
            yield item


def group_of(test):
    """The test's file (its module's last name): «tests.test_app.T.test_x» -> «test_app»."""
    return type(test).__module__.rsplit(".", 1)[-1]


def where(test, tb):
    """(file, line) of the deepest frame of the traceback that is in the test's own file."""
    module = sys.modules.get(type(test).__module__)
    own = os.path.abspath(getattr(module, "__file__", "") or "")
    found = ("", 0)
    for frame in traceback.extract_tb(tb):
        if os.path.abspath(frame.filename) == own:
            found = (os.path.relpath(frame.filename), frame.lineno)
    return found


class LiveResult(unittest.TextTestResult):
    def _result(self, test, outcome, error=None):
        data = {"id": test.id(), "group": group_of(test), "outcome": outcome,
                "description": test.id().rsplit(".", 1)[-1].removeprefix("test_").replace("_", " ").capitalize()}
        if error is not None:
            kind, value, tb = error
            first = str(value).strip().splitlines()[0] if str(value).strip() else kind.__name__
            data["reason"] = first if outcome == "fail" else f"{kind.__name__}: {first}"
            data["file"], data["line"] = where(test, tb)
        emit("result", **data)

    def addSuccess(self, test):
        super().addSuccess(test)
        self._result(test, "ok")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._result(test, "fail", err)

    def addError(self, test, err):
        super().addError(test, err)
        self._result(test, "error", err)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._result(test, "skip")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._result(test, "ok")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._result(test, "fail")


def main(start, top, only=None):
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != here]
    sys.path.insert(0, os.getcwd())
    loader = unittest.TestLoader()
    if only:
        sys.path.insert(0, os.path.abspath(top))
        suite = loader.loadTestsFromName(only)
    else:
        suite = loader.discover(start, top_level_dir=top)
    tests = list(every_test(suite))
    groups = {}
    for test in tests:
        groups[group_of(test)] = groups.get(group_of(test), 0) + 1
    emit("plan", groups=[{"key": key, "name": key, "count": count} for key, count in groups.items()])
    began = time.monotonic()
    result = unittest.TextTestRunner(stream=sys.stderr, resultclass=LiveResult, verbosity=0).run(suite)
    emit("done", seconds=time.monotonic() - began)
    if result.testsRun == 0:
        return 5
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
