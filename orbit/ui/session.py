"""The questions, pauses and lists that the rest of the menu uses. One object, two ways of showing them:
full screens with the mouse (a terminal backend), or plain text when the console cannot do that."""

import threading

from orbit.i18n import raw, t
from orbit.term.factory import colors_wanted, plain_text_has_colors
from orbit.ui import buttons, style
from orbit.ui.console import (
    ButtonsPrompt,
    ChoicePrompt,
    ConfirmPrompt,
    ConsoleScreen,
    InputPrompt,
    LogLine,
    PausePrompt,
    Transcript,
    WaitScreen,
)
from orbit.ui.dialogs import Button, Dialog
from orbit.ui.menu_screen import MenuScreen
from orbit.ui.render import Painter
from orbit.ui.screen import run
from orbit.ui.text import sanitize


class Session:
    patience = 0.12  # seconds that something can take before the screen says what is happening

    def __init__(self, terminal=None, input_function=input, output=print):
        self.terminal = terminal
        self.colors = colors_wanted() if terminal is not None else plain_text_has_colors()
        self.painter = Painter(terminal) if terminal else None
        self.transcript = Transcript()
        self.slides = False  # the sliding transition between menus (switched on by the app, per its settings)
        self._trail = []  # [(what tells a menu apart, the way to it, or () if nothing is inside of it)] up to here
        self._going_to = None  # the names of the place chosen at the top of a screen, until it is reached
        self.notice = ""  # how the last action ended, for the menu one goes back to
        self.place = ()  # the names of where the user is, for the top of the pages of text
        self._input = input_function
        self._print = output

    @property
    def full_screen(self):
        return self.terminal is not None

    def rows(self):
        """How tall the window is (a common height in plain text)."""
        return self.terminal.size()[1] if self.full_screen else 24

    def run(self, screen):
        """Shows a screen and returns its result. It slides in from the right if it is deeper than the last one, and
        from the left if it was already on the way here."""
        screen.session, slide = self, self._direction(screen)
        if self._going_to is not None and not self._arrived(screen):
            screen.leave()
            if screen.done:
                return screen.result
        self._going_to = None
        if (head := screen.head()) and self._trail:
            head.way = self._trail[-1][1] or self.way_of(head)
        return run(screen, self.terminal, self.painter, slide=slide if self.slides else 0)

    def run_home(self, screen):
        """The first screen (the list of projects): coming back to it slides in from the left."""
        home = screen.signature()
        self._trail = [(home, ()), *(step for step in self._trail if step[0] != home)]
        self._going_to = None
        return self.run(screen)

    def back_to(self, screen):
        """One that had others over it is the one that is seen again."""
        self._direction(screen)

    def _direction(self, screen):
        """1 for a screen not seen on the way here (deeper), -1 for one seen before (back), 0 for the same one drawn
        again after one of its actions, and for the ones that only come over another."""
        mark, marks = screen.signature(), [mark for mark, _ in self._trail]
        if mark is None:
            return 0
        if mark in marks:
            place = marks.index(mark)
            del self._trail[place + 1 :]
            return 0 if place == len(marks) - 1 else -1
        head = screen.head()
        self._trail.append((mark, self.way_of(head) if head and not getattr(screen, "asks", False) else ()))
        return 1 if marks else 0

    # --- the way at the top of the screens ---

    def way_of(self, head):
        """All the names of the way to a place, also the ones of the menus that it does not say: what is done from the
        Git menu is in the Git menu."""
        if len(head.crumbs) > 1:
            for mark, way in reversed(self._trail):
                if mark == head.crumbs and way:
                    return way
                if way and mark[: len(head.crumbs) - 1] == head.crumbs[:-1]:
                    return (*way, head.crumbs[-1])
        return head.crumbs

    def go_to(self, names):
        """Goes back to a place of the way: every screen in between closes by itself, as if one had gone back."""
        self._going_to = tuple(names)

    def _arrived(self, screen):
        """True if it is the menu one goes back to or, if that place was not a menu, the closest one before it."""
        head = screen.head()
        if head is None:
            return False
        way = self.way_of(head)
        return self._going_to[: len(way)] == way

    # --- what the actions say ---

    def say(self, text="", one_row=False):
        self.transcript.add(text, one_row)
        if not self.full_screen:
            self._print(text)

    def tell(self, text, warn=False):
        """How something ended, in the screen one goes back to: there is no need of another one only to say it. `warn`:
        it is not exactly what was asked."""
        text = style.yellow(text) if warn else style.green("✓ " + text)
        if self.full_screen:
            self.notice = text
        else:
            self.say(text)

    def take_notice(self):
        text, self.notice = self.notice, ""
        return text

    def clear(self):
        """Starts a clean page (the old screen-clearing)."""
        self.transcript.clear()
        if not self.full_screen and self.colors:
            self._print("\033[2J\033[H", end="")

    def _head(self):
        """Where one is, for the top of a page of text."""
        if not self.place:
            return []
        head = style.head(*self.place)
        head.way = self.way_of(head)
        return [head]

    def _console(self, prompt, lines=None, **options):
        screen = ConsoleScreen(
            self.transcript.lines if lines is None else lines, prompt, header=self._head(), **options
        )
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

    def ask(self, question, validate=lambda value: value, value=""):
        """A question answered by typing; repeats while the answer is not valid. Empty (or Esc) cancels and
        returns None."""
        if self.full_screen:
            return self._console(InputPrompt(question, validate, value))
        while True:
            answer = self._input(question).strip()
            if not answer:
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
        """Shows lines (already colored) from the top, with the wheel to scroll and a button to go back.
        `last`: nothing else follows in the action, so no pause is needed afterwards."""
        lines = [sanitize(line) for line in lines]
        if not lines and not header:
            return
        if self.full_screen:
            log = [LogLine(line, one_row=True) for line in lines]
            back = t("console.back_to_menu")
            screen = ConsoleScreen(
                log,
                ButtonsPrompt(lambda: [back], lambda label, index: screen.finish(True)),
                header=[*self._head(), *header],
                start_at_top=True,
            )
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

    def menu(self, entries, header=(), screen_class=MenuScreen, **options):
        """A menu. Returns the chosen key."""
        screen = screen_class(entries, header=header, **options)
        if self.full_screen:
            return self.show_menu(screen)
        for line in screen.plain_lines():
            self._print(line)
        valid = screen.plain_keys()
        self._print()
        while True:
            answer = self._input(t("common.choose_option")).strip()
            if answer in valid:
                return valid[answer]
            if answer:
                self._print(style.red(t("common.invalid_option")))

    def show_menu(self, screen):
        screen.notice = self.take_notice()
        return self.run(screen)

    def check(self, things, go, marked=None, header=()):
        """A list to mark several things. Returns the positions of the marked ones, or None."""
        from orbit.ui import checklist

        screen = checklist.Checklist(things, go, marked, header)
        return self.run(screen) if self.full_screen else checklist.plain(self, screen)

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
                index = self.choose(
                    "", [b.label for b in dialog.buttons], initial=min(dialog.enter_button, len(dialog.buttons) - 1)
                )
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

    def yes_no(self, title, lines, focus=1):
        """A yes / no question in the middle of the screen (Esc is No). `focus`: 0 if it can start on Yes."""
        key, _ = self.dialog(
            title,
            lines,
            [Button(t("common.yes"), "yes"), Button(t("common.no"), "no")],
            esc="no",
            initial_focus=focus,
            shortcuts={t("common.yes_key"): 0, t("common.no_key"): 1},
        )
        return key == "yes"

    def confirm_typing(self, title, lines, word):
        """A dangerous action confirmed by typing `word` (for example DELETE) on a screen of its own."""

        def validate(text):
            if text != word:
                raise ValueError(t("common.type_word_exactly", word=word))
            return text

        key, _ = self.dialog(
            title,
            lines,
            [Button(t("common.continue"), "yes", True), Button(t("common.cancel"), "no")],
            field=t("common.type_word", word=word),
            validate=validate,
            esc="no",
        )
        return key == "yes"

    def ask_text(self, title, placeholder, lines=(), value=""):
        """One line of text on a screen of its own. Returns it, or None if cancelled."""

        def validate(text):
            if not text:
                raise ValueError(t("common.type_something"))
            return text

        key, text = self.dialog(
            title,
            list(lines),
            [Button(t("common.accept"), "ok", True), Button(t("common.cancel"), "no")],
            field=placeholder,
            value=value,
            validate=validate,
            esc="no",
        )
        return text if key == "ok" else None

    def open_link(self, address):
        """A link was clicked: a page of the browser is not opened without asking."""
        from orbit import system

        if self.yes_no(t("common.open_link"), [address], focus=0):
            system.open_page(address)

    def help(self, keys=""):
        """Every key there is, the ones of the screen that is open first."""
        from orbit.ui.help_screen import HelpScreen

        self.run(HelpScreen(keys))

    # --- running programs ---

    def watch_process(self, process, header=(), colorize=None, close_when_done=False):
        """Shows the output of a running program. Its button stops it (T or Esc), and goes back when
        the program ends. Returns True if the user stopped it, False if it ended by itself.
        Its output stays in the transcript."""
        from orbit.ui import programs

        source = programs.read_output(process)
        if not self.full_screen:
            return self._plain_watch(source, header, colorize)
        stopped = []

        def stop_or_back(screen):
            if not screen.finished:
                stopped.append(True)
            screen.finish(bool(stopped))

        def labels():
            names = t("console.back_to_menu"), t("console.stop_process")
            return [buttons.steady(names[not screen.finished], *names)]

        for line in header:
            self.transcript.add(line)
        start = len(self.transcript.lines)
        screen = ConsoleScreen(
            self.transcript.lines,
            ButtonsPrompt(labels, lambda *_: stop_or_back(screen)),
            header=self._head(),
            source=source,
            colorize=colorize,
            close_when_done=close_when_done,
        )
        screen.running_keys = {
            "t": stop_or_back,
            "T": stop_or_back,
            "esc": stop_or_back,
            "enter": lambda s: s.finish(False) if s.finished else None,
        }
        try:
            self.run(screen)
        finally:
            source.closed = True
            if stopped:
                programs.stop(process)
            if colorize:  # what stays in the transcript is what was on screen
                for line in self.transcript.lines[start:]:
                    line.text = colorize(line.text)
        self.transcript.mark_seen()
        return bool(stopped)

    def _plain_watch(self, source, header, colorize):
        if header:
            self._print("\n".join(header) + "\n")
        while (item := source.get()) is not None:
            text, complete = item
            if complete:
                self._print(colorize(sanitize(text)) if colorize else sanitize(text))
        return False

    def lend_terminal(self, command, folder=None):
        """Runs a program that needs the whole terminal (vim, nano...) and takes it back when it ends."""
        import subprocess

        if self.full_screen:
            self.terminal.stop()
        try:
            subprocess.run(command, cwd=folder)
        finally:
            if self.full_screen:
                self.terminal.start()

    def wait_process(self, process, text):
        """Waits for a program that shows nothing by itself (Git talking to a server). Returns its (output, errors) as
        bytes, or None if the user did not want to wait: then it is stopped."""
        written = self.wait(text, process.communicate)
        if written is None:
            from orbit.ui import programs

            programs.stop(process)
        return written

    def wait(self, text, function, *args):
        """What a function that may take a while returns. The screen goes on meanwhile, saying `text`, with a button to
        give up: then it is None, and the function ends by itself."""
        ended, failed = [], []

        def work():
            try:
                ended.append(function(*args))
            except Exception as error:  # noqa: BLE001 - it is raised again where it was asked for
                failed.append(error)

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        worker.join(self.patience if self.full_screen else None)
        if worker.is_alive():
            self.run(WaitScreen(self.transcript.lines, text, lambda: not worker.is_alive(), header=self._head()))
        if failed:
            raise failed[0]
        return ended[0] if ended else None
