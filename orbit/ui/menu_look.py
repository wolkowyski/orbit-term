"""How a menu is laid out in a window of any size.

Each section of the menu is a card. The ways of placing them go from the most comfortable to the most compact: one under
the other, side by side, with the options in two columns, and without frames. The first one in which everything is in
view is used, so an option is only out of sight in a really small window. Only the marked option says what it is for,
under all of them."""

from orbit.i18n import t
from orbit.ui import cards, logo, style
from orbit.ui.marquee import fit
from orbit.ui.screen import Frame
from orbit.ui.text import cut, pad, split_rows_by_words, strip_ansi, width

WIDEST = 116
NARROWEST = 64  # a menu with short names is not wider than it needs, but not narrower than this
LOGO_FROM = 8  # rows left over from which the logo goes over the menu
BESIDE = 3  # spaces between the name of an option and what is said beside it
# (columns of cards, columns of options in each card, with frames)
WAYS = ((1, 1, True), (2, 1, True), (3, 1, True), (1, 2, True), (1, 1, False), (2, 1, False), (1, 2, False))


def block_of(columns, widest=WIDEST):
    """(first column, width) of what a screen draws, in a window of `columns`."""
    usable = max(12, columns - 1)
    wide = min(usable - 2, widest) if usable > 24 else usable
    return (usable - wide) // 2, wide


