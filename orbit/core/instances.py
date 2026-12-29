"""The other Orbits that are open with the same data. Each one keeps a file locked while it lives: the system lets it
go when the program ends in any way, so one that was closed badly is never taken for open."""

import os
import time

from orbit.core import store

EACH = 1.0  # seconds between two looks at whether another one asked this one to close


def _folder():
    return store.data_folder() / "open"


def _lock(file):
    """True if nobody else had it."""
    try:
        if os.name == "nt":
            import msvcrt

            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


class Instance:
    """This Orbit. Without a place to write it is alone: nothing else depends on it."""

    def __init__(self):
        self.file, self.path, self.asked_at = None, _folder() / f"{os.getpid()}.lock", 0.0
        self.asks = self.path.with_suffix(".close")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.asks.unlink(missing_ok=True)
            self.file = open(self.path, "w")  # noqa: SIM115 - it is open for as long as Orbit is
            _lock(self.file)
        except OSError:
            pass

    def others(self):
        """[(its file, since when)] of the ones that are open. What the ones that ended left is taken out."""
        found = []
        for path in _folder().glob("*.lock") if _folder().is_dir() else ():
            if path == self.path:
                continue
            try:
                with open(path, "r+") as file:
                    if not _lock(file):
                        found.append((path, path.stat().st_ctime if os.name == "nt" else path.stat().st_mtime))
                        continue
                path.unlink(missing_ok=True)
                path.with_suffix(".close").unlink(missing_ok=True)
            except OSError:
                continue
        return sorted(found, key=lambda one: one[1])

    @staticmethod
    def ask_to_close(path):
        try:
            path.with_suffix(".close").touch()
        except OSError:
            pass

    def was_asked_to_close(self):
        """Looked at once a second at most."""
        now = time.monotonic()
        if now - self.asked_at < EACH:
            return False
        self.asked_at = now
        return self.asks.exists()

    def leave(self):
        if self.file is not None:
            self.file.close()
        for path in (self.path, self.asks):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
