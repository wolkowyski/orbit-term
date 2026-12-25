"""The list of projects: projects on the left, the other options and the «remove» button on the right."""
from pathlib import Path

from menu import ui
from menu.i18n import t
from menu.term.events import key_spec
from menu.ui import style
from menu.ui.marquee import fit
from menu.ui.screen import Frame, Screen, hit
from menu.ui.text import clip, cut, pad, width

OPTIONS = [("new", "list.add_project"), ("tools", "list.tools"), ("app_settings", "list.app_settings"),
           ("exit", "list.exit")]
GAP = 6  # spaces between the two columns


class ProjectListScreen(Screen):
    """Finishes with the chosen project (a dictionary), ("remove", project), "new", "tools", "app_settings" or "exit"."""
    marquee_delay = 0.3  # the folder of a project starts sliding after the mouse rests 300 ms on it

    def __init__(self, projects):
        super().__init__()
        self.projects = projects
        self.removing = False
        self.typed, self.warning = "", ""
        self.left = [("p", i) for i in range(len(projects))]
        self.right = [("o", j) for j in range(len(OPTIONS))] + ["remove"]
        self.column, self.row = ("left" if self.left else "right"), 0
        self.mouse_mode, self.hover = False, None
        self.session = None
        self.info_cut = False
        self.missing = {i for i, p in enumerate(projects) if not Path(p["carpeta"]).is_dir()}

    # --- selection ---

    def _list(self, column=None):
        return self.left if (column or self.column) == "left" else self.right

    def focus(self):
        return self._list()[self.row]

    def lit(self):
        return self.hover if self.mouse_mode else self.focus()

    def _focus_on(self, key):
        for column in ("left", "right"):
            if key in self._list(column):
                self.column, self.row = column, self._list(column).index(key)

    def number(self, key):
        if key == "remove":
            return None
        kind, i = key
        return i + 1 if kind == "p" else len(self.projects) + i + 1

    def key_of_number(self, number):
        return next((k for k in self.left + self.right if self.number(k) == number), None)

    def activate(self, key):
        if key == "remove":
            self.removing = not self.removing
            return
        kind, i = key
        if kind == "p":
            self.finish(("remove", self.projects[i]) if self.removing else self.projects[i])
        else:
            self.finish(OPTIONS[i][0])

    # --- keys and mouse ---

    def on_key(self, key):
        if key.is_ctrl("c"):
            raise KeyboardInterrupt
        if key_spec(key) == "f1" or (key.is_char() and key.char == "?" and not self.typed):
            if self.session:
                self.session.help()
            return
        self.warning = ""
        self.mouse_mode = False
        if key.name in ("up", "down"):
            self.row = (self.row + (-1 if key.name == "up" else 1)) % len(self._list())
            self.typed = ""
        elif key.name in ("left", "right"):
            other = "right" if self.column == "left" else "left"
            if self._list(other):
                self.column, self.row = other, min(self.row, len(self._list(other)) - 1)
            self.typed = ""
        elif key.name == "enter":
            if not self.typed:
                self.activate(self.focus())
                return
            target = self.key_of_number(int(self.typed))
            self.typed = ""
            if target is None or target == "remove":
                self.warning = t("common.invalid_option")
                return
            self.activate(target)
        elif key.name == "backspace":
            self.typed = self.typed[:-1]
        elif key.name == "esc":
            self.removing, self.typed = False, ""
        elif key.is_char() and key.char.isdigit() and len(self.typed) < 3:
            self.typed += key.char

    def on_mouse(self, mouse, line, frame):
        if mouse.kind == "wheel":
            return
        self.mouse_mode = True
        self.hover = hit(frame.zones, line, mouse.x)
        project = self.hover if isinstance(self.hover, tuple) and self.hover[0] == "p" else None
        self.marquee.point(project if self.info_cut or project else None, self.now())
        if self.hover is None:
            return
        self._focus_on(self.hover)
        self.typed = ""
        if mouse.kind == "press":
            self.activate(self.hover)

    # --- drawing ---

    def _cell(self, key, cell_width):
        kind, i = key
        label = self.projects[i]["nombre"] if kind == "p" else t(OPTIONS[i][1])
        number = f"{self.number(key)}."
        plain = f"{number} {label}"
        if width(plain) > cell_width - 1:
            plain = cut(plain, cell_width - 1).replace("\033[0m", "")
            label = plain[len(number) + 1:]
        if self.lit() == key:
            if style.enabled():
                return style.HIGHLIGHT + pad(" " + plain, cell_width) + style.RESET
            return pad(">" + plain, cell_width)
        danger = kind == "p" and (self.removing or i in self.missing)
        body = style.red(label) if danger else label
        return " " + style.yellow(number) + " " + body + " " * max(0, cell_width - 1 - width(plain))

    def _remove_box(self):
        label = t("common.cancel") if self.removing else t("list.remove_project")
        return style.box(label, self.lit() == "remove"), width(label) + 4

    def render(self, columns, rows):
        usable, margin = max(20, columns - 1), 2
        limit = usable - 2 * margin
        box, box_width = self._remove_box()
        title_left, title_right = t("list.your_projects"), t("list.options")
        title_left, title_right = f"-- {title_left} --", f"-- {title_right} --"
        bar_left = min(max([width(f"{i}. {p['nombre']}") for i, p in enumerate(self.projects, 1)], default=0) + 2,
                       limit)
        bar_right = min(max(width(f"{len(self.projects) + i}. {t(label)}") for i, (_, label) in
                            enumerate(OPTIONS, 1)) + 2, limit)
        col_left = min(max(bar_left, width(title_left)), limit)
        col_right = min(max(bar_right, width(title_right), box_width), limit)
        side_by_side = col_left + GAP + col_right <= limit
        content = col_left + GAP + col_right if side_by_side else max(col_left, col_right)
        start = max(margin, (usable - content) // 2)

        def centered(text, over):
            return " " * max(0, (over - width(text)) // 2) + text

        lines = [" " * start + centered(style.title(t("common.menu_name")), content)]
        if self.removing:
            lines.append(centered(style.yellow(cut(t("list.remove_mode"), usable)), usable))
        else:
            lines.append("")
        lines.append("")
        zones = {}

        def block(title, keys, bar, column_width, extra=None):
            rows_ = [(centered(style.cyan(title), column_width), None, 0, 0)]
            indent = (column_width - bar) // 2
            rows_ += [(" " * indent + self._cell(k, bar), k, bar, indent) for k in keys if k != "remove"]
            if extra:
                extra_indent = (column_width - extra[1]) // 2
                rows_ += [("", None, 0, 0), (" " * extra_indent + extra[0], "remove", extra[1], extra_indent)]
            return rows_

        left = block(title_left, self.left, bar_left, col_left)
        right = block(title_right, self.right, bar_right, col_right, extra=(box, box_width))
        if side_by_side:
            for r in range(max(len(left), len(right))):
                text_l, key_l, width_l, indent_l = left[r] if r < len(left) else ("", None, 0, 0)
                text_r, key_r, width_r, indent_r = right[r] if r < len(right) else ("", None, 0, 0)
                row = len(lines)
                lines.append(" " * start + text_l + " " * (col_left - width(text_l)) + " " * GAP + text_r)
                if key_l is not None:
                    zones[key_l] = (row, start + indent_l, start + indent_l + width_l)
                if key_r is not None:
                    begin = start + col_left + GAP + indent_r
                    zones[key_r] = (row, begin, begin + width_r)
        else:  # a narrow window: the options go under the projects
            for k, (rows_, column_width) in enumerate(((left, col_left), (right, col_right))):
                if k:
                    lines.append("")
                begin = start + (content - column_width) // 2
                for text, key, zone_width, indent in rows_:
                    if key is not None:
                        zones[key] = (len(lines), begin + indent, begin + indent + zone_width)
                    lines.append(" " * begin + text)
        lit = self.lit()
        if self.warning:
            info = style.red(self.warning)
        elif lit is not None and lit != "remove" and lit[0] == "p":
            folder = self.projects[lit[1]]["carpeta"]
            info = style.gray(t("list.folder", path=folder)) + ("" if lit[1] not in self.missing else
                                                                 style.red(t("list.missing")))
        else:
            info = ""
        room = usable - start
        self.info_cut = bool(info) and not self.warning and width(info) > room
        step = self.marquee.step_for(lit) if self.info_cut and self.mouse_mode else None
        info_line = fit(info, room, step)[0] if info else ""
        footer_start = len(lines)
        lines += ["", " " * start + info_line if info else "", " " * start + t("common.choose_option") + self.typed]
        help_text = t("list.help_bar_removing" if self.removing else "list.help_bar")
        left_help = max(0, min(start, usable - width(help_text)))
        lines.append(" " * left_help + style.gray(clip(help_text, usable - left_help)))
        cursor = (len(lines) - 2, start + width(t("common.choose_option") + self.typed))
        top = 0
        if len(lines) < rows:
            top = (rows - len(lines)) // 2
            lines = [""] * top + lines
            zones = {k: (r + top, a, b) for k, (r, a, b) in zones.items()}
            cursor = (cursor[0] + top, cursor[1])
        focus = zones[self.focus()][0] if self.focus() in zones else None
        return Frame(lines, zones, cursor=cursor, focus=focus, footer=len(lines) - footer_start - top)


def plain_project_list(screen):
    """The same list without the mouse: the number is typed; «q» switches to removing a project."""
    frame = screen.render(100, 0)
    for line in frame.lines[:-3]:
        ui.current()._print(line)
    while True:
        answer = ui.current()._input(t("list.plain_question")).strip().lower()
        if answer == "q":
            number = ui.current()._input(t("list.plain_remove_question")).strip()
            if number.isdigit() and 1 <= int(number) <= len(screen.projects):
                return ("remove", screen.projects[int(number) - 1])
            continue
        if answer.isdigit():
            key = screen.key_of_number(int(answer))
            if key is not None and key != "remove":
                screen.activate(key)
                if screen.done:
                    return screen.result
        ui.current()._print(style.red(t("common.invalid_option")))
