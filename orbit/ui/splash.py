"""What is seen when Orbit opens. The ring of the logo turns alone in the middle while the projects are read; then it
goes to its place, the letters come out of it, and any key goes in. A key before that goes in at once. It is never shown
without a full screen, and the settings can switch it off, or have it close by itself."""

import math

from orbit.i18n import t
from orbit.ui import cards, colors, logo, style
from orbit.ui.screen import Frame, Screen

FRAME = 1 / 30  # seconds
CALM_FRAME = 0.1  # when only the ring and the last row move
READING, MOST_READING = 1.5, 5.0  # the ring is alone for this long at least, and does not wait for more than this
ARRIVING = 1.1  # the ring becomes the logo
REST = 1.0  # what it stays when it closes by itself
TURNS = 2  # that the ring does while it is alone, besides its own pace
BREATH = 2.6  # seconds from one time that the last row is lit to the next


class Splash(Screen):
    """reader: what reads the projects (home.Reader), or None.  waits: it does not go in without a key."""

    keys_help = None

    def __init__(self, reader=None, waits=True):
        super().__init__()
        self.reader, self.waits = reader, waits
        self.total = reader.left if reader else 0
        self.started = self.read_at = None  # when it began, and when everything was read
        self._next_frame = 0.0

    # --- how far it is ---

    def _reading(self):
        """From 0 to 1: how much of the time that the ring is alone has passed."""
        if self.started is None:
            self.started = self.now()
        return min(1.0, (self.now() - self.started) / READING)

    def _arrived(self):
        """From 0 to 1: how much the ring has become the logo."""
        return 0.0 if self.read_at is None else min(1.0, (self.now() - self.read_at) / ARRIVING)

    def on_key(self, key):
        super().on_key(key)
        self.finish()

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "press":
            self.finish()

    def finish(self, value=None):
        if self.reader:
            self.reader.stop()
        super().finish(value)

    def tick(self, now):
        if self.reader:
            self.reader.collect()
        still_reading = self.reader and self.reader.left
        if self.read_at is None and self._reading() == 1.0 and (not still_reading or now - self.started > MOST_READING):
            self.read_at = now
        done = self.read_at is not None and now - self.read_at > ARRIVING
        if done and not self.waits and now - self.read_at > ARRIVING + REST:
            self.finish()
            return True, None
        if done and now - self.read_at > logo.RESTS:  # nobody is there
            return False, None
        if now < self._next_frame:
            return False, self._next_frame
        self._next_frame = now + (CALM_FRAME if done else FRAME)
        return True, self._next_frame

    # --- drawing ---

    def _turning(self):
        """The moment of the logo: faster while it is alone, and at its pace when it gets to the first screen."""
        left = 1 - self._reading()
        return self.now() - TURNS * logo.TURN * left * left

    def _says(self):
        """Under the ring what is being done, and under the logo what Orbit is."""
        arrived = self._arrived()
        if arrived:
            text = t("splash.tagline")
            return style.gray(text[: math.ceil(len(text) * max(0.0, arrived * 2 - 1))])
        if self._reading() < 0.3 or not self.total:
            return style.gray(t("splash.colors"))
        return style.gray(t("splash.reading", n=min(self.total, self.total - self.reader.left + 1), total=self.total))

    def _last_row(self):
        if self._arrived() < 1:
            return ""
        text = t("splash.any_key") if self.waits else ""
        gray, letters = style.tone("gray"), style.tone("text")
        if not (style.enabled() and gray.startswith("#") and letters.startswith("#")):
            return style.gray(text)
        lit = 0.5 - 0.5 * math.cos((self.now() - self.read_at - ARRIVING) * 2 * math.pi / BREATH)
        return style.painted(colors.mix(gray, letters, round(lit, 1))) + text + style.RESET

    def render(self, columns, rows):
        size = "big" if columns > logo.columns("big") and rows >= 18 else "small"
        says = self._says()
        body = [*logo.rows(size, self._turning(), self._arrived()), "", "", says, "", "", self._last_row()]
        top = max(0, (rows - len(body)) // 2)
        if columns <= logo.columns("small"):
            body = [says, "", self._last_row()]
        wide = logo.columns(size)
        left = " " * max(0, (columns - 1 - wide) // 2)
        drawn = [left + row for row in body[:-6]]
        drawn += [cards.centered(row, columns - 1) if row else "" for row in body[-6:]]
        return Frame([*[""] * top, *drawn][:rows])
