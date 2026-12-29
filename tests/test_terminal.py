"""Terminal backends: what each system sends turned into the same keys and mouse events, and the terminal
left exactly as it was."""

import os
import unittest
from unittest import mock

from support import FakeTerminal, Key, Mouse, Paste, ProgramTestCase, Resize

from orbit import app
from orbit.term import factory, windows
from orbit.term.events import Colors
from orbit.term.posix import ENTER, LEAVE, InputParser, PosixTerminal
from orbit.term.windows import KeyTranslator, MouseTranslator, colors_of_table, translate_key, wheel_direction


class SizeTests(unittest.TestCase):
    def test_a_terminal_that_does_not_know_its_size_gets_the_usual_one(self):
        nothing = os.terminal_size((0, 0))
        with mock.patch("os.get_terminal_size", return_value=nothing), mock.patch.dict(os.environ, clear=True):
            self.assertEqual(PosixTerminal.size(mock.Mock()), (80, 24))


class WindowsTranslationTests(unittest.TestCase):
    def test_special_keys_and_modifiers(self):
        self.assertEqual(translate_key(0x26, "\x00", 0), Key("up"))
        self.assertEqual(translate_key(0x25, "\x00", 0x0010), Key("left", shift=True))
        self.assertEqual(translate_key(0x0D, "\r", 0), Key("enter"))
        self.assertEqual(translate_key(0x70, "\x00", 0), Key("f1"))

    def test_characters_and_ctrl_letters(self):
        self.assertEqual(translate_key(0x41, "á", 0), Key("char", "á"))
        self.assertEqual(translate_key(0x43, "\x03", 0x0008), Key("c", ctrl=True))
        self.assertEqual(translate_key(0x56, "\x00", 0x0008), Key("v", ctrl=True))
        self.assertEqual(translate_key(0x4B, "\x0b", 0x0008), Key("k", ctrl=True))
        self.assertIsNone(translate_key(0x10, "\x00", 0x0010))  # Shift alone

    def test_altgr_characters_stay_characters(self):
        self.assertEqual(translate_key(0x32, "@", 0x0008 | 0x0001), Key("char", "@"))

    def test_mouse_press_drag_release_move(self):
        mouse = MouseTranslator()
        self.assertEqual(mouse.translate(3, 4, 1, 0), Mouse(3, 4, "press"))
        self.assertEqual(mouse.translate(5, 4, 1, 0x0001), Mouse(5, 4, "drag"))
        self.assertEqual(mouse.translate(5, 4, 0, 0), Mouse(5, 4, "release"))
        self.assertEqual(mouse.translate(6, 4, 0, 0x0001), Mouse(6, 4, "move"))
        self.assertEqual(mouse.translate(6, 4, 1, 0x0002), Mouse(6, 4, "press", double=True))

    def test_wheel(self):
        mouse = MouseTranslator()
        up = 120 << 16
        down = (0x10000 - 120) << 16
        self.assertEqual(wheel_direction(up), 1)
        self.assertEqual(mouse.translate(0, 0, down, 0x0004), Mouse(0, 0, "wheel", wheel=-1))
        self.assertEqual(mouse.translate(0, 0, up, 0x0008), Mouse(0, 0, "tilt", wheel=-1))  # to the right
        self.assertEqual(mouse.translate(0, 0, down, 0x0004, 0x0010), Mouse(0, 0, "tilt", wheel=-1))  # with Shift


class ColorAnswersTests(unittest.TestCase):
    """What a terminal says when it is asked for its colors comes among the keys and must never look like typed text."""

    ANSWER = (
        "\033]10;rgb:e9e9/dddd/bfbf\033\\\033]11;rgb:12/10/0e\007\033]4;14;rgba:8f8f/d8d8/cccc/ffff\033\\\033[?62;4c"
    )
    COLORS = Colors("#E9DDBF", "#12100E", {14: "#8FD8CC"})

    def test_all_at_once_with_a_key_after_it(self):
        self.assertEqual(InputParser().feed(self.ANSWER + "a"), [self.COLORS, Key("char", "a")])

    def test_in_pieces_and_with_waits_in_the_middle(self):
        for size in (1, 3, 7):
            parser, events = InputParser(), []
            for start in range(0, len(self.ANSWER), size):
                events += parser.feed(self.ANSWER[start : start + size])
                if size > 1 and parser.buffer.startswith("\033]"):
                    events += parser.flush()  # it is not the Esc key, however long the rest takes
            self.assertEqual(events, [self.COLORS])

    def test_a_terminal_that_only_says_what_it_is(self):
        self.assertEqual(InputParser().feed("\033[?6cb"), [Key("char", "b")])

    def test_on_windows_it_comes_letter_by_letter(self):
        translator = KeyTranslator()
        events = [translator.translate(down, 0, char, 0) for char in self.ANSWER for down in (True, False)]
        self.assertEqual([event for event in events if event is not None], [self.COLORS])
        self.assertEqual(translator.translate(True, 0x41, "a", 0), Key("char", "a"))
        self.assertEqual(translator.translate(True, 0x1B, "\x1b", 0), Key("esc"))

    def test_the_table_of_the_classic_console(self):
        table = [0x0C0C0C, 0xDA3700, 0x0EA113, 0xDD963A, 0x1F0FC5, *[0] * 10, 0xF2F2F2]
        colors = colors_of_table(table, 0x0F)
        self.assertEqual((colors.letters, colors.back), ("#F2F2F2", "#0C0C0C"))
        self.assertEqual((colors.palette[1], colors.palette[4]), ("#C50F1F", "#0037DA"))


