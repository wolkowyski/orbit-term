"""The one-line text box used everywhere: questions, settings, the search bar of the menus."""

import re

from orbit.i18n import t
from orbit.ui import clip, style
from orbit.ui.selection import ClickTracker
from orbit.ui.text import char_width, clean_paste, columns_to_index, cut, width, word_at

MAX_LENGTH = 260  # characters that fit in a text box
UNDO = 100  # changes that can be undone


class TextField:
    """Text, cursor and selection of a box, with the keys of any other: the arrows, Home and End move (with Ctrl or Alt,
    by words; with Shift, selecting), Backspace and Delete erase (with Ctrl, a word), Ctrl+A selects everything, Ctrl+C,
    Ctrl+X and Ctrl+V copy, cut and paste, and Ctrl+Z undoes. Ctrl+W, Ctrl+U and Ctrl+E are the ones of a shell. With
    the mouse a click places the cursor, dragging selects and a double click selects a word.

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
        self._before, self._after = [], []  # what it said, to undo and to do it again: (text, cursor)

    # --- state ---

    def set(self, value):
        self.text, self.cursor, self.anchor, self.start = value, len(value), None, 0
        self._before, self._after = [], []

    def selection(self):
        if self.anchor is None or self.anchor == self.cursor:
            return None
        return min(self.cursor, self.anchor), max(self.cursor, self.anchor)

    def _replace_selection(self, new=""):
        span = self.selection() or (self.cursor, self.cursor)
        text = self.text[: span[0]] + new + self.text[span[1] :]
        if len(text) > self.max_length:
            return False
        if text != self.text:
            self._before = [*self._before[-UNDO:], (self.text, self.cursor)]
            self._after = []
        self.text, self.cursor, self.anchor = text, span[0] + len(new), None
        return True

    def _erase(self, target):
        """What is selected or, if nothing is, from the cursor to `target`."""
        if not self.selection():
            self.anchor = target
        self._replace_selection()

    def _go_back(self, come_from, go_to):
        if come_from:
            go_to.append((self.text, self.cursor))
            (self.text, self.cursor), self.anchor = come_from.pop(), None

    def _word(self, step):
        """Where the word before the cursor starts, or where the next one ends."""
        if step < 0:
            return len(re.sub(r"(\w+|[^\w\s]+)\s*$", "", self.text[: self.cursor], count=1))
        return self.cursor + len(re.match(r"\s*(\w+|[^\w\s]+)?", self.text[self.cursor :]).group())

    # --- keyboard ---

    def paste(self, raw):
        pasted = clean_paste(raw)
        if not pasted:
            self.message = style.yellow(t("common.nothing_to_paste"))
            return
        if not self._replace_selection(pasted):
            self.message = style.red(t("common.paste_too_long"))

    def wants(self, key):
        """Whether a key is for the box, in a screen where the keyboard also moves a list. The arrows, Home and End are
        for the text only when there is some."""
        if key.is_char():
            return True
        if key.name in ("left", "right", "home", "end", "delete"):
            return bool(self.text)
        return key.name == "backspace" or (key.ctrl and key.name in "avwuexzy")

    def key(self, key):
        """Handles a key. Returns "enter", "esc", "copy" or None (still editing)."""
        self.message = ""
        if key.name in ("enter", "esc"):
            return key.name
        if key.is_ctrl("c"):
            self._copy()
            return "copy"
        if key.name in ("left", "right", "home", "end"):
            self._move(key)
        elif key.name in ("backspace", "delete"):
            step = -1 if key.name == "backspace" else 1
            by_letter = max(0, min(len(self.text), self.cursor + step))
            self._erase(self._word(step) if key.ctrl or key.alt else by_letter)
        elif key.name == "insert" and key.shift:
            self.paste(clip.paste())
        elif key.ctrl and key.name != "char":
            self._control(key)
        elif key.is_char() and key.alt and key.char in "bfd":  # the ones of a shell
            if key.char == "d":
                self._erase(self._word(1))
            else:
                self.cursor, self.anchor = self._word(-1 if key.char == "b" else 1), None
        elif key.is_char() and key.char >= " " and key.char != "\x7f":
            self._replace_selection(key.char)
        return None

    def _copy(self):
        span = self.selection()
        self.message = clip.copy(self.text[span[0] : span[1]] if span else self.text)

    def _control(self, key):
        if key.name == "a":
            self.anchor, self.cursor = 0, len(self.text)
        elif key.name == "e":
            self.cursor, self.anchor = len(self.text), None
        elif key.name == "v":
            self.paste(clip.paste())
        elif key.name == "x" and self.selection():
            self._copy()
            self._replace_selection()
        elif key.name == "w":
            self._erase(self._word(-1))
        elif key.name == "u":
            self._erase(0)
        elif key.name == "z" and not key.shift:
            self._go_back(self._before, self._after)
        elif key.name in ("y", "z"):
            self._go_back(self._after, self._before)

    def _move(self, key):
        step, by_word = -1 if key.name in ("left", "home") else 1, key.ctrl or key.alt
        if key.name in ("home", "end"):
            target = 0 if step < 0 else len(self.text)
        else:
            target = self._word(step) if by_word else max(0, min(len(self.text), self.cursor + step))
        span = self.selection()
        if key.shift:
            self.anchor = self.cursor if self.anchor is None else self.anchor
        else:
            if span and not by_word and key.name in ("left", "right"):  # it goes to that end of what was selected
                target = span[0] if step < 0 else span[1]
            self.anchor = None
        self.cursor = target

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

    def _visible(self, columns):
        """The part of the text that is in view."""
        self._scroll(columns)
        shown, used = "", 0
        for char in self.text[self.start :]:
            w = char_width(char)
            if used + w > columns:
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

    def render(self, columns, focused=True, highlighted=None):
        """The box in `columns` columns, with one space at each side. Returns (text, cursor column or None). Empty, it
        shows the placeholder. `highlighted`: with the color of what is in use, also without the keyboard."""
        highlighted = focused if highlighted is None else highlighted
        visible = max(1, columns - 2)
        shown = self._visible(visible) if self.text else self.placeholder
        shown += " " * max(0, visible - width(shown))
        if style.enabled():
            if self.text:
                base = style.FIELD if highlighted else style.FIELD_IDLE
            else:
                base = style.FIELD_PLACEHOLDER if highlighted else style.FIELD_PLACEHOLDER_IDLE
            drawn = f"{base} {self._draw(shown, base) if self.text else shown} {style.RESET}"
        else:
            drawn = f"[{shown}]"
        return drawn, 1 + self.cursor_column() if focused else None

    def line(self, columns):
        """Only what is written, without a box of its own, or the placeholder in gray."""
        visible = max(1, columns - 1)
        return self._draw(self._visible(visible), "") if self.text else style.gray(cut(self.placeholder, visible))

    def cursor_column(self):
        """Where the cursor is, counted from where the text starts."""
        return width(self.text[self.start : self.cursor])
