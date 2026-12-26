"""How a menu is laid out in a window of any size.

Each section of the menu is a card. The ways of placing them go from the most comfortable to the most compact: one under
the other with what each option is for beside it, side by side, with the options in two columns, and without frames. The
first one in which everything is in view is used, so an option is only out of sight in a really small window."""

from orbit.i18n import t
from orbit.ui import cards, logo, style
from orbit.ui.marquee import fit
from orbit.ui.screen import Frame
from orbit.ui.text import cut, pad, split_rows_by_words, strip_ansi, width

WIDEST = 116
NARROWEST = 76  # a menu with short names is not wider than it needs, but not narrower than this
PROMPT = "❯ "
LOGO_FROM = 11  # rows left over from which the logo goes over the menu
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
        self.label = max((width(e.full) for e in entries), default=0)
        self.extra = max((width(e.extra) for e in entries), default=0)
        self.about = max((width(e.about) for e in entries), default=0)

    def rows(self, across=1):
        return -(-len(self.entries) // across)

    def needs(self, extras=True):
        side = BESIDE + self.extra if extras and self.extra else 0
        return max(cards.EDGES + self.lead + self.label + side, width(self.title or "") + 7)


def groups_of(entries, digits):
    """The sections of a menu, in order. What is always there (going back) is not part of any."""
    found, title, group = [], None, []
    for entry in entries:
        if entry.title:
            if group or title:
                found.append((title, group))
            title, group = entry.label, []
        elif not entry.is_back():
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
        entries = menu.entries
        self.digits = max((len(e.number) for e in entries if e.number), default=1)
        self.groups = groups_of(entries, self.digits)
        self.left, self.wide = block_of(columns)
        self.boards = [part for part in menu.header if hasattr(part, "variants")]
        if not self.boards:
            needs = max(
                self._needs_with_about(self.groups), *(width(strip_ansi(line)) for line in self._texts()), NARROWEST
            )
            self.left, self.wide = block_of(columns, min(WIDEST, needs))
        self.lit = menu.lit()
        self.zones, self.cuts, self.edit_cursor, self.cursor = {}, {}, None, None
        self.said_about = True  # what the marked option is for goes under the menu, not beside it

    def _texts(self):
        return [""] + [part for part in self.menu.header if isinstance(part, str)]

    # --- the whole screen ---

    def frame(self):
        menu = self.menu
        head = self._head()
        foot = self._foot()
        said_rows = 1 if self.wide >= 70 else 2
        back = [e for e in menu.entries if e.is_back()]
        room = self.rows - len(head) - len(foot) - said_rows - len(back)
        board, way = self._choose(room)
        searching = bool(menu.query()) and menu.search
        body = self._draw(self.groups, way)
        if searching:
            full, self.zones, self.cuts = len(body), {}, {}
            found = groups_of(menu.visible_entries(), self.digits)
            body = self._draw(found, (1, 1, way[2])) if found else [""]
            body += [""] * (min(full, room - len(board)) - len(body))
        self._down(len(head) + len(board))
        lines = [*head, *board, *body]
        for entry in back:
            lines.append(self._back_row(entry, len(lines)))
        first_footer = len(lines)
        said = self._said()
        if len(lines) + said_rows + len(foot) < self.rows - 1:
            lines.append("")
        lines += [*said, *[""] * (said_rows - len(said))]
        typed_at = len(lines)
        if menu.editing is None:
            lines += [*self._typed(typed_at), *foot[1:]]
        else:  # as many rows as before, so nothing moves
            lines += [style.keys(t("settings.edit_hint")), *[""] * (len(foot) - 1)]
        return self._placed(lines, len(head), len(lines) - first_footer, typed_at)

    def _placed(self, lines, header, footer, typed_at):
        """The rows in the middle of the window, or with a scroll if they do not fit."""
        menu, left = self.menu, self.left
        if self.rows - len(lines) >= LOGO_FROM and self.wide > logo.columns("small"):
            brand = [*(cards.centered(row, self.wide) for row in logo.rows("small")), ""]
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
        frame.more = typed_at + top, left + self.wide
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

    def _foot(self):
        return ["", *style.key_rows(self.menu.help_bar or t("menu.help_bar"), self.wide)]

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
        self.said_about = not self._has_room_for_about(groups, widths, way)
        self.longest = max((group.label for group in groups), default=0)
        for column, wide in zip(columns, widths, strict=True):
            rows = []
            for number, group in enumerate(column):
                last = number == len(column) - 1
                fill = tallest - len(rows) if last and way[2] and len(columns) > 1 else 0
                rows += self._card(group, wide, way, extras, (len(rows), start), fill)
            blocks.append((rows, wide))
            start += wide + cards.GAP
        return cards.beside(*blocks) if len(blocks) > 1 else blocks[0][0] if blocks else []

    def _has_room_for_about(self, groups, widths, way):
        if way[:2] != (1, 1) or self.menu.editing is not None:
            return False
        return any(group.about for group in groups) and self._needs_with_about(groups) <= widths[0]

    @staticmethod
    def _needs_with_about(groups):
        """The width with what each option is for beside it, in the same column in all the cards."""
        names = max((group.label for group in groups), default=0)
        return max((g.needs() - g.label + names + (BESIDE + g.about if g.about else 0) for g in groups), default=0)

    def _card(self, group, columns, way, extras, corner, height):
        """A section: its frame and its options. `corner`: the row and the column where it starts."""
        _, across, frame = way
        row, column = corner
        inner = columns - cards.EDGES
        active = any(entry.key is not None and entry.key == self.lit for entry in group.entries)
        lines = [cards.top(columns, group.title or "", active=active)] if frame else []
        if not frame and group.title:
            lines = [style.section(group.title.upper(), columns)]
        for line in range(group.rows(across)):
            options = group.entries[line :: group.rows(across)]
            here = row + len(lines)
            if across == 1:
                entry = options[0]
                text = self._option(entry, group, inner, extras, (here, column + 2))
                lines.append(self._framed(text, columns, entry, frame, active))
                if entry.key is not None:
                    self.zones[entry.key] = (here, column, column + columns)
                continue
            cell, drawn = (inner + 1) // across, ""
            for place, entry in enumerate(options):
                text = self._option(entry, group, cell - 1, False, (here, column + 2 + place * cell))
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

    def _option(self, entry, group, room, extras, corner):
        """« 3  Name   what it is for            extra »."""
        number = (entry.number or ("·" if entry.key is not None else "")).rjust(self.digits)
        lead = f" {style.yellow(number)}  "
        room -= group.lead
        side = group.extra if extras else 0
        if side and group.label + BESIDE + side > room:
            side = max(12, room - group.label - BESIDE)
        side = min(side, max(0, room - 8))
        longest = group.label if self.said_about else self.longest
        names = min(longest, room - (BESIDE + side if side else 0))
        if self._is_edited(entry):
            return lead + self._edited(entry, names, room, corner, group.lead)
        label = self._slide((entry.key, "label"), entry.full, names, corner, group.lead, entry.label)
        if entry.gray or entry.key is None:
            label = style.gray(strip_ansi(label))
        elif entry.danger:
            label = style.red(label)
        text = lead + pad(label, names)
        if not self.said_about and entry.about:
            text += " " * BESIDE + style.gray(entry.about)
        if side and entry.extra:
            at_the_end = not self.said_about or side == 12
            start = group.lead + (room - width(entry.extra) if at_the_end else names + BESIDE)
            start = max(group.lead + names + BESIDE, start)
            extra = self._slide((entry.key, "extra"), entry.extra, side, corner, start)
            text = pad(text, start) + (extra if "\033" in extra else style.gray(extra))
        return text

    def _slide(self, part, text, room, corner, start, shown=None):
        """`text` in its room; if it does not fit, it is cut, and slides while the mouse rests on it."""
        shown = shown if shown is not None and shown != text else None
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

    def _back_row(self, entry, row):
        text = f" {style.yellow(entry.number.rjust(self.digits))}  {entry.full}"
        wide = min(self.wide - 2, width(text) + 2)
        self.zones[entry.key] = (row, 1, 1 + wide)
        return " " + (style.mark(text, wide) if entry.key == self.lit else " " + text)

    def _said(self):
        """A mistake, how many options were found, or what the marked one is for."""
        menu = self.menu
        line = menu._message_line()
        if not line and self.said_about and self.lit is not None:
            about = next((e.about for e in menu.entries if e.key == self.lit), "")
            line = style.gray(about) if about else ""
        return [" " + row for row in split_rows_by_words(line, self.wide - 2)[:2]] if line else []

    def _typed(self, row):
        menu = self.menu
        drawn, column = menu.field.render(max(4, self.wide - len(PROMPT)), boxed=False)
        hint = t("menu.type_here" if menu.search else "menu.type_number") if not menu.field.text else ""
        self.zones["input"] = (row, len(PROMPT), self.wide)
        self.cursor = (row, len(PROMPT) + column)
        return [style.cyan(PROMPT) + drawn + style.gray(cut(hint, max(4, self.wide - len(PROMPT))))]
