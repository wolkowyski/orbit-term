"""Questions and pauses: centered dialogs and the console screen with its prompts."""
from support import (UITestCase, char, ctrl, enter, esc, key, text, on_text, assert_on_screen, paste,
                     press, release, move)
from menu.ui.dialogs import Button
from menu.ui.text import strip_ansi


class DialogTests(UITestCase):
    def test_type_and_accept(self):
        ui = self.session(*text("abc"), enter())
        result = ui.dialog("T", ["hola"], [Button("Aceptar", "ok", True), Button("Cancelar", "no")],
                           field="Nombre", validate=lambda v: v.upper(), esc="no")
        self.assertEqual(result, ("ok", "ABC"))

    def test_validation_message_stays_until_next_key(self):
        def check(terminal):
            self.assertIn("Tiene que ser", terminal.screen.text())
            return []
        ui = self.session(char("1"), enter(), check, key("backspace"), *text("ok"), enter())

        def validate(value):
            if value[0].isdigit():
                raise ValueError("Tiene que ser un nombre.")
            return value
        self.assertEqual(ui.dialog("T", [], [Button("Ok", "ok", True)], field="x", validate=validate),
                         ("ok", "ok"))

    def test_click_button(self):
        ui = self.session(on_text("No"))
        self.assertFalse(ui.yes_no("Pregunta", ["¿Seguro?"]))
        ui = self.session(on_text("Sí"))
        self.assertTrue(ui.yes_no("Pregunta", ["¿Seguro?"]))

    def test_yes_no_letters_and_escape(self):
        self.assertTrue(self.session(char("s")).yes_no("T", ["?"]))
        self.assertFalse(self.session(esc()).yes_no("T", ["?"]))
        self.assertFalse(self.session(enter()).yes_no("T", ["?"]))  # starts on No

    def test_tab_moves_focus_between_box_and_buttons(self):
        ui = self.session(*text("x"), key("tab"), key("tab"), enter())
        result = ui.dialog("T", [], [Button("A", "a", True), Button("B", "b")], field="f")
        self.assertEqual(result, ("b", None))

    def test_confirm_typing(self):
        ui = self.session(*text("borrar"), enter(), assert_on_screen("tal cual"), ctrl("a"), *text("BORRAR"),
                          enter())
        self.assertTrue(ui.confirm_typing("Borrar", ["peligro"], "BORRAR"))

    def test_paste_into_box(self):
        ui = self.session(paste("C:\\Mis cosas\\x"), enter())
        self.assertEqual(ui.ask_text("Carpeta", "Ruta"), "C:\\Mis cosas\\x")

    def test_buttons_in_rows(self):
        ui = self.session(on_text("Atrás"))
        key_, _ = ui.dialog("Pykito Menu", ["¿Qué?"], [("Ambas", "ambas"), ("PySide6", "pyside6"),
                                                         ("PySide2", "pyside2"), ("Crear venv sin PySide", "ninguna"),
                                                         ("No crear venv", "no"), ("Atrás", "atras")],
                            rows=(3, 1, 2), esc="atras")
        self.assertEqual(key_, "atras")

    def test_ctrl_c_without_box_interrupts(self):
        ui = self.session(ctrl("c"))
        with self.assertRaises(KeyboardInterrupt):
            ui.yes_no("T", ["?"])


class ConsolePromptTests(UITestCase):
    def test_confirm_shows_what_was_said_above(self):
        ui = self.session(assert_on_screen("Commits que van a entrar"), char("s"))
        ui.say("Commits que van a entrar en 'main':")
        self.assertTrue(ui.confirm("¿Fusionar?"))

    def test_confirm_with_mouse_and_arrows(self):
        self.assertTrue(self.session(on_text("Sí", "click")).confirm("¿Seguro?"))
        self.assertTrue(self.session(key("left"), enter()).confirm("¿Seguro?"))
        self.assertFalse(self.session(esc()).confirm("¿Seguro?"))

    def test_ask_validates_and_repeats(self):
        def validate(value):
            if value not in ("1", "2"):
                raise ValueError("Escribe 1 o 2 (o Enter para cancelar la fusión).")
            return value
        ui = self.session(char("3"), enter(), assert_on_screen("Escribe 1 o 2"), char("2"), enter())
        self.assertEqual(ui.ask("¿qué versión? (1/2): ", validate), "2")

    def test_ask_empty_cancels(self):
        self.assertIsNone(self.session(enter()).ask("Nombre (vacío para cancelar): "))
        self.assertIsNone(self.session(esc()).ask("Nombre (vacío para cancelar): "))

    def test_ask_click_places_cursor_inside_text(self):
        ui = self.session(*text("abcd"), on_text("abcd", "press", offset=1), release(0, 0), char("X"), enter())
        self.assertEqual(ui.ask("Nombre: "), "aXbcd")

    def test_choose_with_actions_keeps_boxes_open(self):
        calls = []

        def copy():
            calls.append(1)
            return "Copiado al portapapeles."
        ui = self.session(on_text("Copiar"), assert_on_screen("Copiado al portapapeles."), on_text("Salir"))
        index = ui.choose("", ["Copiar la ruta de la carpeta", "Abrir la carpeta", "Salir"], initial=2,
                          actions={0: copy})
        self.assertEqual((index, calls), (2, [1]))

    def test_pause_by_enter_and_by_click(self):
        self.session(enter()).pause()
        ui = self.session(on_text("Presiona Enter"))
        ui.say("Listo.")
        ui.pause()
        self.assertFalse(ui.transcript.unseen())

    def test_pause_only_when_there_is_something_new(self):
        ui = self.session()
        ui.pause_if_unseen()  # nothing said: no pause, no events needed
        ui = self.session(enter())
        ui.say("Rama borrada.")
        ui.pause_if_unseen()
        self.assertFalse(ui.transcript.unseen())

    def test_view_and_back(self):
        ui = self.session(assert_on_screen("Estás en la rama"), on_text("Volver al menú"))
        ui.view(["* main  abc123 uno"], header=["Estás en la rama: main", ""])
        self.assertFalse(ui.transcript.unseen())
        self.assertIn("* main  abc123 uno", [strip_ansi(l.text) for l in ui.transcript.lines])

    def test_select_text_and_copy(self):
        ui = self.session(on_text("rama", "press"), move(0, 0), lambda t: [], enter())
        ui.say("En la rama main")
        # a press without drag selects nothing; then Enter continues
        ui.pause()

    def test_drag_selects_and_ctrl_c_copies(self):
        def drag(terminal):
            x, y = terminal.screen.find("main")
            from support import Mouse
            return [press(x, y), Mouse(x + 2, y, "drag"), Mouse(x + 4, y, "drag"), release(x + 4, y)]
        ui = self.session(drag, ctrl("c"), assert_on_screen("Copiado"), enter())
        ui.say("En la rama main.")
        ui.pause()
        self.assertEqual(self.clipboard.content, "main")
