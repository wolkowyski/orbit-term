"""What every terminal backend offers. The screens only talk to this, so tests can use a fake one."""
from contextlib import contextmanager


class Terminal:
    """A terminal that draws full screens and reads keys and the mouse.

    start() switches to a screen of its own (the alternate screen, without history), turns the mouse on and
    reads keys one by one. stop() puts everything back exactly as it was. They are called once for the whole
    session, so the mouse never switches on and off between screens."""

    interactive = True

    def __init__(self):
        self.started = False

    def start(self):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError

    def size(self):
        """(columns, rows) of the window."""
        raise NotImplementedError

    def read(self, timeout=None):
        """The next event (Key, Mouse, Paste or Resize), or None if nothing arrives within `timeout` seconds
        (None = wait as long as needed)."""
        raise NotImplementedError

    def write(self, data):
        raise NotImplementedError

    def flush(self):
        pass

    @contextmanager
    def suspended(self):
        """Gives the normal terminal back for a while (for a program that needs it) and then returns."""
        was_started = self.started
        if was_started:
            self.stop()
        try:
            yield
        finally:
            if was_started:
                self.start()


class TerminalUnavailable(Exception):
    """This console cannot be used with the mouse and full screens (for example, Git Bash or a pipe)."""
