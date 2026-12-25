"""What is known of a run of tests while it goes, built from what the test program writes. Python's tests say it with
«@orbit {json}» lines (Orbit adds them: see unittest_live.py and pytest_live). The other tools are read as they are:
`cargo test`, `go test -json`, and the ✓ and ✗ of Jest, Vitest, Mocha or Node."""

import json
import re
import time

from orbit.ui.text import sanitize, strip_ansi

PREFIX = "@orbit "
FAILED = ("fail", "error")


class Group:
    """The tests of one file (or package)."""

    def __init__(self, key, name, count=0, results=()):
        self.key, self.name, self.count = key, name, count
        self.results = list(results)  # outcomes in the order they arrived

    def done(self):
        return len(self.results)

    def failed(self):
        return sum(1 for r in self.results if r in FAILED)


class LiveRun:
    def __init__(self, tool=""):
        self.groups = {}
        self.failures = []  # the results of the tests that failed, in order
        self.output = []  # every line that was not only for Orbit
        self.started = time.monotonic()
        self.seconds = None  # set when the run ends
        self.told_the_end = False
        self.finished = False
        self.reader = READERS[tool](self) if tool in READERS else None

    def feed(self, line):
        """Takes one line of the program. What it says ends up on the screen, so it is made safe first."""
        start = line.find(PREFIX)
        if start >= 0:
            try:
                event = json.loads(line[start + len(PREFIX) :])
            except ValueError:
                event = None
            if isinstance(event, dict):
                if start:  # something written without a line break before the event (progress dots)
                    self.output.append(sanitize(line[:start]))
                self._event(event)
                return
        line = sanitize(line)
        if self.reader is None or self.reader.read(strip_ansi(line)) is not False:
            self.output.append(line)

    def _event(self, event):
        kind = event.get("kind")
        if kind == "plan":
            for g in event.get("groups", []):
                self.expect(g["key"], int(g.get("count", 0)), g.get("name"))
        elif kind == "result":
            self.result(
                event.get("id", ""),
                event.get("group", ""),
                event.get("outcome", "ok"),
                event.get("description"),
                event.get("reason", ""),
                event.get("file", ""),
                event.get("line", 0),
            )
        elif kind == "done":
            self.told_the_end = True

    def expect(self, key, count, name=None):
        group = self.groups.setdefault(key, Group(key, name or key))
        group.count += count

    def result(self, test, group, outcome, description=None, reason="", file="", line=0):
        found = self.groups.setdefault(group, Group(group, group))
        found.results.append(outcome)
        found.count = max(found.count, found.done())
        if outcome in FAILED:
            self.failures.append(
                {
                    "id": test,
                    "group": group,
                    "description": sanitize(description or test),
                    "reason": sanitize(reason),
                    "file": file,
                    "line": line,
                }
            )

    def explain(self, test, reason="", file="", line=0):
        """Adds to a failed test what was said of it later."""
        for failure in self.failures:
            if failure["id"] == test:
                failure.update(
                    {
                        key: value
                        for key, value in (("reason", reason), ("file", file), ("line", line))
                        if value and not failure[key]
                    }
                )

    def end(self):
        self.finished, self.seconds = True, time.monotonic() - self.started

    def total(self):
        return sum(g.count for g in self.groups.values())

    def done(self):
        return sum(g.done() for g in self.groups.values())

    def elapsed(self):
        return self.seconds if self.seconds is not None else time.monotonic() - self.started

    def cut_short(self):
        """The program ended without saying so and with tests still to run: it crashed or was closed."""
        return self.finished and not self.told_the_end and self.done() < self.total()


