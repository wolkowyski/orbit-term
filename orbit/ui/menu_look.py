"""How a menu is laid out in a window of any size.

Each section of the menu is a card, as tall as its options. The ways of placing them go from the most comfortable to the
most compact: one under the other, side by side, with the options in two columns, and without frames. The first one in
which everything is in view is used, so an option is only out of sight in a really small window. A menu can ask for its
cards side by side first, or for one at a time, with a row of tabs. Under the cards go what is known of the project, the
buttons (going back), the box to search and what the marked option is for.

The menu does not jump while one uses it: the room for what can unfold, for the tallest tab and for the longest
explanation is always kept."""

from copy import copy

from orbit.core import preferences
from orbit.i18n import t
from orbit.ui import buttons, cards, logo, style
from orbit.ui.screen import Frame
from orbit.ui.searchbox import FRAMED
from orbit.ui.text import cut, pad, split_rows_by_words, strip_ansi, width

WIDEST = 116
NARROWEST = 64  # a menu with short names is not wider than it needs, but not narrower than this
LOGO_FROM = 8  # rows left over from which the logo goes over the menu
BESIDE = 3  # spaces between the name of an option and what is said beside it
SIDE = 12  # columns for what is said beside them when the cards go side by side: the rest slides
SIDE_ALONE = 46  # and when there is one card: a menu is not wider only for a long path
# What goes under the options, from the most comfortable: (the box to search has its frame, there are rows in between)
UNDER = ((True, True), (False, True), (False, False))
ROOMY = 24  # rows of a window from which nothing loses its frame nor its air: a long list has a bar
SAVE, CANCEL = "@save", "@cancel"  # the buttons under a value that is being typed in its row
NO_FIT, SMALLER, WHOLE = range(3)  # how a menu fits in a window
# (columns of cards, columns of options in each card, with frames)
WAYS = ((1, 1, True), (2, 1, True), (3, 1, True), (1, 2, True), (1, 1, False), (2, 1, False), (1, 2, False))
BESIDE_FIRST = ((3, 1, True), (2, 1, True), (1, 1, True), (3, 1, False), (2, 1, False), (1, 1, False), (1, 2, False))


def block_of(columns, widest=WIDEST):
    """(first column, width) of what a screen draws, in a window of `columns`."""
    usable = max(12, columns - 1)
    wide = min(usable - 2, widest) if usable > 24 else usable
    return (usable - wide) // 2, wide