class PosixParsingTests(unittest.TestCase):
    def setUp(self):
        self.parser = InputParser()

    def test_keys(self):
        self.assertEqual(self.parser.feed("a\r\x7f\t"), [Key("char", "a"), Key("enter"), Key("backspace"), Key("tab")])
        self.assertEqual(
            self.parser.feed("\033[A\033[1;2D\033[3~\033OP\033[Z"),
            [Key("up"), Key("left", shift=True), Key("delete"), Key("f1"), Key("tab", shift=True)],
        )
        self.assertEqual(self.parser.feed("\x03\x0b"), [Key("c", ctrl=True), Key("k", ctrl=True)])

    def test_the_keys_that_move_and_erase_by_words(self):
        self.assertEqual(
            self.parser.feed("\033[1;5D\033[1;6C\033[3;5~\x08\x17\033\x7f\033b"),
            [
                Key("left", ctrl=True),
                Key("right", ctrl=True, shift=True),
                Key("delete", ctrl=True),
                Key("backspace", ctrl=True),
                Key("w", ctrl=True),
                Key("backspace", alt=True),
                Key("char", "b", alt=True),
            ],
        )
        other = InputParser(erase="\x08")  # a terminal whose Backspace is the other sign
        self.assertEqual(other.feed("\x08\x7f"), [Key("backspace"), Key("backspace", ctrl=True)])

    def test_mouse_sgr(self):
        events = self.parser.feed("\033[<0;10;5M\033[<32;12;5M\033[<0;12;5m\033[<35;1;1M\033[<64;1;1M\033[<65;1;1M")
        self.assertEqual(
            events,
            [
                Mouse(9, 4, "press"),
                Mouse(11, 4, "drag"),
                Mouse(11, 4, "release"),
                Mouse(0, 0, "move"),
                Mouse(0, 0, "wheel", wheel=1),
                Mouse(0, 0, "wheel", wheel=-1),
            ],
        )

    def test_when_the_mouse_leaves(self):
        self.assertEqual(self.parser.feed("\033[O\033[I"), [Mouse(-1, -1, "leave")])

    def test_kitty_says_the_places_in_pixels(self):
        """Its letters are 9 × 20 here. Moving inside of one says nothing, and there are places before the first one."""
        self.parser.cell = 9.0, 20.0
        events = self.parser.feed("\033[<35;10;25M\033[<35;12;26M\033[<0;12;26M\033[<35;-4;45M\033[<291;0;0M")
        self.assertEqual(
            events, [Mouse(1, 1, "move"), Mouse(1, 1, "press"), Mouse(0, 2, "move"), Mouse(-1, -1, "leave")]
        )
        self.assertEqual(self.parser.feed("\033[<35;-"), [])
        self.assertEqual(self.parser.feed("4;45M"), [Mouse(0, 2, "move")])

    def test_the_wheel_to_a_side(self):
        """Old: to the left went up, and to the right went down."""
        events = self.parser.feed("\033[<66;1;1M\033[<67;1;1M\033[<69;1;1M")
        self.assertEqual([(e.kind, e.wheel) for e in events], [("tilt", 1), ("tilt", -1), ("tilt", -1)])

    def test_escape_alone_and_split_codes(self):
        self.assertEqual(self.parser.feed("\033"), [])
        self.assertEqual(self.parser.flush(), [Key("esc")])
        self.assertEqual(self.parser.feed("\033["), [])
        self.assertEqual(self.parser.feed("B"), [Key("down")])

    def test_bracketed_paste(self):
        self.assertEqual(self.parser.feed("\x1b[200~C:\\My things\x1b[201~"), [Paste("C:\\My things")])


