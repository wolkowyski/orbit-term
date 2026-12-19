"""The console screen: what an action wrote, with a question or a pause at the bottom.

Everything an action says goes to a transcript. Questions (yes/no, choose one, type a value), pauses, the
output view and the output of a running program are all this same screen: the text above can be scrolled
with the wheel and selected with the mouse (Ctrl+C copies), and the part at the bottom is always drawn by the
menu itself, so it can always be clicked, whatever happened above."""
import queue
import re
from dataclasses import dataclass

from menu.i18n import t
from menu.term.events import key_spec
from menu.ui import buttons, clip, style
from menu.ui.marquee import fit
from menu.ui.screen import Frame, Screen, hit
from menu.ui.selection import TextSelection
from menu.ui.text import width, split_rows, split_rows_by_words, sanitize, highlight_range, wrap_words
from menu.ui.textfield import TextField


@dataclass
class LogLine:
    """A line of the transcript. `one_row`: drawn in a single row, cut with dots and sliding under the mouse
    (lists such as the Git history); otherwise a long line continues in the next rows."""
    text: str
    one_row: bool = False
    words: bool = False   # a message of the menu: long lines break between words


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
    pinned = False  # True: drawn on the last rows of the window, not right after the text

    def rows(self, screen, columns):
        """(rows, zones, cursor): zones = {key: (row, from, to)} with rows counted from the first prompt row."""
        raise NotImplementedError

    def key(self, screen, key):
        pass

    def mouse(self, screen, mouse, target, row, column):
        pass


class PausePrompt(Prompt):
    def __init__(self, text):
        self.text = text

    def rows(self, screen, columns):
        line = style.gray(self.text)
        return ["", line], {"continue": (1, 0, width(self.text))}, None

    def key(self, screen, key):
        if key.name in ("enter", "esc"):
            screen.finish(None)

    def mouse(self, screen, mouse, target, row, column):
        if target == "continue" and mouse.kind == "press":
            screen.finish(None)


class ChoicePrompt(Prompt):
    """Boxes to choose one option (Yes / No is a choice of two). `actions` = {index: function}: choosing that
    option runs the function, shows its message under the boxes and keeps the boxes open."""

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
        rows.append(buttons.row(self.labels, lit, columns, step))
        zones = {("box", i): (len(rows) - 1, start, end)
                 for i, (start, end, _) in enumerate(buttons.layout(self.labels, columns))}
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
        super().__init__(question, [t("common.yes"), t("common.no")], initial=1,
                         shortcuts={t("common.yes_key"): 0, t("common.no_key"): 1}, esc=1)


class InputPrompt(Prompt):
    """A question answered by typing. An empty answer (or Esc) cancels, unless `repeat_on_empty`."""

    def __init__(self, question, validate, repeat_on_empty=False, value=""):
        above, _, last = question.rpartition("\n")
        self.above = above.split("\n") if above else []
        self.question = last
        self.validate = validate
        self.repeat_on_empty = repeat_on_empty
        self.field = TextField(value)
        self.warning = ""

    def rows(self, screen, columns):
        rows = []
        for part in self.above:
            rows += split_rows(part, columns)
        if self.warning:
            rows += [style.red(p) for p in wrap_words(self.warning, columns)]
        room = max(8, columns - width(self.question))
        drawn, cursor = self.field.render(room, boxed=False)
        zones = {"field": (len(rows), width(self.question), width(self.question) + room)}
        rows.append(self.question + drawn)
        cursor = (len(rows) - 1, width(self.question) + cursor)
        if self.field.message:
            rows.append(self.field.message)
        return rows, zones, cursor

    def submit(self, screen, text):
        text = text.strip()
        if not text:
            if not self.repeat_on_empty:
                screen.finish(None)
            return
        try:
            screen.finish(self.validate(text))
        except ValueError as error:
            self.warning = str(error)
            self.field.set("")

    def key(self, screen, key):
        action = self.field.key(key)
        if action == "enter":
            self.submit(screen, self.field.text)
        elif action == "esc":
            self.submit(screen, "")

    def paste(self, text):
        self.field.paste(text)

    def mouse(self, screen, mouse, target, row, column):
        zone_start = screen.prompt_zone("field")
        if self.field.dragging and mouse.kind in ("drag", "release", "move"):
            self.field.mouse(mouse.kind, column - zone_start)
        elif target == "field" and mouse.kind == "press":
            self.field.mouse("press", column - zone_start, mouse.double)


