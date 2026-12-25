"""Copy and paste with the system clipboard (Windows, macOS, and Linux with wl-copy, xclip or xsel)."""

import os
import shutil
import subprocess
import sys

from orbit.ui.text import clean_paste

_COPY_COMMANDS = (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"])
_PASTE_COMMANDS = (
    ["wl-paste", "--no-newline"],
    ["xclip", "-selection", "clipboard", "-o"],
    ["xsel", "--clipboard", "--output"],
)


def copy(text):
    """Puts `text` in the clipboard. Returns "copied", "empty", "unavailable" or "failed"."""
    if not text:
        return "empty"
    try:
        if os.name == "nt":
            subprocess.run(
                ["clip"], input=text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16"), check=True
            )
            return "copied"
        if sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
            return "copied"
        for command in _COPY_COMMANDS:
            if shutil.which(command[0]):
                subprocess.run(
                    command,
                    input=text.encode("utf-8"),
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                return "copied"
        return "unavailable"
    except (OSError, subprocess.SubprocessError):
        return "failed"


def paste():
    """The clipboard text, already cleaned for a one-line box, or "" if there is none."""
    try:
        if os.name == "nt":
            return clean_paste(_paste_windows())
        if sys.platform == "darwin":
            command = ["pbpaste"]
        else:
            command = next((c for c in _PASTE_COMMANDS if shutil.which(c[0])), None)
            if command is None:
                return ""
        result = subprocess.run(command, capture_output=True, timeout=5)
        return clean_paste(result.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.SubprocessError):
        return ""


def _paste_windows():
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.OpenClipboard.argtypes, user32.OpenClipboard.restype = [wintypes.HWND], wintypes.BOOL
    user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
    user32.CloseClipboard.argtypes, user32.CloseClipboard.restype = [], wintypes.BOOL
    kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wintypes.HANDLE], ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes, kernel32.GlobalUnlock.restype = [wintypes.HANDLE], wintypes.BOOL
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
