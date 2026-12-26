"""The short animation when the menu opens: three quick checks, then the logo appears row by row and the
tagline types itself. Any key or click skips it. It is never shown without a full screen, and it can be
switched off in the menu's settings."""

from orbit.i18n import t
from orbit.ui import logo, style
from orbit.ui.screen import Frame, Screen
from orbit.ui.text import width

FRAME_SECONDS = 1 / 30
CHECKS = ("splash.boot_projects", "splash.boot_git", "splash.boot_theme")


class Splash(Screen):
    """Finishes by itself after `duration` seconds (and a short rest), or at the first key or click."""

    def __init__(self, duration=1.6):
        super().__init__()
        self.duration, self.rest = duration, 0.6
        self.started = None
        self._next_frame = 0.0

    def progress(self):
        if self.started is None:
            self.started = self.now()
        return min(1.0, (self.now() - self.started) / self.duration)

    def on_key(self, key):
        super().on_key(key)
        self.finish(True)

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "press":
            self.finish(True)

    def tick(self, now):
        """One new frame every FRAME_SECONDS; then it closes by itself."""
        if self.started is not None and now - self.started >= self.duration + self.rest:
            self.finish(True)
            return True, None
        if now >= self._next_frame:
            self._next_frame = now + FRAME_SECONDS
            return True, self._next_frame
        return False, self._next_frame

    def _checks(self, p):
        lines = []
        for i, key in enumerate(CHECKS):
            moment = 0.1 + i * 0.12
            if p >= moment:
                mark = style.green(t("splash.boot_ok")) if p >= moment + 0.1 else style.gray("...")
                lines.append(f"{style.gray('›')} {t(key)} {mark}")
        return lines

    def render(self, columns, rows):
        p = self.progress()
        size = "big" if columns > logo.columns("big") and rows >= 18 else "small"
        drawing = logo.rows(size, self.now())
        shown = int((p - 0.45) / 0.35 * len(drawing) + 0.999) if p > 0.45 else 0
        tagline = t("splash.tagline")
        typed = tagline[: int(max(0.0, (p - 0.65) / 0.3) * len(tagline))]
        cursor = style.cyan("▌") if p > 0.6 and (p < 1 or int(self.now() * 2) % 2 == 0) else ""
        body = [*self._checks(p), "", *(row if i < shown else "" for i, row in enumerate(drawing)), ""]
        wide = max(width(line) for line in [*drawing, tagline])
        body.append(" " * ((wide - width(tagline)) // 2) + style.gray(typed) + cursor)
        left = max(0, (columns - 1 - wide) // 2)
        lines = [""] * max(0, (rows - len(body) - 2) // 2) + [" " * left + line for line in body]
        lines += [""] * max(0, rows - len(lines) - 1)
        hint = style.gray(t("splash.skip"))
        lines.append(" " * max(0, (columns - 1 - width(hint)) // 2) + hint)
        return Frame(lines)
