"""Uses the downloaded program as somebody would, with made-up projects and a list of its own:

    python tools/standalone/check.py dist/orbit-windows-x64/orbit.exe

It runs with any Python; the program it checks must not need one."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

TEST = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_one(self):\n        self.assertEqual(1, {})\n"
ACTIONS = """from orbit import actions, catalog
catalog.load()
missing = set()
for action in actions._registry.values():
    for written in filter(None, (action.function, action.before)):
        try:
            actions._function(written)
        except ImportError as error:
            missing.add(str(error))
raise SystemExit("\\n".join(sorted(missing)) or None)
"""


class Program:
    def __init__(self, path, home):
        self.path = str(Path(path).resolve())
        self.environment = {**os.environ, "ORBIT_MENU_CONFIG": str(home / "projects.json"), "ORBIT_LANG": "en"}

    def __call__(self, *arguments, code=0, **more):
        done = subprocess.run(
            [self.path, *map(str, arguments)],
            env={**self.environment, **more},
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=60,
        )
        shown = f"orbit {' '.join(map(str, arguments))}\n{done.stdout}{done.stderr}"
        assert done.returncode == code, f"{done.returncode} instead of {code}: {shown}"
        return done.stdout


def project(folder, **files):
    folder.mkdir()
    for name, content in files.items():
        (folder / name.replace("__", ".")).write_text(content, encoding="utf-8")
    return folder


def every_action(orbit, script):
    """Menus are read when they are opened: one that did not come in the download is only missed there."""
    script.write_text(ACTIONS, encoding="utf-8")
    orbit("--python", script)


def its_own_python(orbit, folder):
    """A commit is renamed by a script of Orbit that Git starts as its editor, in the middle of a rebase."""

    def git(*arguments, **more):
        who = {f"GIT_{role}_{what}": "a@b.c" for role in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        return subprocess.run(
            ["git", "-C", folder, *arguments],
            env={**os.environ, **who, **more},
            check=True,
            capture_output=True,
            encoding="utf-8",
        ).stdout.strip()

    git("init", "-q")
    for name in ("one", "two", "three"):
        (folder / name).write_text(name, encoding="utf-8")
        git("add", name)
        git("commit", "-q", "-m", name)
    message = folder.parent / "message.txt"
    message.write_text("renamed\n", encoding="utf-8")
    script = Path(orbit.path).parent / "_internal/orbit/git/rename_editor.py"
    editor = f'"{Path(orbit.path).as_posix()}" --python "{script.as_posix()}"'
    data = {"ORBIT_RENAME_HASH": git("rev-parse", "HEAD~1"), "ORBIT_RENAME_MSG": str(message)}
    git("rebase", "-i", "--root", GIT_EDITOR=editor, GIT_SEQUENCE_EDITOR=editor, **data)
    assert git("log", "--format=%s").split() == ["three", "renamed", "one"], git("log", "--format=%s")


def a_page(orbit, folder):
    """A plain page is served without any Python in the computer."""
    server = subprocess.Popen(
        [orbit.path, folder, "--run"],
        env={**orbit.environment, "PATH": ""},
        stdout=subprocess.PIPE,
        encoding="utf-8",
        stderr=subprocess.DEVNULL,
    )
    try:
        address = re.search(r"http://[\d.:]+/", server.stdout.readline())[0]
        page = urllib.request.urlopen(address, timeout=10).read()
        assert page == b"<h1>hello</h1>", page
    finally:
        if os.name == "nt":  # it is two processes: Orbit and the server
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True)
        else:
            subprocess.run(["pkill", "-P", str(server.pid)])
        server.wait()


def the_screen(orbit):
    """It opens on a real terminal, waits for a key, draws the list, goes into the settings and the themes and closes
    with the keyboard.
    One of the themes is of an older version, as when a new one is unpacked over it."""
    import pty

    left = Path(orbit.path).parent / "_internal/orbit/themes/left_over.json"
    left.write_text('{"base": {"fg": "#FFFFFF", "bg": "#000000"}, "colors": {}}', encoding="utf-8")
    pid, terminal = pty.fork()
    if pid == 0:
        os.execve(orbit.path, [orbit.path], {**orbit.environment, "TERM": "xterm-256color", "COLUMNS": "", "LINES": ""})
    os.set_blocking(terminal, False)
    seen, limit = b"", time.monotonic() + 30

    def wait_for(text):
        nonlocal seen
        while text not in seen:
            assert time.monotonic() < limit, seen.decode("utf-8", "replace")
            try:
                seen += os.read(terminal, 65536)
            except BlockingIOError:
                time.sleep(0.05)

    wait_for(b"Press any key")
    os.write(terminal, b" ")
    wait_for(b"python-app")
    for name, then in ((b"settings", b"Opening animation"), (b"theme", b"Phosphor")):
        os.write(terminal, name)
        time.sleep(0.5)
        os.write(terminal, b"\r")
        wait_for(then)
    left.unlink()
    os.write(terminal, b"\x03")  # Ctrl+C
    try:
        while time.monotonic() < limit:
            try:
                if not os.read(terminal, 65536):
                    break
            except BlockingIOError:
                time.sleep(0.05)
    except OSError:
        pass  # the program closed its side
    assert os.waitpid(pid, os.WNOHANG)[0] or os.waitpid(pid, 0)[0]


def main(path):
    with tempfile.TemporaryDirectory(prefix="orbit ñ ", ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        orbit = Program(path, folder)
        checks = [("version", lambda: orbit("--version").startswith("orbit ") or sys.exit("no version"))]
        checks += [("every menu", lambda: every_action(orbit, folder / "every_action.py"))]
        node = project(folder / "node-app", package__json=json.dumps({"scripts": {"dev": "node -v", "bad": "exit 3"}}))
        page = project(folder / "page", index__html="<h1>hello</h1>")
        good = project(folder / "python-app", test_it__py=TEST.format(1), pyproject__toml="")
        bad = project(folder / "python-bad", test_it__py=TEST.format(2), pyproject__toml="")
        checks += [(f"add {p.name}", lambda p=p: orbit("--add", p)) for p in (node, page, good, bad)]
        checks += [("list", lambda: _all_in(orbit("--list"), "Node.js", "Python", "Web", "python-app"))]
        if shutil.which("npm"):
            checks += [
                ("run a task", lambda: orbit(node, "--run")),
                ("its code", lambda: orbit(node, "-r", "bad", code=3)),
            ]
        if shutil.which("python") or shutil.which("python3"):
            checks += [
                ("tests pass", lambda: orbit(good, "--test")),
                ("tests fail", lambda: orbit(bad, "--test", code=1)),
            ]
        checks += [("a page", lambda: a_page(orbit, page)), ("rename", lambda: its_own_python(orbit, folder / "repo"))]
        (folder / "repo").mkdir()
        if os.name != "nt":
            checks.append(("the screen", lambda: the_screen(orbit)))
        for name, check in checks:
            check()
            print("ok  ", name, flush=True)


def _all_in(text, *wanted):
    assert all(w in text for w in wanted), text


if __name__ == "__main__":
    main(sys.argv[1])