class Group:
    """The options of a section, and the room that each of their parts needs. `digits`: of their numbers, or 0."""

    def __init__(self, title, entries, digits, values=False):
        self.title, self.entries, self.values = title, entries, values
        self.lead = digits + 3 if digits else 1  # a space, the number and two more
        self.label = max((width(self.name_of(e)) for e in entries), default=0)
        self.extra = max((width(e.extra) for e in entries), default=0)

    def name_of(self, entry, shown=None, alone=False):
        """«■ Name», or «Name:» if what is beside it is its value. `alone`: there is no room for what is beside it."""
        name = f"{entry.sign} {shown or entry.full}" if entry.sign else shown or entry.full
        return f"{name}:" if self.values and entry.extra and not alone else name

    def rows(self, across=1):
        return -(-len(self.entries) // across)

    def needs(self, extras):
        """Its width, with up to `extras` columns for what is said beside the options."""
        side = BESIDE + min(self.extra, extras) if extras and self.extra else 0
        return max(cards.EDGES + self.lead + self.label + side, width(self.title or "") + 7)


def groups_of(entries, digits, values=False):
    """The sections of a menu, in order. What goes under them (going back) is not part of any."""
    found = [(None, [])]
    for entry in entries:
        if entry.title:
            found.append((entry.label, []))
        elif not entry.foot:
            found[-1][1].append(entry)
    return [Group(name, options, digits, values) for name, options in found if options or name]


def shared(groups, columns, frame):
    """The groups in `columns` columns, in order, so that the tallest column is as short as possible."""
    tall = [group.rows() + (2 if frame else 1) for group in groups]

    def best(first, left):
        if left == 1:
            return sum(tall[first:]), [groups[first:]]
        found = None
        for end in range(first + 1, len(groups) - left + 2):
            rest, columns_after = best(end, left - 1)
            height = max(sum(tall[first:end]), rest)
            if found is None or height < found[0]:
                found = height, [groups[first:end], *columns_after]
        return found

    return best(0, columns)[1]


class MenuLook:
    def __init__(self, menu, columns, rows):
        self.menu, self.columns, self.rows = menu, columns, rows
        shown = [e for e in menu.entries if not e.hidden]
        self.digits = max((len(e.number) for e in shown), default=0)
        self.groups = groups_of(menu.shown_entries(), self.digits, menu.values)
        self.foot = [e for e in shown if e.foot]
        self.ways = BESIDE_FIRST if menu.beside else WAYS
        if rows >= ROOMY:
            self.ways = [way for way in self.ways if way[2]]
        self.tallest_tab = 0
        self.left, self.wide = block_of(columns)
        self.boards = [part for part in menu.header if hasattr(part, "variants")]
        if not self.boards and not menu.beside:
            groups = groups_of(shown, self.digits, menu.values) if menu.tabs else self.groups
            self.tallest_tab = max(group.rows() for group in groups) if menu.tabs and groups else 0
            needs = max(
                *(group.needs(SIDE_ALONE) + 4 for group in groups),
                *(width(strip_ansi(line)) for line in self._texts()),
                *(-(-width(entry.about) // 2) + 8 for entry in shown),  # it has two rows
                buttons.size(menu.tab_names),
                buttons.size([entry.label for entry in self.foot]),
                NARROWEST,
            )
            self.left, self.wide = block_of(columns, min(WIDEST, needs))
        self.lit, self.aimed = menu.lit(), menu.aimed()
        for board in self.boards:
            board.lit, board.step_for = self.lit == "@unfold", menu.marquee.step_for
        self.zones, self.cuts, self.edit_cursor, self.cursor = {}, {}, None, None
        self.lost = False  # nothing has what was typed

    def _texts(self):
        return [""] + [part for part in self.menu.header if isinstance(part, str)]

    # --- the whole screen ---

    def frame(self):
        menu = self.menu
        head = [*self._head(), *self._tabs()]
        said_rows = max(1, *(len(self._wrapped(entry.about)) for entry in menu.entries)) if menu.entries else 1
        said_rows = said_rows if preferences.get("explanations") else 1
        framed, airy, board, way = self._under(len(head) + said_rows)
        if not self.boards and way != self.ways[0]:  # not everything is in view: with all the width, then
            self.left, self.wide = block_of(self.columns)
            framed, airy, board, way = self._under(len(head) + said_rows)
        buttons_rows, places = self._buttons(airy)
        under = self._rows_under(framed, airy) + said_rows
        body = self._draw(self.groups, way) if self.groups else []
        self.one_card = len(self.groups) == 1 and way[2] and not board
        if menu.query():
            body = self._found(body, way, self.rows - len(head) - under - len(board))
        body = body + [""] * (self._rows_of_the_tallest_tab(way) - len(body))  # what goes under never moves
        self._down(len(head))
        lines = [*head, *body]
        if board:
            lines += [""] * framed
            self.cuts |= {key: (len(lines) + row, a, b) for key, (row, a, b) in board.cuts.items()}
            self.zones["@unfold"] = (len(lines), *self.boards[0].button_place(self.wide))
        lines += board
        first_footer = len(lines)  # with the buttons: going back is in view however long the list is
        lines += [""] * airy
        for entry, (row, start, end) in zip(self.foot, places, strict=True):
            self.zones[entry.key] = (len(lines) + row, start, end)
        lines += [*buttons_rows, *[""] * airy, *self._typed(len(lines) + len(buttons_rows) + airy, framed)]
        said = self._said()
        lines += [*[""] * framed, *said, *[""] * (said_rows - len(said))]
        for number, (start, end) in self._tab_places.items():
            self.zones["@tab", number] = (len(head) - 2, start, end)
        others = len(lines) - len(board)
        most = max(len(lines), self._rows_unfolded(others))
        return self._placed(lines, len(head), len(lines) - first_footer, (most, others + self._folded()))

    def _rows_under(self, framed, airy):
        """Rows of what goes under the cards, without what is said of the marked option, and before the properties."""
        rows = len(self._buttons(airy)[0]) + (FRAMED + 1 if framed else 1) + 2 * airy
        return rows + (framed and bool(self.boards))

    def _under(self, others):
        """(whether the box to search has a frame, whether there are rows in between, how the project is, the way of
        placing the cards): the most comfortable with which everything is in view."""
        found = [
            (framed, airy, *self._choose(self.rows - others - self._rows_under(framed, airy)))
            for framed, airy in (UNDER[:2] if self.rows >= ROOMY else UNDER)
        ]
        best = max(found, key=lambda one: one[-1])  # of two that are as good, the first one
        if best[-1] == NO_FIT:
            # A list so long is read with its bar: having everything tight would hardly show any more of it.
            best = (*found[0][:3], self.ways[0]) if self.rows >= ROOMY else found[-1]
        return best[:4]

    def _rows_of_the_tallest_tab(self, way):
        return -(-self.tallest_tab // way[1]) + (2 if way[2] else 0) if self.tallest_tab else 0

    def _rows_unfolded(self, others):
        """Rows of the whole menu with everything about the project in view, or 0 if it does not fit in the window."""
        rows = others + (len(self.boards[0].unfolded(self.wide)) if self.boards else 0)
        return rows if rows <= self.rows else 0

    def _folded(self):
        return len(self.boards[0].folded(self.wide)) if self.boards else 0

    def _found(self, everything, way, room):
        """Only what has what was typed, each one with its value or the section it is in, and in as many rows as all of
        them took, so nothing moves."""
        self.zones, self.cuts = {}, {}
        found, title, rows = [], "", min(len(everything), room)
        for entry in self.menu.visible_entries():
            title = entry.label if entry.title else title
            if not (entry.title or entry.foot):
                found.append(copy(entry))
                if entry.extra and self.menu.values:
                    found[-1].label = found[-1].full = f"{entry.full}:"
                found[-1].extra = entry.extra or title
        if not found:
            clock, said = self.menu.logo, (t("menu.nothing_with", query=self.menu.query()), t("menu.esc_clears"))
            self.lost = clock.shown = True
            return logo.lost(rows, self.wide, said, clock.moment(self.menu.now()))
        group = Group(t("menu.results"), found, 0)
        card = self._card(group, self.wide, (1, 1, way[2]), group.label, (0, 0), 0)
        return card + [""] * (rows - len(card))

    def _placed(self, lines, header, footer, tall):
        """The rows in the middle of the window, or with a scroll if they do not fit. What unfolds does it downwards,
        and only if there is no place for it everything starts higher, folded too. `tall`: the rows with everything in
        view, and folded."""
        menu, left = self.menu, self.left
        most, least = tall
        self._own_rows = len(lines)
        menu.logo.shown = menu.logo.wanted and self.rows - most >= LOGO_FROM and self.wide > logo.columns("small")
        if menu.logo.shown:
            brand = [cards.centered(row, self.wide) for row in logo.rows("small", menu.logo.moment(menu.now()))]
            brand += ["", ""] if self.rows - most > LOGO_FROM else [""]
            lines = brand + lines
            self._down(len(brand))
            start, end = logo.place("small", self.wide)
            self.zones |= {(logo.ZONE, row): (row, start, end) for row in range(5)}
            most, least = most + len(brand), least + len(brand)
        menu.logo.shown = menu.logo.shown or self.lost
        top = max(0, min((self.rows - least) // 2, self.rows - most))
        margin = " " * left
        if len(lines) > self.rows and self.one_card:  # its frame stays, and what is in it scrolls
            header, footer = header + 1, footer + 1
        moved = {key: (row + top, a + left, b + left) for key, (row, a, b) in self.zones.items()}
        menu.zones_drawn = moved
        cursor = self.edit_cursor or self.cursor
        frame = Frame(
            [""] * top + [margin + line if line else "" for line in lines],
            moved,
            cursor=(cursor[0] + top, cursor[1] + left) if cursor else None,
            focus=moved.get(menu.focused(), (None,))[0],
            header=0 if top else min(header, max(0, self.rows - footer - 3)),
            footer=footer,
            cuts={key: (row + top, a + left, b + left) for key, (row, a, b) in self.cuts.items()},
            edge=left + self.wide - 1,
            off={entry.key for entry in menu.entries if entry.off},
            still=() if menu.query() else {("@tab", menu.tab), *(entry.key for entry in menu.entries if entry.still)},
        )
        if self.head_row is None:
            return frame
        return frame.with_way(menu.head(), self.head_row + top + len(lines) - self._own_rows, left, self.wide)

    def _down(self, rows):
        self.zones = {key: (row + rows, a, b) for key, (row, a, b) in self.zones.items()}
        self.cuts = {key: (row + rows, a, b) for key, (row, a, b) in self.cuts.items()}
        self.edit_cursor = (self.edit_cursor[0] + rows, self.edit_cursor[1]) if self.edit_cursor else None
        self.cursor = (self.cursor[0] + rows, self.cursor[1]) if self.cursor else None

    def _head(self):
        lines, self.head_row = [], None
        for part in self.menu.header:
            if isinstance(part, style.Head):
                self.head_row = len(lines)
                lines += [part.line(self.wide), ""]
            elif isinstance(part, str):
                lines += split_rows_by_words(part, self.wide) if part else [""]
            elif not hasattr(part, "variants"):
                lines += part(self.wide)
        while len(lines) > 1 and not lines[-1].strip() and not lines[-2].strip():
            lines.pop()
        return lines if self.rows > 14 else [line for line in lines if line.strip()]

    def _tabs(self):
        """The names of the sections as buttons in the middle, with the one in view lit up. If they do not fit, that one
        between two arrows."""
        names, now, self._tab_places = self.menu.tab_names, self.menu.tab, {}
        if not names:
            return []
        if self.menu.query():
            now = None

        def button(number, text, size):
            if number == now and text == names[number]:
                return style.box(text, True)
            return style.box(text, False, lit=self.lit == ("@tab", number)) if size else ""

        if buttons.size(names) <= self.wide:
            row, start = "", (self.wide - buttons.size(names)) // 2
            for number, name in enumerate(names):
                self._tab_places[number] = start, start + width(name) + buttons.PADDING
                row = pad(row, start) + button(number, name, 1)
                start += width(name) + buttons.PADDING + buttons.GAP
            return [row, ""]
        here = self.menu.tab
        count = f"{here + 1}/{len(names)}"
        name = cut(names[here], max(4, self.wide - 20))
        size = 2 * (5 + buttons.GAP) + width(name) + buttons.PADDING + 2 + width(count)
        first = max(0, (self.wide - size) // 2)
        before, following = (here - 1) % len(names), (here + 1) % len(names)
        after = first + 5 + buttons.GAP + width(name) + buttons.PADDING + buttons.GAP
        self._tab_places = {before: (first, first + 5), following: (after, after + 5)}
        gap = " " * buttons.GAP
        parts = button(before, "‹", 1), style.box(name, now is not None), button(following, "›", 1)
        return [" " * first + gap.join(parts) + f"  {style.gray(count)}", ""]

    def _buttons(self, airy):
        """The rows of the buttons under the options, and where each one is."""
        labels = [style.gray(entry.label) if entry.gray else entry.label for entry in self.foot]
        lit = next((i for i, entry in enumerate(self.foot) if entry.key == self.lit), -1)
        return buttons.draw(labels, lit, self.wide, air=airy)

    def _choose(self, room):
        """(the tallest drawing of how the project is, the most comfortable way of placing the options with which
        everything fits, and how well it does)."""
        boards = self.boards[0].variants(self.wide) if self.boards else [[]]
        ways = [(way, height) for way in self.ways if (height := self._height(way)) is not None]
        for board in boards:
            for way, height in ways:
                if len(board) + height <= room:
                    return board, way, WHOLE if board is boards[0] and way is ways[0][0] else SMALLER
        shortest = min(ways, key=lambda found: found[1])[0] if ways else self.ways[0]
        return boards[-1], shortest, NO_FIT

    def _cell(self, entry, group, cell, corner, last=False):
        """An option in a row with others: only its name."""
        row, start = corner
        text = self._option(entry, group, cell - 1, 0, (row, start + 1))
        if entry.key is not None:
            self.zones[entry.key] = (row, start, start + cell)
        drawn = pad(" " + text, cell - 1)
        if entry.key is not None and entry.key in (self.lit, self.aimed):
            drawn = (style.mark if entry.key == self.lit else style.soft_mark)(text, cell - 1)
        return drawn + ("" if last else " ")

    # --- the options ---

    def _widths(self, columns, across, extras):
        """The width of each column of cards, or None if the names of the options do not fit whole."""
        count = len(columns)
        needs = [max(self._card_needs(group, across, extras) for group in column) for column in columns]
        return cards.shared(needs, self.wide - cards.GAP * (count - 1))

    @staticmethod
    def _card_needs(group, across, extras):
        if across == 1:
            return group.needs(extras)
        return cards.EDGES + across * (group.lead + group.label + 1) - 1

    def _plan(self, way):
        """(columns of groups, their widths, with what is said beside each option) or None."""
        count, across, frame = way
        if self.menu.editing is not None and (count, across) != (1, 1):
            return None
        if count > len(self.groups) or (across > 1 and not self.menu.folds and any(g.extra for g in self.groups)):
            return None
        columns = shared(self.groups, count, frame) if count > 1 else [self.groups]
        if count == across == 1:
            return columns, [self.wide], 1000
        for extras in (SIDE if self.menu.beside else 1000, 0) if across == 1 else (0,):
            if not extras and not self.menu.folds and any(g.extra for g in self.groups):
                return None
            widths = self._widths(columns, across, extras)
            if widths:
                return columns, widths, extras
        return None

    def _height(self, way):
        plan = self._plan(way) if self.groups else ([[]], [self.wide], 0)
        if plan is None:
            return None
        if self.tallest_tab:
            return self._rows_of_the_tallest_tab(way)
        return max(sum(group.rows(way[1]) + self._frame_rows(group, way[2]) for group in column) for column in plan[0])

    @staticmethod
    def _frame_rows(group, frame):
        return 2 if frame else 1 if group.title else 0

    def _draw(self, groups, way):
        columns, widths, extras = self._plan(way) or ([groups], [self.wide], 1000)
        tallest = max(
            (sum(g.rows(way[1]) + self._frame_rows(g, way[2]) for g in column) for column in columns), default=0
        )
        blocks, start = [], 0
        for column, wide in zip(columns, widths, strict=True):
            rows, names = [], max((group.label for group in column), default=0)
            for number, group in enumerate(column):
                tall = group.rows(way[1]) + self._frame_rows(group, way[2])
                # The cards end where their options do. Only a row of difference with the ones beside it is evened out.
                even = number == len(column) - 1 and way[2] and tallest - len(rows) - tall == 1
                fill = tall + 1 if even else 0
                rows += self._card(group, wide, way, names if extras else 0, (len(rows), start), fill)
            blocks.append((rows, wide))
            start += wide + cards.GAP
        return cards.beside(*blocks) if len(blocks) > 1 else blocks[0][0] if blocks else []

    def _card(self, group, columns, way, names, corner, height):
        """A section: its frame and its options. `corner`: the row and the column where it starts. `names`: the longest
        name of its column of cards, or 0 to leave out what is said beside them. `height`: rows it has to have."""
        _, across, frame = way
        row, column = corner
        inner = columns - cards.EDGES
        active = any(entry.key is not None and entry.key == self.lit or self._is_edited(entry) for entry in group.entries)
        lines = [cards.top(columns, group.title or "", active=active)] if frame else []
        if not frame and group.title:
            lines = [style.section(group.title, columns)]
        for line in range(group.rows(across)):
            options = group.entries[line :: group.rows(across)]
            here = row + len(lines)
            if across == 1:
                entry = options[0]
                text = self._option(entry, group, inner, names, (here, column + 2))
                lines.append(self._framed(text, columns, entry, frame, active))
                if entry.key is not None:
                    self.zones[entry.key] = (here, column, column + columns)
                continue
            cell, drawn = (inner + 1) // across, ""
            for place, entry in enumerate(options):
                drawn += self._cell(entry, group, cell, (here, column + 1 + place * cell))
            side = cards.edge("│", active) if frame else " "
            lines.append(side + pad(cut(drawn, columns - 2, ""), columns - 2) + side)
        if frame:
            blank = cards.inside("", columns, active)
            lines += [blank] * (height - len(lines) - 1) + [cards.bottom(columns, active=active)]
        return lines

    def _framed(self, text, columns, entry, frame, active):
        how = None
        if entry.key is not None and entry.key == self.lit and not self._is_edited(entry):
            how = (cards.marked, style.mark)
        elif self._is_edited(entry) or (entry.key is not None and entry.key == self.aimed):
            how = (cards.pointed, style.soft_mark)
        if frame:
            return (how[0] if how else cards.inside)(text, columns, active)
        return " " + how[1](text, columns - 2) if how else "  " + text

    def _is_edited(self, entry):
        return self.menu.editing is not None and self.menu.editing[0] == entry.key

    def _option(self, entry, group, room, names, corner):
        """« 3  Name              extra »."""
        lead = f" {style.yellow(entry.number.rjust(self.digits))}  " if group.lead > 1 else " "
        room -= group.lead
        side = group.extra if names else 0
        if side and names + BESIDE + side > room:
            side = min(side, max(12, room - names - BESIDE))
        side = min(side, max(0, room - 8))
        names = min(names or group.label, room - (BESIDE + side if side else 0))
        if self._is_edited(entry):
            return lead + self._edited(entry, group, names, room, corner)
        shown = group.name_of(entry, entry.label, not side) if entry.label != entry.full else None
        whole = group.name_of(entry, alone=not side)
        label = self._slide((entry.key, "label"), whole, names, corner, group.lead, shown)
        if entry.gray or entry.key is None:
            label = style.gray(strip_ansi(label))
        elif entry.danger:
            label = style.red(label)
        text = lead + pad(label, names)
        if side and entry.extra:
            start = group.lead + names + BESIDE
            extra = self._slide((entry.key, "extra"), entry.extra, side, corner, start)
            text = pad(text, start) + (extra if "\033[" in entry.extra else style.gray(extra))
        return text

    def _slide(self, part, text, room, corner, start, shown=None):
        """`text` in its room; if it does not fit, it is cut, and slides while the mouse rests on it."""
        drawn, was_cut = self.menu.fitted(part, text, room, shown)
        if was_cut:
            row, column = corner
            first = column + start if part[1] == "extra" else column - 2  # the mouse on its number moves it too
            self.cuts[part] = (row, first, column + start + room)
        return drawn

    def _edited(self, entry, group, names, room, corner):
        """The row whose value is being typed: a box in the place of the value."""
        names = min(names, room // 2)
        side = room - names - BESIDE
        drawn, cursor = self.menu.editing[1].render(side)
        row, column = corner
        start = column + group.lead + names + BESIDE
        self.zones["edit"] = (row, start + 1, start + side - 1)
        self.edit_cursor = row, start + cursor
        name = style.bold(cut(group.name_of(entry), names)) + (style.RESET if style.enabled() else "")
        return pad(name, names) + " " * BESIDE + drawn

    # --- under the options ---

    def _wrapped(self, text):
        return split_rows_by_words(text, self.wide - 4)[:2]

    def _said(self):
        """A mistake, how many options were found, or what the marked one is for."""
        line = self.menu.message_line()
        told = self.menu.told()
        if not line and told is not None and preferences.get("explanations"):
            about = next((e.about for e in self.menu.entries if e.key == told), "")
            line = style.gray(about) if about else ""
        return ["  " + row for row in self._wrapped(line)] if line else []

    def _typed(self, row, framed):
        """The box where one types, or what can be done while a value is typed in its row."""
        if self.menu.editing is not None:
            return self._save_or_cancel(row, framed)
        rows, zones, cursor = self.menu.field.draw(self.wide, framed)
        self.zones |= {key: (row + r, a, b) for key, (r, a, b) in zones.items()}
        self.cursor = (row + cursor[0], cursor[1]) if cursor else None
        return rows

    def _save_or_cancel(self, row, framed):
        """The two buttons for what is being typed, where the box to search goes."""
        keys = SAVE, CANCEL
        lit = keys.index(self.lit) if self.lit in keys else -1
        rows, places = buttons.draw([t("settings.save_key"), t("settings.cancel_key")], lit, self.wide)
        blank = [""] * (framed and (FRAMED - len(rows)) // 2)
        for key, (line, start, end) in zip(keys, places, strict=True):
            self.zones[key] = (row + len(blank) + line, start, end)
        rows = [*blank, *rows]
        return rows + [""] * (FRAMED - len(rows) if framed else 0)