class Cargo:
    """«running 3 tests», «test name ... ok» and, at the end, why each one failed."""

    def __init__(self, run):
        self.run, self.group, self.about = run, "tests", None

    def read(self, line):
        if found := re.match(r"\s*Running (?:unittests )?(\S+)|\s*Doc-tests (\S+)", line):
            self.group = found.group(1) or f"doc {found.group(2)}"
        elif found := re.match(r"running (\d+) tests?$", line):
            if int(found.group(1)):
                self.run.expect(self.group, int(found.group(1)))
        elif found := re.match(r"test (.+?)(?: - should panic)? \.\.\. (ok|FAILED|ignored)", line):
            outcome = {"ok": "ok", "FAILED": "fail", "ignored": "skip"}[found.group(2)]
            self.run.result(found.group(1), self.group, outcome)
        elif found := re.match(r"---- (.+?) stdout ----", line):
            self.about = found.group(1)
        elif self.about and (found := re.search(r"panicked at (?:'(.*)', )?(.+?):(\d+):\d+:?$", line)):
            self.run.explain(self.about, found.group(1) or "", found.group(2), int(found.group(3)))
        elif self.about and line.strip() and not line.startswith(("thread ", "note:")):
            self.run.explain(self.about, line.strip())


class Go:
    """One JSON object per line. What a test writes comes before its result."""

    def __init__(self, run):
        self.run, self.said, self.packages = run, {}, set()

    def read(self, line):
        try:
            event = json.loads(line)
            action, package = event["Action"], event.get("Package") or event.get("ImportPath", "")
        except (ValueError, KeyError, TypeError):
            return None
        test = event.get("Test", "").split("/")[0]
        if action in ("output", "build-output"):
            text = sanitize(event.get("Output", "").rstrip("\n"))
            self.run.output.append(text)
            self.said.setdefault((package.split(" ")[0], test), []).append(text)
        elif action in ("pass", "fail", "skip") and "/" not in event.get("Test", ""):
            said = self.said.get((package, test), [])
            where = next(
                (found for text in said if (found := re.match(r"\s*(\S+\.go):(\d+)(?::\d+)?: (.*)", text))), None
            )
            if test:
                self.packages.add(package)
            elif action != "fail" or package in self.packages:
                return False  # how the whole package ended: its tests already said it
            folder = package.split("/", 1)[1] + "/" if "/" in package and where and test else ""
            self.run.result(
                f"{package}.{test}" if test else package,
                package.rpartition("/")[2] or package,
                {"pass": "ok", "fail": "fail" if test else "error", "skip": "skip"}[action],
                test or package,
                where.group(3) if where else "",
                self._file(folder, where),
                int(where.group(2)) if where else 0,
            )
        return False  # the JSON itself is not for reading

    @staticmethod
    def _file(folder, where):
        return "" if where is None else where.group(1) if "/" in where.group(1) else folder + where.group(1)


class Checks:
    """The marks that JavaScript's test tools write: «✓ name (3 ms)», «✕ name», «FAIL src/a.test.js»."""

    PASSED, NOT = "✓✔√", "✕✗✖×"

    def __init__(self, run):
        self.run, self.group, self.seen, self.about = run, "tests", set(), None

    def read(self, line):
        text = line.strip()
        if found := re.match(r"(PASS|FAIL|RUNS)\s+(\S+\.\w+)", text):
            self.group = found.group(2)
        elif found := re.match(r"▶ (.+)", text):
            self.group = re.sub(r" \([\d.]+m?s\)$", "", found.group(1))
        elif text[:1] in self.PASSED + self.NOT and text[1:2] == " ":
            name = re.sub(r"\s+\(?[\d.]+\s*m?s\)?$", "", text[2:].strip())
            test = f"{self.group} {name}"
            if name.startswith("failing tests") or name == self.group:
                return
            self.about = test
            if test not in self.seen and not any(s.endswith(f" {name}") for s in self.seen if text[0] in self.NOT):
                self.seen.add(test)
                self.run.result(test, self.group, "ok" if text[0] in self.PASSED else "fail", name)
        elif self.about and (
            found := re.search(r"(?:^|[\s(])((?:[A-Za-z]:)?[\w./\\@-]+\.[cm]?[jt]sx?):(\d+):\d+", text)
        ):
            if "node_modules" not in text and "node:" not in text:
                self.run.explain(self.about, file=found.group(1), line=int(found.group(2)))
        elif self.about and re.match(r"(\w*Error\b|expect\(|Expected|assert)", text):
            self.run.explain(self.about, text)


READERS = {"cargo": Cargo, "go": Go, "checks": Checks}
