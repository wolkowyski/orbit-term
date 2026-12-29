"""The console screen: what an action wrote, with a question or a pause at the bottom.

Everything an action says goes to a transcript. Questions (yes/no, choose one, type a value), pauses, the
output view and the output of a running program are all this same screen: the text above can be scrolled
with the wheel and selected with the mouse (Ctrl+C copies), and the part at the bottom is always drawn by the
menu itself, so it can always be clicked, whatever happened above."""

import queue
from itertools import islice

from orbit.i18n import t
from orbit.term.events import Key
from orbit.ui import buttons, cards, clip, style
from orbit.ui.marquee import fit
from orbit.ui.pointer import LINK, inside
from orbit.ui.screen import Frame, Screen, hit
from orbit.ui.scrollbar import Bar
from orbit.ui.selection import TextSelection
from orbit.ui.text import (
    cut,
    highlight_range,
    sanitize,
    split_rows,
    split_rows_by_words,
    strip_ansi,
    width,
    window,
    wrap_words,
)
from orbit.ui.textfield import TextField

WIDEST_MESSAGE = 100  # width of the card of a few lines, that goes in the middle of the screen
NARROWEST_MESSAGE = 64
SHORT = 60  # lines of a page that may be a card in the middle
LINES_PER_FRAME = 2000  # lines of a running program taken before drawing again
MAX_LINES = 50_000  # lines kept of its output
SIDE_STEP, TILT_STEP = 8, 4  # columns that a text goes to a side with a key, and with the wheel


def take(source, limit):
    """Up to `limit` things already waiting in a queue."""
    for _ in range(limit):
        try:
            yield source.get_nowait()
        except queue.Empty:
            return


class LogLine:
    """A line of the transcript. `one_row`: drawn in a single row, cut with dots and sliding under the mouse
    (lists such as the Git history); otherwise a long line continues in the next rows."""

    __slots__ = ("text", "one_row", "words")

    def __init__(self, text, one_row=False, words=False):
        self.text, self.one_row = text, one_row
        self.words = words  # a message of the menu: long lines break between words


class Transcript:
    """What the current action has said, and how much of it the user has already seen on screen."""

    def __init__(self):
        self.lines = []
        self.seen = 0

    def add(self, text="", one_row=False):
        for line in str(text).split("\n"):
            self.lines.append(LogLine(sanitize(line), one_row, words=True))

    def clear(self):
        self.lines, self.seen = [], 0

    def mark_seen(self):
        self.seen = len(self.lines)

    def unseen(self):
        return len(self.lines) > self.seen


# --------------------------------------------------------------------------- prompts


class Prompt:
    """The interactive part at the bottom of a console screen."""

    pinned = False  # True: under the card of the text, and not inside of it
    chooses = False  # there is something to go through with the arrows

    def rows(self, screen, columns):
        """(rows, zones, cursor): zones = {key: (row, from, to)} with rows counted from the first prompt row."""
        raise NotImplementedError

    def key(self, screen, key):
        pass

    def mouse(self, screen, mouse, target, row, column):
        pass


class PausePrompt(Prompt):
    """«Press Enter to go on», that can be clicked too: it lights up under the mouse."""

    def __init__(self, text):
        self.text, self.hover = text, False

    def rows(self, screen, columns):
        paint = style.lit_text if self.hover else style.gray
        lines = [paint(part) for part in wrap_words(self.text, columns)]
        return ["", *lines], {("continue", n): (n, 0, width(line)) for n, line in enumerate(lines, 1)}, None

    def key(self, screen, key):
        if key.name in ("enter", "esc"):
            screen.finish(None)

    def mouse(self, screen, mouse, target, row, column):
        self.hover = target is not None
        if self.hover and mouse.kind == "press":
            screen.finish(None)


