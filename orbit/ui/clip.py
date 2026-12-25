"""Copy and paste for the screens. `backend` can be swapped (the tests use a fake clipboard)."""

from orbit.i18n import t
from orbit.term import clipboard as backend
from orbit.ui import style

_MESSAGES = {
    "copied": "common.copied",
    "empty": "common.nothing_to_copy",
    "unavailable": "common.clipboard_unavailable",
    "failed": "common.copy_failed",
}


def copy(text):
    """Copies `text` and returns the message to show (green if it worked, yellow if not)."""
    status = backend.copy(text)
    message = t(_MESSAGES.get(status, "common.copy_failed"))
    return style.green(message) if status == "copied" else style.yellow(message)


def paste():
    return backend.paste()
