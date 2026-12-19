"""Opens Pykito Menu. Run it with «python main.py» (or a double click)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from menu.app import main  # noqa: E402

if __name__ == "__main__":
    main()
