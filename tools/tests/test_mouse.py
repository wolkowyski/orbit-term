"""The mouse: hover lights a button, a click chooses, dragging selects text, a double click picks a word."""
from support import (UITestCase, Mouse, press, release, click, on_text, assert_on_screen, ctrl, enter,
                     char)
from menu.ui.menu_screen import item, section
from menu.ui.selection import ClickTracker


class MenuMouseTests(UITestCase):
    def entries(self):
        return [section("Ramas"), item("13", "Ver ramas"), item("14", "Crear rama nueva"), item("0", "Volver")]

    def test_click_chooses_the_button_under_the_mouse(self):
        ui = self.session(on_text("Crear rama"))
        self.assertEqual(ui.menu(self.entries()), "14")

    def test_hover_lights_only_what_is_under_the_mouse(self):
        lit = []

        def look(terminal):
            lit.append([line for line in terminal.screen.lines() if ">" in line])
            return [enter()]
        ui = self.session(on_text("Crear rama", "move"), look)
        self.assertEqual(ui.menu(self.entries()), "14")  # Enter picks what the mouse marked
        self.assertTrue(lit[0] and "Crear rama" in lit[0][0])

    def test_click_outside_any_button_does_nothing(self):
        ui = self.session(click(0, 0), enter())
        self.assertEqual(ui.menu(self.entries()), "13")

    def test_long_label_slides_while_the_mouse_rests_on_it(self):
        from menu.ui.menu_screen import MenuScreen
        from menu.ui.screen import hit
        long_label = "Recuperar commits borrados (plazo limitado) y algo mas de texto"
        screen = MenuScreen([item("1", long_label), item("2", "Otro"), item("0", "Volver")])
        frame = screen.render(40, 20)
        row = frame.zones["2"][0]
        self.assertIn("...", frame.lines[frame.zones["1"][0]])  # cut with dots while nobody looks at it
        line, start, _ = frame.zones["1"]
        screen.clock = lambda: 0.0
        screen.on_mouse(Mouse(start + 3, line, "move"), line, frame)
        first = screen.render(40, 20).lines[line]
        for step in range(1, 12):
            screen.marquee.tick(step * 0.2)
        later = screen.render(40, 20).lines[line]
        self.assertNotEqual(first, later)
        self.assertIn("limitado", later)
        self.assertEqual(hit(frame.zones, row, frame.zones["2"][1]), "2")


class ClickTrackerTests(UITestCase):
    def test_double_click_by_time_or_by_flag(self):
        tracker = ClickTracker()
        self.assertFalse(tracker.press((1, 1), now=0.0))
        self.assertTrue(tracker.press((1, 1), now=0.2))
        self.assertFalse(tracker.press((1, 1), now=5.0))
        self.assertFalse(tracker.press((2, 1), now=5.1))
        self.assertTrue(tracker.press((9, 9), double=True))


class TextSelectionTests(UITestCase):
    def test_double_click_selects_a_word_and_copies_it(self):
        def double(terminal):
            x, y = terminal.screen.find("feature")
            return [press(x + 1, y), release(x + 1, y), press(x + 1, y, double=True), release(x + 1, y)]
        ui = self.session(double, ctrl("c"), enter())
        ui.say("Rama nueva: feature lista")
        ui.pause()
        self.assertEqual(self.clipboard.content, "feature")

    def test_select_all_and_copy_long_line_without_breaks(self):
        ui = self.session(ctrl("a"), ctrl("c"), enter(), columns=30)
        ui.say("una línea muy larga que ocupa varias filas de la ventana")
        ui.say("segunda")
        ui.pause()
        self.assertEqual(self.clipboard.content,
                         "una línea muy larga que ocupa varias filas de la ventana\nsegunda")

    def test_selection_follows_the_mouse_outside_the_text(self):
        def drag(terminal):
            x, y = terminal.screen.find("alfa")
            return [press(x, y), Mouse(x + 50, y + 5, "drag"), release(x + 50, y + 5)]
        ui = self.session(drag, ctrl("c"), enter())
        ui.say("alfa")
        ui.say("beta")
        ui.pause()
        self.assertEqual(self.clipboard.content, "alfa\nbeta")

    def test_nothing_selected_message(self):
        ui = self.session(ctrl("c"), assert_on_screen("Nada seleccionado"), on_text("Volver al menú"))
        ui.view(["uno", "dos"])


class FieldMouseTests(UITestCase):
    def test_drag_inside_dialog_box_selects(self):
        from menu.ui.dialogs import Button

        def drag(terminal):
            x, y = terminal.screen.find("hola mundo")
            return [press(x, y), Mouse(x + 4, y, "drag"), release(x + 4, y)]
        ui = self.session(drag, char("X"), enter())
        result = ui.dialog("T", [], [Button("Ok", "ok", True)], field="f", value="hola mundo")
        self.assertEqual(result, ("ok", "X mundo"))
