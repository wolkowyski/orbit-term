"""Chooses how to talk to the console: the Windows console, a Unix-like terminal, or plain text."""
import os
import sys

from menu.constants import env
from menu.term.base import TerminalUnavailable


def open_terminal():
    """A terminal backend that can draw full screens and read the mouse, or None to use plain text (for
    example when the output goes to a file, or in Git Bash without a real console)."""
    if env("PLAIN") or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    try:
        if os.name == "nt":
            from menu.term.windows import WindowsConsole
            return WindowsConsole()
        from menu.term.posix import PosixTerminal
        return PosixTerminal()
    except (TerminalUnavailable, OSError, ImportError):
        return None