class ChoicePrompt(Prompt):
    """Boxes to choose one option (Yes / No is a choice of two). `actions` = {index: function}: choosing that
    option runs the function, shows its message under the boxes and keeps the boxes open."""

    chooses = True

    def __init__(self, question, labels, initial=0, actions=None, shortcuts=None, esc=None):
        self.question, self.labels = question, list(labels)
        self.chosen, self.hover = initial, -1
        self.actions = actions or {}
        self.shortcuts = shortcuts or {}
        self.esc = esc
        self.message = ""

    def lit(self, screen):
        return self.hover if screen.mouse_mode else self.chosen

    def rows(self, screen, columns):
        rows = []
        if self.question:
            for part in self.question.split("\n"):
                rows += split_rows(part, columns)
        rows.append("")
        lit = self.lit(screen)
        step = screen.marquee.step_for(("box", lit)) if lit >= 0 else None
        boxes, places = buttons.draw(self.labels, lit, columns, step)
        zones = {("box", i): (len(rows) + row, start, end) for i, (row, start, end) in enumerate(places)}
        rows += boxes
        if self.message:
            rows.append(self.message)
        return rows, zones, None

    def pick(self, screen, index):
        if index in self.actions:
            self.message = self.actions[index]() or ""
            return
        screen.finish(index)

    def key(self, screen, key):
        if key.is_char() and key.char.lower() in self.shortcuts:
            screen.finish(self.shortcuts[key.char.lower()])
            return
        if key.name == "esc":
            screen.finish(self.esc)
        elif key.name in ("left", "right"):
            self.chosen = (self.chosen + (-1 if key.name == "left" else 1)) % len(self.labels)
        elif key.name == "enter":
            self.pick(screen, self.chosen)

    def mouse(self, screen, mouse, target, row, column):
        index = target[1] if isinstance(target, tuple) and target[0] == "box" else -1
        self.hover = index
        if index >= 0:
            self.chosen = index
            if mouse.kind == "press":
                self.pick(screen, index)


class ConfirmPrompt(ChoicePrompt):
    """A yes / no question. Starts on No; S and N answer at once; Esc is No."""

    def __init__(self, question):
        super().__init__(
            question,
            [t("common.yes"), t("common.no")],
            initial=1,
            shortcuts={t("common.yes_key"): 0, t("common.no_key"): 1},
            esc=1,
        )


class InputPrompt(Prompt):
    """A question answered by typing. An empty answer (or Esc) cancels."""

    def __init__(self, question, validate, value=""):
        above, _, last = question.rpartition("\n")
        self.above = above.split("\n") if above else []
        self.question = last.strip().removesuffix(":")
        self.validate = validate
        self.field = TextField(value)
        self.warning = ""
        self.typing = True  # a click on another place lets the box go, until something is typed

    def rows(self, screen, columns):
        rows = []
        for part in self.above:
            rows += split_rows(part, columns)
        if self.warning:
            rows += [style.red(p) for p in wrap_words(self.warning, columns)]
        rows += split_rows_by_words(self.question, columns)
        rows.append("")
        drawn, column = self.field.render(columns, focused=self.typing)
        zones = {"field": (len(rows), 1, columns - 1)}
        cursor = (len(rows), column) if self.typing else None
        rows.append(drawn)
        if self.field.message:
            rows.append(self.field.message)
        return rows, zones, cursor

    def submit(self, screen, text):
        text = text.strip()
        if not text:
            screen.finish(None)
            return
        try:
            screen.finish(self.validate(text))
        except ValueError as error:
            self.warning = str(error)
            self.field.set("")

    def key(self, screen, key):
        self.typing = True
        action = self.field.key(key)
        if action == "enter":
            self.submit(screen, self.field.text)
        elif action == "esc":
            self.submit(screen, "")

    def paste(self, text):
        self.typing = True
        self.field.paste(text)

    def mouse(self, screen, mouse, target, row, column):
        zone_start = screen.prompt_zone("field")
        if self.field.dragging and mouse.kind in ("drag", "release", "move"):
            self.field.mouse(mouse.kind, column - zone_start)
        elif mouse.kind == "press":
            self.typing = target == "field"
            if self.typing:
                self.field.mouse("press", column - zone_start, mouse.double)


class ButtonsPrompt(Prompt):
    """The row of buttons of the output view and of a running program, always under the page."""

    pinned = True

    def __init__(self, labels_function, on_press):
        self.labels_function, self.on_press = labels_function, on_press
        self.hover = -1

    def rows(self, screen, columns):
        step = screen.marquee.step_for(("box", self.hover)) if self.hover >= 0 else None
        lines, places, zones = buttons.footer(self.labels_function(), self.hover, columns, step)
        zones |= {("box", i): place for i, place in enumerate(places)}
        said = cut(screen.notice, columns)  # in the row that is always between the page and the buttons
        return [said, *lines], {key: (row + 1, start, end) for key, (row, start, end) in zones.items()}, None

    def mouse(self, screen, mouse, target, row, column):
        index = target[1] if isinstance(target, tuple) and target[0] == "box" else -1
        self.hover = index
        if index >= 0 and mouse.kind == "press":
            self.on_press(self.labels_function()[index], index)


# --------------------------------------------------------------------------- the screen