class Group:
    """The options of a section, and the room that each of their parts needs."""

    def __init__(self, title, entries, digits):
        self.title, self.entries = title, entries
        self.lead = digits + 3  # a space, the number and two more
        self.label = max((width(name_of(e)) for e in entries), default=0)
        self.extra = max((width(e.extra) for e in entries), default=0)

    def rows(self, across=1):
        return -(-len(self.entries) // across)

    def needs(self, extras=True):
        side = BESIDE + self.extra if extras and self.extra else 0
        return max(cards.EDGES + self.lead + self.label + side, width(self.title or "") + 7)


def name_of(entry, shown=None):
    return f"{entry.sign} {shown or entry.full}" if entry.sign else shown or entry.full


def groups_of(entries, digits):
    """The sections of a menu, in order. What goes under them (going back) is not part of any."""
    found, title, group = [], None, []
    for entry in entries:
        if entry.title:
            if group or title:
                found.append((title, group))
            title, group = entry.label, []
        elif not entry.foot:
            group.append(entry)
    if group or title:
        found.append((title, group))
    return [Group(name, options, digits) for name, options in found if options or name]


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
        self.menu, self.rows = menu, rows
        entries = menu.shown_entries()
        self.digits = max((len(e.number) for e in entries if e.number), default=1)
        self.groups = groups_of(entries, self.digits)
        self.left, self.wide = block_of(columns)
        self.boards = [part for part in menu.header if hasattr(part, "variants")]
        if not self.boards:
            needs = max(
                *(group.needs() + 4 for group in self.groups),
                *(width(strip_ansi(line)) for line in self._texts()),
                *(-(-width(entry.about) // 2) + 8 for entry in entries),  # it has two rows
                NARROWEST,
            )
            self.columns, self.narrow = columns, min(WIDEST, needs)
            self.left, self.wide = block_of(columns, self.narrow)
        self.lit = menu.lit()
        self.zones, self.cuts, self.edit_cursor, self.cursor = {}, {}, None, None

    def _texts(self):
        return [""] + [part for part in self.menu.header if isinstance(part, str)]

    # --- the whole screen ---

    def frame(self):
        menu = self.menu
        head, keys = self._head(), self._keys()
        under = [e for e in menu.shown_entries() if e.foot]
        said_rows = max(1, *(len(self._wrapped(entry.about)) for entry in menu.entries)) if menu.entries else 1
        room = self.rows - len(head) - said_rows - 1 - len(keys) - len(under)
        board, way = self._choose(room)
        if not self.boards and way != WAYS[0]:  # not everything is in view one under the other: side by side, then
            self.left, self.wide = block_of(self.columns)
            board, way = self._choose(room)
        body = self._draw(self.groups, way)
        if menu.query() and menu.search:
            body = self._found(body, way, room - len(board))
        self._down(len(head) + len(board))
        lines = [*head, *board, *body]
        if board and "╭" in strip_ansi(board[0]):  # the edge of its card has «see more»
            self.zones["@unfold"] = (len(head), self.wide // 2, self.wide)
        for entry in under:
            lines.append(self._foot_row(entry, len(lines)))
        first_footer = len(lines)
        said = self._said()
        if len(lines) + said_rows + 1 + len(keys) < self.rows - 1:
            lines.append("")
        lines += [*said, *[""] * (said_rows - len(said))]
        typed_at = len(lines)
        if menu.editing is None:
            lines += [self._typed(typed_at), *keys]
        else:  # as many rows as before, so nothing moves
            lines += [style.keys(t("settings.edit_hint")), *[""] * len(keys)]
        return self._placed(lines, len(head), len(lines) - first_footer, typed_at)

    def _found(self, everything, way, room):
        """Only what has what was typed, in as many rows as all of them took, so nothing moves."""
        self.zones, self.cuts = {}, {}
        found = groups_of(self.menu.visible_entries(), self.digits)
        body = self._draw(found, (1, 1, way[2])) if found else [""]
        return body + [""] * (min(len(everything), room) - len(body))

    def _placed(self, lines, header, footer, typed_at):
        """The rows in the middle of the window, or with a scroll if they do not fit."""
        menu, left = self.menu, self.left
        menu.logo.shown = self.rows - len(lines) >= LOGO_FROM and self.wide > logo.columns("small")
        if menu.logo.shown:
            brand = [cards.centered(row, self.wide) for row in logo.rows("small", menu.logo.moment(menu.now()))]
            brand += ["", ""] if self.rows - len(lines) > LOGO_FROM else [""]
            lines = brand + lines
            self._down(len(brand))
            typed_at += len(brand)
        top = max(0, (self.rows - len(lines)) // 2)
        margin = " " * left
        moved = {key: (row + top, a + left, b + left) for key, (row, a, b) in self.zones.items()}
        menu.zones_drawn = moved
        menu._cuts = {key: (row + top, a + left, b + left) for key, (row, a, b) in self.cuts.items()}
        cursor = self.edit_cursor or self.cursor
        frame = Frame(
            [""] * top + [margin + line if line else "" for line in lines],
            moved,
            cursor=(cursor[0] + top, cursor[1] + left),
            focus=moved.get(menu.focused(), (None,))[0],
            header=0 if top else min(header, max(0, self.rows - footer - 3)),
            footer=footer,
        )
        frame.more = typed_at + top + 1, left + self.wide
        return frame

    def _down(self, rows):
        self.zones = {key: (row + rows, a, b) for key, (row, a, b) in self.zones.items()}
        self.cuts = {key: (row + rows, a, b) for key, (row, a, b) in self.cuts.items()}
        self.edit_cursor = (self.edit_cursor[0] + rows, self.edit_cursor[1]) if self.edit_cursor else None
        self.cursor = (self.cursor[0] + rows, self.cursor[1]) if self.cursor else None

    def _head(self):
        lines = []
        for part in self.menu.header:
            if isinstance(part, style.Head):
                lines += [part.line(self.wide), ""]
            elif isinstance(part, str):
                lines += split_rows_by_words(part, self.wide) if part else [""]
            elif not hasattr(part, "variants"):
                lines += part(self.wide)
        while len(lines) > 1 and not lines[-1].strip() and not lines[-2].strip():
            lines.pop()
        return lines if self.rows > 14 else [line for line in lines if line.strip()]

    def _keys(self):
        return style.key_rows(self.menu.help_bar or t("menu.help_bar"), self.wide)

    def _choose(self, room):
        """The tallest drawing of what goes on top (the state of a project) and the most comfortable way of placing the
        options with which everything fits."""
        boards = [part.variants(self.wide) for part in self.boards][0] if self.boards else [[]]
        ways = [(way, height) for way in WAYS if (height := self._height(way)) is not None]
        for board in boards:
            for way, height in ways:
                if len(board) + height <= room:
                    return board, way
        shortest = min(ways, key=lambda found: found[1])[0] if ways else WAYS[0]
        return boards[-1], shortest

    # --- the options ---

    def _widths(self, columns, across, extras):
        """The width of each column of cards, or None if the names of the options do not fit whole."""
        count = len(columns)
        needs = [max(self._card_needs(group, across, extras) for group in column) for column in columns]
        room = self.wide - cards.GAP * (count - 1)
        if sum(needs) > room:
            return None
        even = room // count
        if max(needs) <= even:
            return [even] * (count - 1) + [room - even * (count - 1)]
        spare = (room - sum(needs)) // count
        widths = [need + spare for need in needs]
        widths[-1] += room - sum(widths)
        return widths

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
            return columns, [self.wide], True
        for extras in (True, False) if across == 1 else (False,):
            if not extras and not self.menu.folds and any(g.extra for g in self.groups):
                return None
            widths = self._widths(columns, across, extras)
            if widths:
                return columns, widths, extras
        return None

    def _height(self, way):
        plan = self._plan(way)
        if plan is None:
            return None
        return max(sum(group.rows(way[1]) + self._frame_rows(group, way[2]) for group in column) for column in plan[0])

    @staticmethod
    def _frame_rows(group, frame):
        return 2 if frame else 1 if group.title else 0

    def _draw(self, groups, way):
        if groups is not self.groups:
            plan = [groups], [self.wide], True
        else:
            plan = self._plan(way) or ([groups], [self.wide], True)
        columns, widths, extras = plan
        tallest = max(
            (sum(g.rows(way[1]) + self._frame_rows(g, way[2]) for g in column) for column in columns), default=0
        )
        blocks, start = [], 0
        for column, wide in zip(columns, widths, strict=True):
            rows, names = [], max((group.label for group in column), default=0)
            for number, group in enumerate(column):
                last = number == len(column) - 1
                fill = tallest - len(rows) if last and way[2] and len(columns) > 1 else 0
                rows += self._card(group, wide, way, names if extras else 0, (len(rows), start), fill)
            blocks.append((rows, wide))
            start += wide + cards.GAP
        return cards.beside(*blocks) if len(blocks) > 1 else blocks[0][0] if blocks else []

    def _card(self, group, columns, way, names, corner, height):
        """A section: its frame and its options. `corner`: the row and the column where it starts. `names`: the longest
        name of its column of cards, or 0 to leave out what is said beside them."""
        _, across, frame = way
        row, column = corner
        inner = columns - cards.EDGES
        active = any(entry.key is not None and entry.key == self.lit for entry in group.entries)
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
                text = self._option(entry, group, cell - 1, 0, (here, column + 2 + place * cell))
                chosen = entry.key is not None and entry.key == self.lit
                drawn += (" " if place else "") + (style.mark(text, cell) if chosen else pad(" " + text, cell))
                if entry.key is not None:
                    self.zones[entry.key] = (here, column + 1 + place * cell, column + 1 + (place + 1) * cell)
            side = cards.edge("│", active) if frame else " "
            lines.append(side + pad(cut(drawn, columns - 2, ""), columns - 2) + side)
        if frame:
            blank = cards.inside("", columns, active)
            lines += [blank] * (height - len(lines) - 1) + [cards.bottom(columns, active=active)]
        return lines

    def _framed(self, text, columns, entry, frame, active):
        chosen = entry.key is not None and entry.key == self.lit and not self._is_edited(entry)
        if frame:
            return (cards.marked if chosen else cards.inside)(text, columns, active)
        return " " + style.mark(text, columns - 2) if chosen else "  " + text

    def _is_edited(self, entry):
        return self.menu.editing is not None and self.menu.editing[0] == entry.key

    def _option(self, entry, group, room, names, corner):
        """« 3  Name              extra »."""
        lead = f" {style.yellow((entry.number or '').rjust(self.digits))}  "
        room -= group.lead
        side = group.extra if names else 0
        if side and names + BESIDE + side > room:
            side = max(12, room - names - BESIDE)
        side = min(side, max(0, room - 8))
        names = min(names or group.label, room - (BESIDE + side if side else 0))
        if self._is_edited(entry):
            return lead + self._edited(entry, names, room, corner, group.lead)
        shown = name_of(entry, entry.label) if entry.label != entry.full else None
        label = self._slide((entry.key, "label"), name_of(entry), names, corner, group.lead, shown)
        if entry.gray or entry.key is None:
            label = style.gray(strip_ansi(label))
        elif entry.danger:
            label = style.red(label)
        text = lead + pad(label, names)
        if side and entry.extra:
            start = group.lead + names + BESIDE
            extra = self._slide((entry.key, "extra"), entry.extra, side, corner, start)
            text = pad(text, start) + (extra if "\033" in extra else style.gray(extra))
        return text

    def _slide(self, part, text, room, corner, start, shown=None):
        """`text` in its room; if it does not fit, it is cut, and slides while the mouse rests on it."""
        drawn, was_cut = fit(text, room, self.menu.marquee.step_for(part), shown)
        if was_cut:
            row, column = corner
            first = column + start if part[1] == "extra" else column - 2  # its number moves the name too
            self.cuts[part] = (row, first, column + start + room)
        return drawn

    def _edited(self, entry, names, room, corner, lead):
        """The row whose value is being typed: a box in the place of the value."""
        names = min(names, room // 2)
        side = room - names - BESIDE
        drawn, cursor = self.menu.editing[1].render(side, boxed=True, focused=True)
        row, column = corner
        start = column + lead + names + BESIDE
        self.zones["edit"] = (row, start + 1, start + side - 1)
        self.edit_cursor = row, start + cursor
        return pad(cut(entry.full, names), names) + " " * BESIDE + drawn

    # --- under the options ---

    def _foot_row(self, entry, row):
        name = style.gray(entry.full) if entry.gray else entry.full
        text = f" {style.yellow(entry.number.rjust(self.digits))}  {name}"
        wide = min(self.wide - 2, width(text) + 2)
        self.zones[entry.key] = (row, 1, 1 + wide)
        return " " + (style.mark(text, wide) if entry.key == self.lit else " " + text)

    def _wrapped(self, text):
        return split_rows_by_words(text, self.wide - 2)[:2]

    def _said(self):
        """A mistake, how many options were found, or what the marked one is for."""
        line = self.menu._message_line()
        if not line and self.lit is not None:
            about = next((e.about for e in self.menu.entries if e.key == self.lit), "")
            line = style.gray(about) if about else ""
        return [" " + row for row in self._wrapped(line)] if line else []

    def _typed(self, row):
        """The box where one types, the same as in the rest of the screens."""
        drawn, column = self.menu.field.render(self.wide)
        self.zones["input"] = (row, 1, self.wide - 1)
        self.cursor = (row, column)
        return drawn
