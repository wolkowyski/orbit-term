"""The questions, pauses and lists that the rest of the menu uses. One object, two ways of showing them:
full screens with the mouse (a terminal backend), or plain text when the console cannot do that."""
import os
import queue
import sys
import threading

from menu.i18n import t, raw
from menu.ui import style
from menu.ui.console import (ButtonsPrompt, ChoicePrompt, ConfirmPrompt, ConsoleScreen, InputPrompt, LogLine,
                             PausePrompt, Transcript)
from menu.ui.dialogs import Button, Dialog
from menu.ui.menu_screen import MenuScreen
from menu.ui.render import Painter
from menu.ui.screen import run


class Session:
    def __init__(self, terminal=None, input_function=input, output=print):
        self.terminal = terminal
        self.interactive = terminal is not None or sys.stdout.isatty()
        self.painter = Painter(terminal) if terminal else None
        self.transcript = Transcript()
        self.slides = False   # the sliding transition between menus (switched on by the app, per its settings)
        self._trail = []      # the menus shown on the way here, to know if the next one goes deeper or back
        self._input = input_function
        self._print = output

    @property
    def full_screen(self):
        return self.terminal is not None

    def run(self, screen, slide=0):
        screen.session = self
        return run(screen, self.terminal, self.painter, slide=slide if self.slides else 0)

    def run_home(self, screen):
        """The first screen (the list of projects): coming back to it slides in from the left."""
        slide = -1 if self._trail else 0
        self._trail = []
        return self.run(screen, slide=slide)

    def _direction(self, screen):
        """1 for a menu not seen on the way here (deeper), -1 for one seen before (back), 0 for the same menu
        drawn again after one of its actions."""
        mark = screen.signature()
        if self._trail and self._trail[-1] == mark:
            return 0
        if mark in self._trail:
            del self._trail[self._trail.index(mark) + 1:]
            return -1
        self._trail.append(mark)
        return 1

    # --- what the actions say ---

    def say(self, text="", one_row=False):
        self.transcript.add(text, one_row)
        if not self.full_screen:
            self._print(text)

    def clear(self):
        """Starts a clean page (the old screen-clearing)."""
        self.transcript.clear()
        if not self.full_screen and os.environ.get("TERM") != "dumb" and getattr(self, "_clear_plain", True):
            if hasattr(os, "isatty") and os.isatty(1):
                os.system("cls" if os.name == "nt" else "clear")

    def _console(self, prompt, lines=None, **options):
        screen = ConsoleScreen(self.transcript.lines if lines is None else lines, prompt, **options)
        result = self.run(screen)
        self.transcript.mark_seen()
        return result

    def pause(self, text=None):
        """Waits for Enter (or a click on the text). Nothing typed is shown."""
        text = text or t("common.press_enter_menu")
        if self.full_screen:
            self._console(PausePrompt(text))
            return
        self._input(style.gray(f"\n{text}"))
        self.transcript.mark_seen()

    def pause_if_unseen(self, text=None):
        """The pause after an action, only when there is something new to read."""
        if self.transcript.unseen():
            self.pause(text)

    def confirm(self, question):
        """A yes / no question. Esc (or anything else in plain text) means No."""
        if self.full_screen:
            return self._console(ConfirmPrompt(question)) == 0
        answer = self._input(f"{question} {t('common.yes_no_plain')}").strip().lower()
        self.transcript.mark_seen()
        return answer in [a.lower() for a in raw("common.yes_answers")]

    def ask(self, question, validate=lambda value: value, repeat_on_empty=False, value=""):
        """A question answered by typing; repeats while the answer is not valid. Empty (or Esc) cancels and
        returns None, unless `repeat_on_empty`."""
        if self.full_screen:
            return self._console(InputPrompt(question, validate, repeat_on_empty, value))
        while True:
            answer = self._input(question).strip()
            if not answer:
                if repeat_on_empty:
                    continue
                return None
            try:
                return validate(answer)
            except ValueError as error:
                self._print(style.red(str(error)))

    def choose(self, question, labels, initial=0, actions=None):
        """Boxes to choose one option. Returns its index, or None if nothing was chosen (Esc)."""
        actions = actions or {}
        if self.full_screen:
            return self._console(ChoicePrompt(question, labels, initial, actions))
        if question:
            self._print(question)
        for number, label in enumerate(labels, 1):
            self._print(f"  {style.yellow(str(number))}. {label}")
        while True:
            answer = self._input(t("common.choose_number_plain")).strip()
            if not answer:
                return None
            if answer.isdigit() and 1 <= int(answer) <= len(labels):
                index = int(answer) - 1
                if index not in actions:
                    return index
                message = actions[index]()
                if message:
                    self._print(message)

    def view(self, lines, header=(), last=True):
        """Shows lines (already colored) from the top, with the wheel to scroll and «Volver al menú» to close.
        `last`: nothing else follows in the action, so no pause is needed afterwards."""
        lines = list(lines)
        if not lines and not header:
            return
        if self.full_screen:
            log = [LogLine(line, one_row=True) for line in lines]
            back = t("console.back_to_menu")
            screen = ConsoleScreen(log, ButtonsPrompt(lambda: [back], lambda label, index: screen.finish(True)),
                                   header=header, start_at_top=True)
            screen.running_keys = {"enter": lambda s: s.finish(True), "esc": lambda s: s.finish(True)}
            self.run(screen)
            for line in [*header, *lines]:
                self.transcript.add(line, one_row=True)
        else:
            for line in [*header, *lines]:
                self._print(line)
                self.transcript.add(line)
        if last:
            self.transcript.mark_seen()

    def menu(self, entries, header=(), shortcuts=None, esc=None, search=True, screen_class=MenuScreen, **options):
        """A menu of buttons. Returns the chosen key."""
        screen = screen_class(entries, header=header, shortcuts=shortcuts, esc=esc, search=search, **options)
        if self.full_screen:
            return self.run(screen, slide=self._direction(screen))
        for line in screen.plain_lines():
            self._print(line)
        valid = screen.plain_keys()
        self._print()
        while True:
            answer = self._input(t("common.choose_option")).strip()
            if answer in valid:
                return answer
            if answer:
                self._print(style.red(t("common.invalid_option")))

    def dialog(self, title, lines, buttons, **options):
        """A question in the middle of the screen. Returns (key of the button, value typed or None)."""
        dialog = Dialog(title, lines, buttons, **options)
        if self.full_screen:
            return self.run(dialog)
        return self._plain_dialog(dialog)

    def _plain_dialog(self, dialog):
        self.clear()
        if dialog.title:
            self._print(style.title(dialog.title))
            self._print()
        for text, kind in dialog.lines:
            self._print(style.styled(kind, text))
        self._print()
        while True:
            if len(dialog.buttons) == 1:
                index = 0
            else:
                index = self.choose("", [b.label for b in dialog.buttons],
                                    initial=min(dialog.enter_button, len(dialog.buttons) - 1))
                if index is None:
                    if dialog.esc is not None:
                        return dialog.esc, None
                    continue
            if dialog.field is not None and dialog.buttons[index].validates:
                current = dialog.field.text
                suggested = f" [{current}]" if current else ""
                typed = self._input(f"{dialog.field.placeholder}{suggested}: ").strip()
                dialog.field.set(typed or current)
            dialog.activate(index)
            if dialog.done:
                return dialog.result
            self._print(style.red(dialog.warning))
            dialog.warning = ""

    def yes_no(self, title, lines):
        """A yes / no question in the middle of the screen (Esc is No)."""
        key, _ = self.dialog(title, lines, [Button(t("common.yes"), "yes"), Button(t("common.no"), "no")],
                             esc="no", initial_focus=1, shortcuts={t("common.yes_key"): 0, t("common.no_key"): 1})
        return key == "yes"

    def confirm_typing(self, title, lines, word):
        """A dangerous action confirmed by typing `word` (for example BORRAR) on a screen of its own."""
        def validate(text):
            if text != word:
                raise ValueError(t("common.type_word_exactly", word=word))
            return text
        key, _ = self.dialog(title, lines, [Button(t("common.continue"), "yes", True),
                                            Button(t("common.cancel"), "no")],
                             field=t("common.type_word", word=word), validate=validate, esc="no")
        return key == "yes"

    def ask_text(self, title, placeholder, lines=(), value=""):
        """One line of text on a screen of its own. Returns it, or None if cancelled."""
        def validate(text):
            if not text:
                raise ValueError(t("common.type_something"))
            return text
        key, text = self.dialog(title, list(lines), [Button(t("common.accept"), "ok", True),
                                                     Button(t("common.cancel"), "no")],
                                field=placeholder, value=value, validate=validate, esc="no")
        return text if key == "ok" else None

    def help(self, extra_lines=None):
        """The keys that work everywhere."""
        lines = [(line, "normal") for line in raw("help.keys")]
        if extra_lines:
            lines = [*extra_lines, "", *lines]
        self.dialog(t("help.title"), lines, [Button(t("common.back"), "back")], esc="back")

    # --- running programs ---

    def watch_process(self, process, header=(), hidden=(), colorize=None, close_when_done=False):
        """Shows the output of a running program. The buttons are «Terminar proceso» (T or Esc), which becomes
        «Volver al menú» when the program ends, and «Mostrar/Ocultar mensajes ocultos» (M) when `hidden` has
        texts. Returns True if the user closed it with the button, False if the program ended by itself.
        Its output stays in the transcript."""
        source = queue.Queue()
        threading.Thread(target=read_output, args=(process, source), daemon=True).start()
        if not self.full_screen:
            return self._plain_watch(source, header, hidden, colorize)
        closed = []

        def labels():
            names = []
            if hidden:
                names.append(t("console.hide_hidden") if screen.show_hidden else t("console.show_hidden"))
            names.append(t("console.back_to_menu") if screen.finished else t("console.stop_process"))
            return names

        def stop_or_back(s):
            if not s.finished:
                closed.append(True)
            s.finish(bool(closed))

        def toggle(s):
            if hidden:
                s.show_hidden = not s.show_hidden

        def press(label, index):
            if label in (t("console.back_to_menu"), t("console.stop_process")):
                stop_or_back(screen)
            else:
                toggle(screen)

        start = len(self.transcript.lines)
        for line in header:
            self.transcript.add(line)
        screen = ConsoleScreen(self.transcript.lines, ButtonsPrompt(labels, press), header=(),
                               source=source, hidden=hidden, colorize=colorize, close_when_done=close_when_done)
        screen.running_keys = {
            "t": stop_or_back, "T": stop_or_back, "esc": stop_or_back,
            "m": toggle, "M": toggle,
            "enter": lambda s: s.finish(False) if s.finished else None,
        }
        try:
            self.run(screen)
        finally:
            if closed and process.poll() is None:
                stop_process(process)
            if not screen.show_hidden and hidden:  # what stays in the transcript is what was on screen
                kept = []
                for line in self.transcript.lines[start:]:
                    text = screen.visible_text(line.text)
                    if text is not None:
                        kept.append(LogLine(screen.paint(text) if colorize else text, line.one_row))
                self.transcript.lines[start:] = kept
            elif colorize:
                for line in self.transcript.lines[start:]:
                    line.text = screen.paint(line.text)
        self.transcript.mark_seen()
        return bool(closed)

    def _plain_watch(self, source, header, hidden, colorize):
        if header:
            self._print("\n".join(header) + "\n")
        while (item := source.get()) is not None:
            text, complete = item
            if not complete:
                continue
            for hidden_text in hidden:
                text = text.replace(hidden_text, "")
            if hidden and not text.strip():
                continue
            self._print(colorize(text) if colorize else text)
        return False


def read_output(process, target):
    """Reads a program's output line by line into `target` as (text, complete). A text without a line break
    (progress dots) stays open and is updated. Always ends with None, even if reading fails."""
    try:
        reader = getattr(process, "read_chunk", None)
        if reader is not None:
            buffer = ""
            while (chunk := reader()) is not None:
                buffer += chunk.replace("\r", "")
                *complete, buffer = buffer.split("\n")
                for line in complete:
                    target.put((line, True))
                if buffer:
                    target.put((buffer, False))
            if buffer:
                target.put((buffer, True))
        else:
            for line in iter(process.stdout.readline, b""):
                target.put((line.decode("utf-8", "replace").rstrip("\r\n"), True))
    finally:
        target.put(None)


def stop_process(process):
    """Closes a program; if it does not answer, forces it."""
    import subprocess
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
