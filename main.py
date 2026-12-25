"""Opens Orbit without installing it: «python main.py» (or a double click)."""

import sys

if sys.version_info < (3, 11):
    sys.exit("Orbit needs Python 3.11 or newer; this one is " + sys.version.split()[0])

from orbit.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
