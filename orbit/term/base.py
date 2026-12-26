"""What every terminal backend offers. The screens only talk to this, so tests can use a fake one."""


class Terminal:
    """A terminal that draws full screens and reads keys and the mouse.

    start() switches to a screen of its own (the alternate screen, without history), turns the mouse on and
    reads keys one by one. stop() puts everything back exactly as it was. They are called once for the whole
    session, so the mouse never switches on and off between screens."""

    signs = None  # what to draw instead of the signs its font lacks (a table of orbit.ui.signs), if it lacks some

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

    def colors(self):
        """Its real colors (events.Colors) if they are known at once. A terminal that has to be asked says them later,
        as one more event."""
        return


class TerminalUnavailable(Exception):
    """This console cannot be used with the mouse and full screens (for example, Git Bash or a pipe)."""
