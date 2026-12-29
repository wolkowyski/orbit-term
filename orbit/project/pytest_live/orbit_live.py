"""A pytest plugin (-p orbit_live) that writes one «@orbit» line per event, so Orbit can draw the tests while they run.
It runs with the project's own Python and imports nothing from Orbit."""

import json
import os

# pytest takes the output away while the tests run: this is a copy of the real one, made before that.
_output = os.fdopen(os.dup(1), "w", encoding="utf-8")


LONGEST = 8000  # letters of what is said of a failure


def emit(kind, **data):
    _output.write("@orbit " + json.dumps({"kind": kind, **data}) + "\n")
    _output.flush()


def _group(nodeid):
    return nodeid.split("::", 1)[0]


def _tell(report, outcome):
    data = {
        "id": report.nodeid,
        "group": _group(report.nodeid),
        "outcome": outcome,
        "description": report.nodeid.split("::", 1)[-1].replace("::", " · "),
    }
    file, line = (getattr(report, "location", None) or ("", None))[:2]
    data["file"], data["starts"] = file or "", (line or 0) + 1 if file else 0
    if getattr(report, "duration", None) is not None:
        data["seconds"] = round(report.duration, 3)
    if outcome in ("fail", "error"):
        data["trace"] = str(getattr(report, "longreprtext", ""))[-LONGEST:]
        crash = getattr(report.longrepr, "reprcrash", None)
        text = crash.message if crash else str(report.longrepr)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        data["reason"] = lines[0] if crash and lines else lines[-1] if lines else ""
        data["file"] = _group(report.nodeid)
        entries = getattr(getattr(report.longrepr, "reprtraceback", None), "reprentries", [])
        places = [e.reprfileloc for e in entries if getattr(e, "reprfileloc", None)]
        own = [p.lineno for p in places if str(p.path).replace("\\", "/").endswith(_group(report.nodeid))]
        data["line"] = own[-1] if own else (report.location[1] or 0) + 1 if getattr(report, "location", None) else 0
    emit("result", **data)


def pytest_collection_finish(session):
    groups = {}
    for item in session.items:
        groups[_group(item.nodeid)] = groups.get(_group(item.nodeid), 0) + 1
    emit("plan", groups=[{"key": key, "name": key, "count": count} for key, count in groups.items()])


def pytest_collectreport(report):
    if report.failed:
        _tell(report, "error")


def pytest_runtest_logreport(report):
    if report.when == "call" or (report.when == "setup" and not report.passed):
        expected = hasattr(report, "wasxfail")
        _tell(
            report,
            "ok"
            if report.passed or expected
            else "skip"
            if report.skipped
            else "fail"
            if report.when == "call"
            else "error",
        )
    elif report.when == "teardown" and report.failed:
        _tell(report, "error")


def pytest_sessionfinish(session):
    emit("done")
