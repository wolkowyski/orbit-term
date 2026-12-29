"""Runs a project's tests with unittest and, besides unittest's usual output, writes one «@orbit» line per event
(the plan, each result, the end) so Orbit can draw them live. It runs with the project's own Python and imports
nothing from Orbit, so a module of the project can never be confused with one of Orbit's.

    python unittest_live.py START TOP [TEST...]  (from the project's folder; TEST: only those tests or files, by name)
"""

import json
import os
import sys
import time
import traceback
import unittest

PREFIX = "@orbit "
LONGEST = 8000  # letters of what is said of a failure
OUTPUT = sys.stdout  # kept from the start: a test may leave another one in its place


def emit(kind, **data):
    OUTPUT.write(PREFIX + json.dumps({"kind": kind, **data}) + "\n")
    OUTPUT.flush()


def every_test(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from every_test(item)
        else:
            yield item


def group_of(test):
    """The test's file (its module's last name): «tests.test_app.T.test_x» -> «test_app». Two things of unittest
    stand in for tests: a file that could not be imported and a setUpClass that failed; both name what failed."""
    kind = type(test).__name__
    if kind == "_FailedTest":
        return test.id().rsplit(".", 1)[-1]
    if kind == "_ErrorHolder":  # «setUpClass (tests.test_app.T)», «setUpModule (tests.test_app)»
        name, _, place = test.id().rstrip(")").partition(" (")
        parts = place.split(".")
        return parts[-1] if name.endswith("Module") or len(parts) < 2 else parts[-2]
    return type(test).__module__.rsplit(".", 1)[-1]


def where(test, tb):
    """(file, line) of the deepest frame of the traceback that is in the test's own file."""
    module = sys.modules.get(type(test).__module__)
    own = os.path.abspath(getattr(module, "__file__", "") or "")
    found = ("", 0)
    if type(test).__name__ in ("_FailedTest", "_ErrorHolder"):  # these live in a file of unittest
        return found
    for frame in traceback.extract_tb(tb):
        if os.path.abspath(frame.filename) == own:
            found = (os.path.relpath(frame.filename), frame.lineno)
    return found


def definition(test):
    """(file, line) where the test is written, or nothing if it cannot be known."""
    method = getattr(test, getattr(test, "_testMethodName", None) or "", None)
    code = getattr(getattr(method, "__wrapped__", method), "__code__", None)
    if code is None or type(test).__name__ == "_FailedTest":
        return "", 0
    try:
        return os.path.relpath(code.co_filename), code.co_firstlineno
    except ValueError:  # in another disk
        return code.co_filename, code.co_firstlineno


class LiveResult(unittest.TextTestResult):
    broken_by_a_part = None  # the last test one of whose subTest() failed: it is told once
    began = None

    def startTest(self, test):
        super().startTest(test)
        self.began = time.monotonic()

    def _result(self, test, outcome, error=None):
        name = test.id() if "(" in test.id() else test.id().rsplit(".", 1)[-1]
        data = {
            "id": test.id(),
            "group": group_of(test),
            "outcome": outcome,
            "description": name.removeprefix("test_").replace("_", " ").capitalize(),
        }
        data["file"], data["starts"] = definition(test)
        if self.began is not None:
            data["seconds"] = round(time.monotonic() - self.began, 3)
        if error is not None:
            kind, value, tb = error
            first = str(value).strip().splitlines()[0] if str(value).strip() else kind.__name__
            data["reason"] = first if outcome == "fail" else f"{kind.__name__}: {first}"
            place, data["line"] = where(test, tb)
            data["file"] = place or data["file"]
            data["trace"] = self._exc_info_to_string(error, test)[-LONGEST:]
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

    def addSubTest(self, test, part, err):
        super().addSubTest(test, part, err)
        if err is not None and self.broken_by_a_part is not test:
            self.broken_by_a_part = test
            self._result(test, "fail" if issubclass(err[0], test.failureException) else "error", err)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._result(test, "skip")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._result(test, "ok")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._result(test, "fail")


def main(start, top, *only):
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != here]
    sys.path.insert(0, os.getcwd())
    loader = unittest.TestLoader()
    if only:
        sys.path.insert(0, os.path.abspath(top))
        suite = loader.loadTestsFromNames(only)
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
    sys.exit(main(*sys.argv[1:]))