class ButtonsPrompt(Prompt):
    """The row of buttons of the output view and of a running program, always on the last row."""
    pinned = True

    def __init__(self, labels_function, on_press):
        self.labels_function, self.on_press = labels_function, on_press
        self.hover = -1

    def rows(self, screen, columns):
        labels = self.labels_function()
        step = screen.marquee.step_for(("box", self.hover)) if self.hover >= 0 else None
        line = buttons.row(labels, self.hover, columns, step)
        if screen.notice and width(line) + 3 + width(screen.notice) <= columns:
            line += "   " + screen.notice
        zones = {("box", i): (0, start, end) for i, (start, end, _) in enumerate(buttons.layout(labels, columns))}
        return [line], zones, None

    def mouse(self, screen, mouse, target, row, column):
        index = target[1] if isinstance(target, tuple) and target[0] == "box" else -1
        self.hover = index
        if index >= 0 and mouse.kind == "press":
            self.on_press(self.labels_function()[index], index)


# --------------------------------------------------------------------------- the screen

class ConsoleScreen(Screen):
    """Text that can be scrolled and selected, with a prompt at the bottom.

    lines: list of LogLine (it keeps growing while `source` delivers output).
    header: lines fixed at the top.  start_at_top: show the beginning instead of the end.
    source: a queue of (text, complete) from a running program, ending with None.
    hidden: texts that are hidden until the user asks to see them.  colorize: paints each line."""

    def __init__(self, lines, prompt, header=(), start_at_top=False, source=None, hidden=(), colorize=None,
                 close_when_done=False, running_keys=None):
        super().__init__()
        self.lines = lines
        self.prompt = prompt
        self.header = [sanitize(h) for h in header]
        self.start_at_top = start_at_top
        self.source = source
        self.finished = source is None
        self.open_line = False
        self.hidden = tuple(hidden or ())
        self.show_hidden = False
        self.colorize = colorize
        self.close_when_done = close_when_done
        self.running_keys = running_keys or {}
        self.selection = TextSelection()
        self.notice = ""
        self.mouse_mode = False
        self._rows, self._continues, self._single = [], [], []
        self._layout = (0, 0, {})  # (first text line, first prompt line, prompt zones)
        self._row_state = None
        self._hover_row = None

    # --- output that keeps arriving ---

    def visible_text(self, text):
        if not self.hidden:
            return text
        cleaned = text
        for item in self.hidden:
            cleaned = cleaned.replace(item, "")
        if cleaned == text:
            return text
        return cleaned if cleaned.strip() else None

    def paint(self, text):
        if not self.colorize:
            return text
        if self.show_hidden and self.hidden:
            parts = re.split("(" + "|".join(re.escape(h) for h in self.hidden) + ")", text)
            return "".join(style.gray(p) if p in self.hidden else self.colorize(p) for p in parts)
        return self.colorize(text)

    def tick(self, now):
        changed = False
        if self.source is not None and not self.finished:
            while True:
                try:
                    item = self.source.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    self.finished = True
                    changed = True
                    break
                text, complete = item
                line = LogLine(sanitize(text))
                if self.open_line and self.lines:
                    self.lines[-1] = line
                else:
                    self.lines.append(line)
                self.open_line = not complete
                changed = True
            if self.finished and self.close_when_done:
                self.finish(False)
                return True, None
        moved, wake = self.marquee.tick(now)
        if not self.finished:
            wake = min(wake, now + 0.1) if wake is not None else now + 0.1
        return changed or moved, wake

    # --- drawing ---

    def _text_rows(self, columns):
        rows, continues, single = [], [], []
        for line in self.lines:
            text = line.text if self.show_hidden else self.visible_text(line.text)
            if text is None:
                continue
            painted = self.paint(text)
            if line.one_row:
                rows.append(painted)
                continues.append(False)
                single.append(True)
            else:
                parts = (split_rows_by_words if line.words else split_rows)(painted, columns)
                rows += parts
                continues += [False] + [True] * (len(parts) - 1)
                single += [False] * len(parts)
        return rows, continues, single

    def render(self, columns, rows):
        usable = max(10, columns - 1)
        header = [r for h in self.header for r in split_rows(h, usable)][:max(0, rows - 2)]
        text_rows, self._continues, self._single = self._text_rows(usable)
        state = (usable, self.show_hidden)
        if state != self._row_state:  # other rows: an old selection would point at other text
            self._row_state = state
            self.selection.clear()
        self._rows = text_rows
        prompt_rows, prompt_zones, prompt_cursor = self.prompt.rows(self, usable)
        if self.notice and not isinstance(self.prompt, ButtonsPrompt):
            prompt_rows = prompt_rows + [self.notice]
        lines = list(header)
        for index, row in enumerate(text_rows):
            span = self.selection.range_in_row(index, width(row))
            if span:
                row = highlight_range(row, span[0], span[1], style.SELECTION if style.enabled() else style.INVERSE)
            if self._is_one_row(index):
                step = None if (self.selection.dragging or self.selection.active()) else \
                    self.marquee.step_for(("row", index))
                row, _ = fit(row, usable, step)
            lines.append(row)
        if self.prompt.pinned:
            lines += [""] * max(0, rows - len(lines) - len(prompt_rows))
        first_prompt = len(lines)
        zones = {key: (first_prompt + r, a, b) for key, (r, a, b) in prompt_zones.items()}
        lines += prompt_rows
        self._layout = (len(header), first_prompt, prompt_zones)
        cursor = (first_prompt + prompt_cursor[0], prompt_cursor[1]) if prompt_cursor else None
        stick = not self.start_at_top
        return Frame(lines, zones, cursor=cursor, header=len(header), footer=len(prompt_rows), stick_to_end=stick)

    def _is_one_row(self, index):
        return 0 <= index < len(self._single) and self._single[index]

    def prompt_zone(self, key):
        zone = self._layout[2].get(key)
        return zone[1] if zone else 0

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
        self.mouse_mode = False
        self.notice = ""
        spec = key_spec(key)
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
        self.prompt.key(self, key)

    # --- mouse ---

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            self.marquee.stop()
            return
        self.mouse_mode = True
        header, first_prompt, _ = self._layout
        target = hit(frame.zones, line, mouse.x)
        text_row = line - header if line is not None and header <= line < header + len(self._rows) else None
        if self.selection.dragging:
            if mouse.kind == "drag":
                self.selection.drag(self._clamped(line, mouse.x, header))
                return
            self.selection.release()
        if line is not None and line >= first_prompt:
            self.marquee.point(("box", target[1]) if isinstance(target, tuple) else None, self.now())
            self.prompt.mouse(self, mouse, target, line - first_prompt, mouse.x)
            return
        self.prompt.mouse(self, mouse, None, None, mouse.x)
        if text_row is not None and self._is_one_row(text_row) and not self.selection.active():
            self.marquee.point(("row", text_row), self.now())
        else:
            self.marquee.point(None, self.now())
        if mouse.kind == "press":
            self.notice = ""
            if text_row is not None:
                self.marquee.stop()
                self.selection.press((text_row, max(0, mouse.x)), self._rows, mouse.double)
            else:
                self.selection.clear()

    def _clamped(self, line, x, header):
        if not self._rows:
            return (0, 0)
        row = (line - header) if line is not None else len(self._rows) - 1
        return max(0, min(len(self._rows) - 1, row)), max(0, x)
