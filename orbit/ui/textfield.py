"""The one-line text box used everywhere: questions, settings, the search bar of the menus."""

from orbit.i18n import t
from orbit.ui import clip, style
from orbit.ui.selection import ClickTracker
from orbit.ui.text import char_width, clean_paste, columns_to_index, width, word_at

MAX_LENGTH = 260  # characters that fit in a text box


class TextField:
    """Text, cursor and selection of a box, with every editing key: typing, Backspace, Delete, arrows,
    Home/End (with Shift they select), Ctrl+A, Ctrl+C (copies), Ctrl+V or Shift+Insert (pastes). With the
    mouse a click places the cursor, dragging selects and a double click selects a word.

    It does not know where it is drawn: `render` returns its text and the screen gives back the mouse column
    relative to where the text starts."""

    def __init__(self, value="", placeholder="", max_length=MAX_LENGTH):
        self.text = value
        self.cursor = len(value)
        self.anchor = None
        self.placeholder = placeholder
        self.max_length = max_length
        self.start = 0  # first character shown when the text does not fit
        self.message = ""  # result of copying or pasting, shown by the screen
        self.dragging = False
        self.clicks = ClickTracker()

    # --- state ---

    def set(self, value):
        self.text, self.cursor, self.anchor, self.start = value, len(value), None, 0

    def selection(self):
        if self.anchor is None or self.anchor == self.cursor:
            return None
        return min(self.cursor, self.anchor), max(self.cursor, self.anchor)

    def _replace_selection(self, new=""):
        span = self.selection() or (self.cursor, self.cursor)
        text = self.text[: span[0]] + new + self.text[span[1] :]
        if len(text) > self.max_length:
            return False
        self.text, self.cursor, self.anchor = text, span[0] + len(new), None
        return True

    # --- keyboard ---

    def paste(self, raw):
        pasted = clean_paste(raw)
        if not pasted:
            self.message = style.yellow(t("common.nothing_to_paste"))
            return
        if not self._replace_selection(pasted):
            self.message = style.red(t("common.paste_too_long"))

    def key(self, key):
        """Handles a key. Returns "enter", "esc", "copy" or None (still editing)."""
        self.message = ""
        if key.name == "enter":
            return "enter"
        if key.name == "esc":
            return "esc"
        if key.is_ctrl("c"):
            span = self.selection()
            self.message = clip.copy(self.text[span[0] : span[1]] if span else self.text)
            return "copy"
        if key.is_ctrl("a"):
            self.anchor, self.cursor = 0, len(self.text)
            return None
        if key.is_ctrl("v") or (key.shift and key.name == "insert"):
            self.paste(clip.paste())
            return None
        span = self.selection()
        if key.name in ("left", "right", "home", "end"):
            target = {
                "left": max(0, self.cursor - 1),
                "right": min(len(self.text), self.cursor + 1),
                "home": 0,
                "end": len(self.text),
            }[key.name]
            if key.shift:
                if self.anchor is None:
                    self.anchor = self.cursor
                self.cursor = target
            elif span and key.name in ("left", "right"):
                self.cursor, self.anchor = (span[0] if key.name == "left" else span[1]), None
            else:
                self.cursor, self.anchor = target, None
            return None
        if key.name in ("backspace", "delete"):
            if span:
                self._replace_selection()
            elif key.name == "backspace" and self.cursor > 0:
                self.text = self.text[: self.cursor - 1] + self.text[self.cursor :]
                self.cursor -= 1
            elif key.name == "delete":
                self.text = self.text[: self.cursor] + self.text[self.cursor + 1 :]
            return None
        if key.is_char() and not key.ctrl and key.char >= " " and key.char != "\x7f":
            self._replace_selection(key.char)
        return None

    # --- mouse ---

    def position_at(self, column):
        """The character under `column` (columns counted from where the visible text starts)."""
        shown = self.text[self.start :]
        return min(len(self.text), self.start + columns_to_index(shown, max(0, column)))

    def mouse(self, kind, column, double=False, now=None):
        """A mouse event over the box (`column` relative to the visible text; outside the box while dragging
        it is the column it would have). Returns True if the box used the event."""
        if kind == "press":
            position = self.position_at(column)
            if self.clicks.press(column, double, now):
                self.anchor, self.cursor = word_at(self.text, position)
                self.dragging = False
            else:
                self.anchor = self.cursor = position
                self.dragging = True
            return True
        if kind == "drag" and self.dragging:
            self.cursor = self.position_at(column)
            return True
        if kind in ("release", "move") and self.dragging:
            self.dragging = False
            if self.anchor == self.cursor:
                self.anchor = None
            return True
        return False

    # --- drawing ---

    def _scroll(self, visible):
        """Moves the visible part so the cursor is always in view."""
        self.start = min(self.start, self.cursor)
        while self.start < self.cursor and width(self.text[self.start : self.cursor]) >= visible:
            self.start += 1
        while self.start > 0 and width(self.text[self.start - 1 :]) < visible:
            self.start -= 1

    def _visible_text(self, visible):
        shown, used = "", 0
        for char in self.text[self.start :]:
            w = char_width(char)
            if used + w > visible:
                break
            shown += char
            used += w
        return shown

    def _draw(self, shown, base):
        span = self.selection()
        if not span or not style.enabled():
            return shown
        a = max(0, span[0] - self.start)
        b = max(0, min(len(shown), span[1] - self.start))
        if a >= b:
            return shown
        return f"{shown[:a]}{style.SELECTION}{shown[a:b]}{style.RESET}{base}{shown[b:]}"

    def render(self, columns, boxed=True, focused=True, highlighted=None):
        """The box in `columns` columns. Returns (text, cursor column or None).

        boxed=True draws a box with one space of padding on each side and shows the placeholder when empty
        (white while focused or highlighted, gray otherwise). boxed=False draws only the text (a typing line)."""
        highlighted = focused if highlighted is None else highlighted
        if not boxed:
            visible = max(1, columns - 1)
            self._scroll(visible)
            shown = self._visible_text(visible)
            return self._draw(shown, ""), width(self.text[self.start : self.cursor])
        visible = max(1, columns - 2)
        self._scroll(visible)
        empty = not self.text
        shown = self.placeholder if empty else self._visible_text(visible)
        shown = shown + " " * max(0, visible - width(shown))
        if style.enabled():
            if empty:
                base = style.FIELD_PLACEHOLDER if highlighted else style.FIELD_PLACEHOLDER_IDLE
            else:
                base = style.FIELD if highlighted else style.FIELD_IDLE
            drawn = f"{base} {self._draw(shown, base) if not empty else shown} {style.RESET}"
        else:
            drawn = f"[{shown}]"
        cursor = 1 + width(self.text[self.start : self.cursor])
        return drawn, (cursor if focused else None)
