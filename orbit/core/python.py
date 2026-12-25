"""Which Python runs what. Installed with pip or pipx, Orbit has one at hand: the one it runs on. The program that is
downloaded carries it inside, where nobody else can use it: Orbit's own scripts run there, and the projects use the
one of the computer."""

import os
import shutil
import sys

STANDALONE = getattr(sys, "frozen", False)  # the downloaded program (tools/build.py)
FLAG = "--python"


def own():
    """The start of a command that runs a script, or «-m module», of Python's own library."""
    return [sys.executable, FLAG] if STANDALONE else [sys.executable]


def of_the_computer(path=None):
    """The start of a command that runs the Python a project without an environment uses, or None."""
    found = shutil.which("python", path=path)
    if found and "WindowsApps" not in found:
        return [found]
    if not STANDALONE:
        return [sys.executable]  # Windows has a «python» that only opens the Store
    other = shutil.which("py" if os.name == "nt" else "python3", path=path) or found
    return [other] if other else None


def run(arguments):
    """What `own` starts in the downloaded program: the same as «python arguments»."""
    import runpy

    sys.stdout.reconfigure(line_buffering=True)  # what it says is read while it runs
    if arguments[0] == "-m":
        sys.argv = arguments[1:]
        runpy.run_module(arguments[1], run_name="__main__", alter_sys=True)
    else:
        sys.argv = arguments
        runpy.run_path(arguments[0], run_name="__main__")


def release_libraries():
    """On Linux the downloaded program starts looking for libraries in its own folder. Git, npm and the rest have to
    use the ones of the system."""
    if STANDALONE:
        before = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if before:
            os.environ["LD_LIBRARY_PATH"] = before
