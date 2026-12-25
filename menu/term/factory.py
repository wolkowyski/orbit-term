"""Chooses how to talk to the console: the Windows console, a Unix-like terminal, or plain text."""
import os
import sys

from menu.constants import env
from menu.term.base import TerminalUnavailable


def open_terminal():
    """A terminal backend that can draw full screens and read the mouse, or None to use plain text (for
    example when the output goes to a file, or in Git Bash without a real console)."""
    if env("PLAIN") or os.environ.get("TERM") == "dumb" or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    try:
        if os.name == "nt":
            from menu.term.windows import WindowsConsole
            return WindowsConsole()
        from menu.term.posix import PosixTerminal
        return PosixTerminal()
    except (TerminalUnavailable, OSError, ImportError):
        return None


def colors_wanted():
    """False when NO_COLOR is set (https://no-color.org)."""
    return not os.environ.get("NO_COLOR")


def plain_text_has_colors():
    """Whether plain text (without full screens) can carry colors on this console."""
    if not colors_wanted() or os.environ.get("TERM") == "dumb" or not sys.stdout.isatty():
        return False
    if os.name != "nt":
        return True
    from menu.term.windows import enable_colors
    return enable_colors()
