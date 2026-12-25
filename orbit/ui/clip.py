"""Copy and paste for the screens. `backend` can be set to another clipboard (the tests use a fake one)."""

from orbit.i18n import t
from orbit.ui import style

_MESSAGES = {
    "copied": "common.copied",
    "empty": "common.nothing_to_copy",
    "unavailable": "common.clipboard_unavailable",
    "failed": "common.copy_failed",
}


backend = None


def _clipboard():
    if backend is not None:
        return backend
    from orbit.term import clipboard  # it needs subprocess, slow to load

    return clipboard


def copy(text):
    """Copies `text` and returns the message to show (green if it worked, yellow if not)."""
    status = _clipboard().copy(text)
    message = t(_MESSAGES.get(status, "common.copy_failed"))
    return style.green(message) if status == "copied" else style.yellow(message)


def paste():
    return _clipboard().paste()
