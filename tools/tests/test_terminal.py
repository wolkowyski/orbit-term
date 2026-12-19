"""Terminal backends: what each system sends turned into the same keys and mouse events, and the terminal
left exactly as it was."""
import os
import unittest

from support import FakeTerminal, Key, Mouse, Paste
from menu.term.posix import InputParser, PosixTerminal, ENTER, LEAVE
from menu.term.windows import MouseTranslator, translate_key, wheel_direction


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


class PosixParsingTests(unittest.TestCase):
    def setUp(self):
        self.parser = InputParser()

    def test_keys(self):
        self.assertEqual(self.parser.feed("a\r\x7f\t"), [Key("char", "a"), Key("enter"), Key("backspace"),
                                                         Key("tab")])
        self.assertEqual(self.parser.feed("\033[A\033[1;2D\033[3~\033OP\033[Z"),
                         [Key("up"), Key("left", shift=True), Key("delete"), Key("f1"), Key("tab", shift=True)])
        self.assertEqual(self.parser.feed("\x03\x0b"), [Key("c", ctrl=True), Key("k", ctrl=True)])

    def test_mouse_sgr(self):
        events = self.parser.feed("\033[<0;10;5M\033[<32;12;5M\033[<0;12;5m\033[<35;1;1M\033[<64;1;1M\033[<65;1;1M")
        self.assertEqual(events, [Mouse(9, 4, "press"), Mouse(11, 4, "drag"), Mouse(11, 4, "release"),
                                  Mouse(0, 0, "move"), Mouse(0, 0, "wheel", wheel=1), Mouse(0, 0, "wheel", wheel=-1)])

    def test_escape_alone_and_split_codes(self):
        self.assertEqual(self.parser.feed("\033"), [])
        self.assertEqual(self.parser.flush(), [Key("esc")])
        self.assertEqual(self.parser.feed("\033["), [])
        self.assertEqual(self.parser.feed("B"), [Key("down")])

    def test_bracketed_paste(self):
        self.assertEqual(self.parser.feed("\033[200~C:\\Mis cosas\033[201~"), [Paste("C:\\Mis cosas")])


@unittest.skipIf(os.name == "nt", "needs a Unix pseudo-terminal")
class PosixTerminalRestoreTests(unittest.TestCase):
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


class SessionStartsOnceTests(unittest.TestCase):
    def test_app_starts_the_terminal_once_and_restores_it_even_after_ctrl_c(self):
        import shutil
        import tempfile
        from pathlib import Path
        from menu import app
        from menu.core import project, store
        data = Path(tempfile.mkdtemp(prefix="datos orbit "))      # its own project list, so it opens on the list
        self.addCleanup(shutil.rmtree, data, True)
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", os.environ["ORBIT_MENU_CONFIG"])
        self.addCleanup(setattr, project, "projects", [])
        os.environ["ORBIT_MENU_CONFIG"] = str(data / "proyectos.json")
        store.save([store.new_project("Demo", data)])
        terminal = FakeTerminal([lambda t: [Key("c", ctrl=True)]])
        app.main(terminal_factory=lambda: terminal)
        self.assertEqual(terminal.log, ["start", "stop"])
        self.assertFalse(terminal.started)