@unittest.skipIf(os.name == "nt", "needs a Unix pseudo-terminal")
class PosixTerminalRestoreTests(unittest.TestCase):
    def test_the_edge_of_the_window_and_the_cursor_get_the_colors_of_the_theme(self):
        """Old: around the letters there was a strip with the background of the terminal, and its cursor."""
        import io
        import pty

        master, slave = pty.openpty()
        output = io.StringIO()
        with mock.patch.dict(os.environ, {"TERM": "xterm-kitty", "KITTY_WINDOW_ID": "1"}):
            terminal = PosixTerminal(input_fd=slave, output=output)
        terminal.start()
        for _ in range(2):
            terminal.dress("#1B1B1D", "#D6D6D6")
        terminal.stop()
        os.close(master)
        os.close(slave)
        said = output.getvalue()
        self.assertEqual((said.count("\033]11;#1B1B1D\033\\"), said.count("\033]12;#D6D6D6\033\\")), (1, 1))
        self.assertLess(said.index("\033]12;#D6D6D6"), said.index("\033]112\033\\"))
        self.assertIn("\033]111\033\\", said)

    def test_start_and_stop_leave_the_terminal_as_it_was(self):
        import io
        import pty
        import termios

        master, slave = pty.openpty()
        try:
            before = termios.tcgetattr(slave)
            output = io.StringIO()
            terminal = PosixTerminal(input_fd=slave, output=output)
            terminal.start()
            self.assertNotEqual(termios.tcgetattr(slave)[3], before[3])
            os.write(master, b"\033[<0;3;2M")
            self.assertEqual(terminal.read(1), Mouse(2, 1, "press"))
            terminal.stop()
            self.assertEqual(termios.tcgetattr(slave), before)
            self.assertTrue(output.getvalue().startswith(ENTER))
            self.assertTrue(output.getvalue().endswith(LEAVE))
        finally:
            os.close(master)
            os.close(slave)

    def test_a_new_window_size_is_known_at_once(self):
        """Old: Python goes on waiting after the signal, so the screen was not drawn again until the next key."""
        import io
        import pty
        import signal
        import threading
        import time

        master, slave = pty.openpty()
        terminal = PosixTerminal(input_fd=slave, output=io.StringIO())
        terminal.start()
        try:
            threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGWINCH)).start()
            began = time.monotonic()
            self.assertEqual(type(terminal.read(5)), Resize)
            self.assertLess(time.monotonic() - began, 2)
        finally:
            terminal.stop()
            os.close(master)
            os.close(slave)


@unittest.skipUnless(os.name == "nt", "the console of Windows")
class WindowsMouseTests(unittest.TestCase):
    def test_the_mouse_that_goes_away_without_a_word(self):
        """The console does not say it: the pointer is far from where it was the last time that it said something."""
        console = mock.Mock(seen_at=(100, 100))
        for now, far in (((120, 110), False), ((100, 400), True), (None, False)):
            console._pointer.return_value = now
            self.assertEqual(windows.WindowsConsole._is_far(console), far)
        console._k32.WaitForSingleObject.return_value = 1  # nothing arrived
        console.mouse.down, console._is_far.return_value = False, True
        self.assertEqual(windows.WindowsConsole.read(console, 5), Mouse(-1, -1, "leave"))


class WindowsKeysTests(unittest.TestCase):
    def test_an_emoji_comes_in_two_halves(self):
        """Old: each half was typed by itself, and drawing it closed the program."""
        keys = KeyTranslator()
        self.assertIsNone(keys.translate(True, 0, "\ud83d", 0))
        self.assertEqual(keys.translate(True, 0, "\ude42", 0), Key("char", "🙂"))
        self.assertIsNone(keys.translate(True, 0, "\ude42", 0))  # half of one alone means nothing

    def test_what_is_typed_with_alt_and_numbers_comes_when_alt_is_released(self):
        """Old: it was lost, and with it the letters of a pasted text that the keyboard does not have."""
        keys = KeyTranslator()
        self.assertEqual(keys.translate(False, 0x12, "ñ", 0), Key("char", "ñ"))
        self.assertIsNone(keys.translate(False, 0x41, "a", 0))
        self.assertIsNone(keys.translate(False, 0x12, "\x00", 0))


class WhichTerminalTests(unittest.TestCase):
    def open(self, **environment):
        tty = mock.Mock(isatty=lambda: True)
        made = "orbit.term.windows.WindowsConsole" if os.name == "nt" else "orbit.term.posix.PosixTerminal"
        with (
            mock.patch.dict(os.environ, {"TERM": "xterm", "ORBIT_PLAIN": "", **environment}),
            mock.patch("sys.stdin", tty),
            mock.patch("sys.stdout", tty),
            mock.patch(made, lambda: "full screen"),
        ):
            return factory.open_terminal()

    def test_a_terminal_without_escape_codes_gets_plain_text(self):
        self.assertEqual(self.open(), "full screen")
        self.assertIsNone(self.open(TERM="dumb"))
        self.assertIsNone(self.open(ORBIT_PLAIN="1"))

    @unittest.skipUnless(os.name == "nt", "the old Windows console")
    def test_the_old_windows_console_is_recognized(self):
        """Old: with the legacy console the screen filled with codes like «←[1;96m»."""
        old = mock.patch.object(windows.WindowsConsole, "_set_output", lambda self, mode: False)
        with old, self.assertRaises((windows.TerminalUnavailable, OSError)):
            windows.WindowsConsole()


class RestoreTests(ProgramTestCase):
    def test_the_terminal_starts_once_and_is_restored_even_after_ctrl_c(self):
        self.add_project()
        self.run_program(Key("c", ctrl=True))
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_and_after_an_error(self):
        terminal = FakeTerminal([lambda _: 1 / 0])
        with self.assertRaises(ZeroDivisionError):
            app.main(terminal_factory=lambda: terminal)
        self.assertEqual(terminal.log, ["start", "stop"])


if __name__ == "__main__":
    unittest.main()