class ConsoleScreen(Screen):
    """Text that can be scrolled and selected, with a prompt at the bottom. A few lines with a question are a card in
    the middle of the screen, and so is a short page; a long one, or what a program writes, takes all of it.

    lines: list of LogLine (it keeps growing while `source` delivers output).
    header: where the user is (style.Head), and lines fixed at the top.
    start_at_top: show the beginning instead of the end.
    source: a queue of (text, complete) from a running program, ending with None.
    colorize: paints each line."""

    def __init__(
        self,
        lines,
        prompt,
        header=(),
        start_at_top=False,
        source=None,
        colorize=None,
        close_when_done=False,
        running_keys=None,
    ):
        super().__init__()
        self.lines = lines
        self.prompt = prompt
        self.crumbs = next((part for part in header if isinstance(part, style.Head)), None)
        self.header = [sanitize(part) for part in header if not isinstance(part, style.Head)]
        self.start_at_top = start_at_top
        self.source = source
        self.takes_all = source is not None  # what a program writes has the whole window from the beginning
        self.finished = source is None
        self.open_line = False
        self.colorize = colorize
        self.close_when_done = close_when_done
        self.running_keys = running_keys or {}
        self.selection = TextSelection()
        self.notice = ""
        self._layout = (0, 0, {})  # (first text line, first prompt line, prompt zones)
        self._left = self._wide = 0  # the first column of the text, and the width of its card
        self._aside, self._widest = 0, 0  # columns that the text went to the left, and its widest row
        self._forget_rows(None)

    @property
    def keys_help(self):
        return t("console.help_bar" if self.finished else "console.help_bar_running")

    def signature(self):
        return type(self).__name__, self.crumbs.crumbs if self.crumbs else ()

    # --- what the loop asks about the keyboard ---

    def typing(self):
        return isinstance(self.prompt, InputPrompt)

    def moves(self, key):
        return self.prompt.chooses and key.name in ("left", "right")

    def wakes(self, key):
        return self.prompt.chooses and self.prompt.lit(self) < 0 and key.name in ("left", "right", "enter")

    def lets_go(self):
        return self.prompt.chooses

    # --- output that keeps arriving ---

    def tick(self, now):
        changed = False
        if not self.finished:
            for item in take(self.source, LINES_PER_FRAME):
                changed = True
                if item is None:
                    self.finished = True
                    break
                text, complete = item
                line = LogLine(sanitize(text))
                if self.open_line and self.lines:
                    self.lines[-1] = line
                else:
                    self.lines.append(line)
                self.open_line = not complete
            if len(self.lines) > MAX_LINES:  # a program that never stops writing: the oldest lines go
                self._drop_lines(MAX_LINES // 5)
            if self.finished and self.close_when_done:
                self.finish(False)
                return True, None
        moved, wake = self.marquee.tick(now)
        if not self.finished:
            wake = min(wake, now + 0.1) if wake is not None else now + 0.1
        return changed or moved, wake

    # --- drawing ---

    def _forget_rows(self, columns):
        self._rows, self._continues, self._single = [], [], []
        self._widest = 0
        self._columns, self._done = columns, (0, 0)  # (lines already converted, rows they gave)
        self.selection.clear()  # other rows: an old selection would point at other text

    def _drop_lines(self, count):
        """Takes out the first lines, and the rows they gave."""
        del self.lines[:count]
        starts = (row for row, continues in enumerate(self._continues) if not continues)
        rows = next(islice(starts, count, None), len(self._rows))
        for kept in (self._rows, self._continues, self._single):
            del kept[:rows]
        self._done = max(0, self._done[0] - count), max(0, self._done[1] - rows)
        self.selection.clear()

    def _update_rows(self, columns):
        """Turns the lines into rows of the window. Each line is converted once; only the last one, while it is
        still being written, is done again."""
        if columns != self._columns or len(self.lines) < self._done[0]:
            self._forget_rows(columns)
        first, rows = self._done
        for kept in (self._rows, self._continues, self._single):
            del kept[rows:]
        for line in self.lines[first:]:
            self._done = first, len(self._rows)
            first += 1
            text = self.colorize(line.text) if self.colorize else line.text
            if line.one_row:
                parts = [text]
            else:
                parts = (split_rows_by_words if line.words else split_rows)(text, columns)
            self._rows += parts
            self._continues += [False] + [True] * (len(parts) - 1)
            self._single += [line.one_row] * len(parts)
            if line.one_row:
                self._widest = max(self._widest, width(text))
        if not self.open_line:
            self._done = first, len(self._rows)

    def _message_width(self, wide):
        """The width of the card of a message: what its longest line needs."""
        if self.takes_all or len(self.lines) > SHORT:
            return wide
        longest = max((width(text) for text in (*self.header, *(line.text for line in self.lines))), default=0)
        longest = max(longest, buttons.size(getattr(self.prompt, "labels", ())))
        widest = wide if self.prompt.pinned else min(wide, WIDEST_MESSAGE)
        return min(widest, max(NARROWEST_MESSAGE, longest + cards.EDGES + 2))

    def render(self, columns, rows):
        usable = max(10, columns - 1)
        frame = usable > 20 and rows > 7  # in a tiny window there is only room for the text
        wide = self._message_width(usable - 2) if frame else usable
        inner = wide - cards.EDGES - 2 if frame else wide
        left = (usable - wide) // 2
        self._left, self._wide = left + (3 if frame else 0), wide if frame else 0
        crumbs = [" " * left + self.crumbs.line(wide)] if self.crumbs and rows > 12 else []
        crumbs += [""] if crumbs and rows > 20 else []
        fixed = [row for part in self.header for row in split_rows(part, inner)][: max(0, rows - 8)]
        self._update_rows(inner)
        prompt_rows, prompt_zones, prompt_cursor = self.prompt.rows(self, inner)
        pinned = self.prompt.pinned
        if self.notice and not pinned:
            prompt_rows = [*prompt_rows, self.notice]
        air = [""] if frame and not self.takes_all else []
        body = [*air, *fixed]
        inside = len(air) + (0 if pinned else len(prompt_rows))
        height = len(body) + len(self._rows) + inside + 2 * frame
        room = rows - len(crumbs) - (len(prompt_rows) if pinned else 0)
        blank = max(0, room - height) if self.takes_all else 0
        top = max(0, (room - height) // 2) if not self.takes_all else 0
        start = [cards.top(wide)] if frame else []
        end = [cards.bottom(wide)] if frame else []

        def framed(lines):
            return [self._framed(line) for line in lines]

        header = [""] * top + crumbs + [" " * left + line for line in start] + framed(body)
        lines = [*header, *self._rows, *framed([""] * blank)]
        if pinned:
            footer = framed(air) + [" " * left + line for line in end] + [" " * self._left + row for row in prompt_rows]
            first_prompt = len(lines) + len(air) + len(end)
        else:
            footer = framed([*prompt_rows, *air]) + [" " * left + line for line in end]
            first_prompt = len(lines)
        lines += footer
        zones = {key: (first_prompt + r, a + self._left, b + self._left) for key, (r, a, b) in prompt_zones.items()}
        self._layout, self._footer = (len(header), first_prompt, prompt_zones), len(footer)
        cursor = (first_prompt + prompt_cursor[0], prompt_cursor[1] + self._left) if prompt_cursor else None
        self._aside = max(0, min(self._aside, self._widest - inner))
        under = len(lines) - (len(prompt_rows) if pinned else 0) - 1  # the last row of the card
        under -= max(0, len(lines) - rows)
        aside = Bar(under, self._left, inner, self._widest, inner, self._aside, self._slide_to, lying=True)
        result = Frame(
            lines,
            zones,
            cursor=cursor,
            header=len(header) if not top else 0,
            footer=len(footer),
            stick_to_end=not self.start_at_top,
            decorate=self._decorate,
            cuts={key: zone for key, zone in zones.items() if isinstance(key, tuple)},
            edge=left + wide - 1 if frame else None,
            bars=[aside] if frame else [],
            reading=self._reading(len(header)),
        )
        # A program that is running is stopped with its button, and not by going to another place.
        return result.with_way(self.crumbs, top, left, wide) if crumbs and self.finished else result

    def _reading(self, first):
        """The place of the text: only there can it be selected."""
        if not self._rows:
            return None
        return first, first + len(self._rows) - 1, self._left, self._left + (self._columns or 0)

    def _slide_to(self, column):
        self._aside = column
        self.marquee.stop()

    def on_tilt(self, step, mouse):
        self._slide_to(self._aside + TILT_STEP * step)

    def pull(self, x, y):
        if not self.selection.dragging:
            return 0
        first, rows = self._layout[0], self.session.rows() if self.session else 10**6
        return 1 if y <= first else -1 if y >= rows - self._footer else 0

    def cut_at(self, frame, line, column):
        row = self._row_at(line)
        if row is None:
            return super().cut_at(frame, line, column)
        still = self.selection.active() or self._aside
        return ("row", row) if self._single[row] and not still else None

    def _row_at(self, line):
        """Which row of the text is a line of the screen, or None."""
        row = line - self._layout[0] if line is not None else -1
        return row if 0 <= row < len(self._rows) else None

    def whole_link(self, address, line):
        """A long line goes on in the next rows, and so does its link."""
        row = self._row_at(line)
        if row is None:
            return address
        first = last = row
        while self._continues[first]:
            first -= 1
        while last + 1 < len(self._rows) and self._continues[last + 1]:
            last += 1
        text = "".join(map(strip_ansi, self._rows[first : last + 1]))
        return next((link for link in LINK.findall(text) if address in link), address)

    def _framed(self, line):
        """A row of the page, inside its card."""
        if not self._wide:
            return line
        return " " * (self._left - 3) + cards.inside(" " + line, self._wide)

    def _decorate(self, line, text):
        """A text row in view: with its selection, cut (or sliding) if it takes a single row, and in its card."""
        index = self._row_at(line)
        if index is None:
            return text
        span = self.selection.range_in_row(index, width(text))
        if span:
            text = highlight_range(text, *span, style.SELECTION if style.enabled() else style.INVERSE)
        if self._single[index]:
            if self._aside:
                return self._framed(window(text, self._aside, self._columns))
            selecting = self.selection.dragging or self.selection.active()
            text, _ = fit(text, self._columns, None if selecting else self.marquee.step_for(("row", index)))
        return self._framed(text)

    def prompt_zone(self, key):
        zone = self._layout[2].get(key)
        return zone[1] if zone else 0

    def leave(self):
        esc = self.running_keys.get("esc")
        if esc is not None:
            esc(self)
        else:
            self.prompt.key(self, Key("esc"))

    # --- keys ---

    def copy_selection(self):
        if self.selection.active():
            self.notice = clip.copy(self.selection.text(self._rows, self._continues))
        else:
            self.notice = style.yellow(t("console.nothing_selected"))

    def on_paste(self, text):
        if isinstance(self.prompt, InputPrompt):
            self.prompt.paste(text)

    def on_key(self, key):
        self.notice = ""
        spec = key.spec()
        if key.is_ctrl("c"):
            if self.selection.active():
                self.copy_selection()
                return
            if isinstance(self.prompt, InputPrompt):
                self.prompt.key(self, key)
                return
            if not self.finished or isinstance(self.prompt, (PausePrompt, ChoicePrompt)):
                raise KeyboardInterrupt
            self.copy_selection()
            return
        if key.is_ctrl("a") and not isinstance(self.prompt, InputPrompt):
            self.selection.select_all(self._rows)
            return
        if spec in self.running_keys:
            self.running_keys[spec](self)
            return
        if key.name in ("left", "right") and self.prompt.pinned:
            self._slide_to(self._aside + (SIDE_STEP if key.name == "right" else -SIDE_STEP))
            return
        self.prompt.key(self, key)

    # --- mouse ---

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        header, first_prompt, _ = self._layout
        target = hit(frame.zones, line, mouse.x)
        column = mouse.x - self._left  # from where the text starts
        if self.selection.dragging:
            if mouse.kind == "drag":
                self.selection.drag(self._clamped(line, column + self._aside, header))
                return
            self.selection.release()
        if line is not None and line >= first_prompt:
            self.prompt.mouse(self, mouse, target, line - first_prompt, column)
            return
        self.prompt.mouse(self, mouse, None, None, column)
        if mouse.kind == "press":
            self.notice = ""
            if inside(frame.reading, line, mouse.x):
                self.marquee.stop()
                self.selection.press((self._row_at(line), column + self._aside), self._rows, mouse.double)
            else:
                self.selection.clear()

    def _clamped(self, line, x, header):
        if not self._rows:
            return (0, 0)
        row = (line - header) if line is not None else len(self._rows) - 1
        return max(0, min(len(self._rows) - 1, row)), max(0, x)


class WaitScreen(ConsoleScreen):
    """While something with nothing to show is going on: what it is, a mark that turns, and a way out."""

    MARKS = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    waiting = True

    def signature(self):
        """It comes over the screen there was, for a moment."""

    def lets_go(self):
        return False

    def __init__(self, lines, text, is_done, header=()):
        super().__init__(lines, ChoicePrompt("", [t("common.cancel")]), header=header)
        self.text, self.is_done = text, is_done

    def render(self, columns, rows):
        mark = self.MARKS[int(self.now() * 10) % len(self.MARKS)]
        self.prompt.question = f"{style.cyan(mark)} {self.text}"
        return super().render(columns, rows)

    def tick(self, now):
        if self.is_done():
            self.finish()
            return True, None
        return False, now + 0.1
