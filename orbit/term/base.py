"""What every terminal backend offers. The screens only talk to this, so tests can use a fake one."""

# The names of the shapes of the pointer are the ones of the web. xterm only knows the ones of its cursor font.
X11_SHAPES = {
    "default": "left_ptr",
    "pointer": "hand2",
    "text": "xterm",
    "ns-resize": "sb_v_double_arrow",
    "ew-resize": "sb_h_double_arrow",
    "progress": "watch",
    "not-allowed": "X_cursor",
}


class Terminal:
    """A terminal that draws full screens and reads keys and the mouse.

    start() switches to a screen of its own (the alternate screen, without history), turns the mouse on and
    reads keys one by one. stop() puts everything back exactly as it was. They are called once for the whole
    session, so the mouse never switches on and off between screens."""

    signs = None  # what to draw instead of the signs its font lacks (a table of orbit.ui.signs), if it lacks some

    draws_shapes = False  # it can be asked for another pointer: the ones that do not know how take no notice
    shape_names = {}

    def __init__(self):
        self.started = False
        self.shapes = True  # the settings can say that the pointer never changes
        self.shape = ""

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

    def point(self, shape):
        """The shape of the pointer of the mouse: «pointer», «text»... or "" for the one it had."""
        shape = shape if self.shapes and self.draws_shapes else ""
        if shape != self.shape:
            self.shape = shape
            self.write(f"\033]22;{self.shape_names.get(shape, shape)}\033\\")
            self.flush()

    def dress(self, back, cursor):
        """Its own background and the color of the cursor of the text, as «#RRGGBB» or "" for the ones it had. Between
        the last letter and the edge of the window there is a bit of its background, that Orbit cannot write on."""

    def colors(self):
        """Its real colors (events.Colors) if they are known at once. A terminal that has to be asked says them later,
        as one more event."""
        return


class TerminalUnavailable(Exception):
    """This console cannot be used with the mouse and full screens (for example, Git Bash or a pipe)."""
