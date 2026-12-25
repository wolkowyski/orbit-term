"""Runs the tests, each file in its own process and several at the same time. From Orbit's folder:

    python tests/run.py            all of them
    python tests/run.py git live   only test_git.py and test_live.py

They never use the real terminal, projects or settings. «python -m unittest discover tests» works too, one by one."""

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
# What failed can have letters that the system's alphabet lacks. Said only to this process: the programs that the
# tests start have to work with the alphabet they would get.
UNITTEST = """import sys, unittest
sys.stdout.reconfigure(encoding="utf-8"), sys.stderr.reconfigure(encoding="utf-8")
unittest.main(module=None)"""


def run(name):
    began = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-c", UNITTEST, name],
        cwd=HERE,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return name, done.returncode, time.monotonic() - began, done.stdout.decode("utf-8", "replace")


def main(wanted):
    sys.stdout.reconfigure(encoding="utf-8")
    names = [f"test_{name}" for name in wanted] or sorted(p.stem for p in HERE.glob("test_*.py"))
    began, failed = time.monotonic(), []
    with ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        for name, code, seconds, output in pool.map(run, names):
            said = next((line for line in output.splitlines() if line.startswith("Ran ")), "did not run")
            print(f"{'ok  ' if code == 0 else 'FAIL'} {name:<16} {said.split(' in ')[0]:<14} {seconds:5.1f} s")
            if code:
                failed.append(output)
    for output in failed:
        print("\n" + output)
    print(f"\n{'All passed' if not failed else f'{len(failed)} files failed'} in {time.monotonic() - began:.1f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
