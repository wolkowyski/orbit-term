"""Measuring, cutting and cleaning text for the screen.

Everything here counts terminal columns, not characters: accents typed as a separate mark take 0 columns,
emoji and East Asian characters take 2. Colors (SGR codes) take none and are always kept."""

import re
import unicodedata
from functools import lru_cache

SGR = re.compile(r"\033\[[0-9;]*m")
RESET = "\033[0m"
_TOKEN = re.compile(r"\033\[[0-9;]*m|.", re.S)
_RESET_CODE = re.compile(r"\033\[0*m")
# Every escape sequence that is not a plain color: cursor moves, screen clears, titles, hyperlinks...
_OTHER_ESCAPES = re.compile(
    r"\033(?!\[[0-9;]*m)(?:"
    r"\[[0-?]*[ -/]*[@-~]?"  # CSI, also one cut before its end
    r"|\][^\007\033]*(?:\007|\033\\)?"  # OSC ... BEL / ST
    r"|[PX^_][^\033]*(?:\033\\)?"  # DCS, SOS, PM, APC
    r"|[@-Z\\-_])?"  # two-character escapes, or a lone ESC
)
_UNSAFE = re.compile(r"[\x00-\x1a\x1c-\x1f\x7f-\x9f]|\033(?!\[[0-9;]*m)")
TAB_SIZE = 4


def strip_ansi(text):
    return SGR.sub("", text)


@lru_cache(maxsize=4096)
def char_width(char):
    if unicodedata.combining(char) or unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


@lru_cache(maxsize=16384)
def width(text):
    """Columns that `text` takes on screen (colors take none). Every screen measures the same few texts again and
    again, so the answers are kept."""
    if "\033" in text:
        text = strip_ansi(text)
    return len(text) if text.isascii() else sum(map(char_width, text))


def sanitize(text):
    """Text from outside (Git, a program, a file) made safe to draw inside a full screen.

    A carriage return rewrites the line from its start (progress bars), so only what comes after the last one
    is kept. Tabs become spaces. Every other control character and every escape sequence that is not a color
    is removed: drawn as-is they would move the cursor or erase parts of the screen."""
    if not _UNSAFE.search(text):
        return text
    if "\r" in text:
        parts = [p for p in text.split("\r") if p]
        text = parts[-1] if parts else ""
    text = _OTHER_ESCAPES.sub("", text)
    out, column = [], 0
    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            out.append(token)
        elif token == "\t":
            spaces = TAB_SIZE - column % TAB_SIZE
            out.append(" " * spaces)
            column += spaces
        elif unicodedata.category(token) == "Cc":
            continue
        else:
            out.append(token)
            column += char_width(token)
    return "".join(out)


def _active_after(active, code):
    return "" if _RESET_CODE.fullmatch(code) else active + code


def cut(text, columns, ellipsis="…"):
    """`text` shortened to `columns` columns, keeping its colors. Adds `ellipsis` when something is left out."""
    if width(text) <= columns:
        return text
    dots = ellipsis if columns >= len(ellipsis) + 1 else ""
    limit, used, out = max(0, columns - len(dots)), 0, []
    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            out.append(token)
            continue
        w = char_width(token)
        if used + w > limit:
            break
        out.append(token)
        used += w
    return "".join(out) + dots + RESET


def tail(text, columns):
    """The end of a path that does not fit, because that is the part that tells it from the others."""
    if width(text) <= columns:
        return text
    kept, used = "", 1
    for char in reversed(text):
        used += char_width(char)
        if used > columns:
            break
        kept = char + kept
    return "…" + kept if columns > 0 else ""


def clip(text, columns):
    """Like `cut` but without dots: a hard limit so a row can never wrap."""
    return cut(text, columns, ellipsis="")


def window(text, offset, columns):
    """The part of `text` seen through a window `columns` wide that starts `offset` columns in, with its colors.
    A wide character cut in half by the window edge becomes a space."""
    out, position = [], 0
    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            out.append(token)
            continue
        w = char_width(token)
        start, end = position, position + w
        position = end
        if end <= offset or start >= offset + columns:
            continue
        if start < offset or end > offset + columns:
            out.append(" ")
        else:
            out.append(token)
    return "".join(out) + RESET


def pad(text, columns):
    return text + " " * max(0, columns - width(text))


def split_rows(text, columns):
    """A long line as several rows of at most `columns` columns. Each row starts with the colors that were
    active at the end of the previous one, so a color is not lost at a row break."""
    if not text:
        return [""]
    columns = max(1, columns)
    rows, row, used, active = [], "", 0, ""
    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            row += token
            active = _active_after(active, token)
            continue
        w = char_width(token)
        if used + w > columns and used:
            rows.append(row + RESET)
            row, used = active, 0
        row += token
        used += w
    rows.append(row + RESET)
    return rows


def split_rows_by_words(text, columns):
    """Like split_rows, but a row breaks after the last space that fits, so words are not cut in two (a word
    longer than the row still is). The space stays at the end of its row, so joining the rows gives the text."""
    if not text:
        return [""]
    columns = max(1, columns)
    rows, current, used, active = [], [], 0, ""  # current: [(token, width, colors active before it)]

    def emit(tokens):
        start = tokens[0][2] if tokens else active
        rows.append(start + "".join(token for token, _, _ in tokens) + RESET)

    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            current.append((token, 0, active))
            active = _active_after(active, token)
            continue
        w = char_width(token)
        if used + w > columns and used:
            spaces = [i for i, (tok, tw, _) in enumerate(current) if tok == " " and tw]
            cut_at = spaces[-1] + 1 if spaces and spaces[-1] > 0 else len(current)
            emit(current[:cut_at])
            current = current[cut_at:]
            used = sum(tw for _, tw, _ in current)
        current.append((token, w, active))
        used += w
    emit(current)
    return rows


def wrap_words(text, columns):
    """Plain text wrapped by words to `columns` columns (for messages without colors)."""
    columns = max(1, columns)
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if width(candidate) <= columns:
                line = candidate
                continue
            if line:
                lines.append(line)
            while width(word) > columns:
                index = max(1, columns_to_index(word, columns))
                lines.append(word[:index])
                word = word[index:]
            line = word
        lines.append(line)
    return lines


def highlight_range(text, start, end, style):
    """`text` with the columns from `start` to `end` drawn with `style` (the selection). Inside the selection the
    text's own colors are left out; after it they come back."""
    out, position, active, inside = [], 0, "", False
    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            active = _active_after(active, token)
            if not inside:
                out.append(token)
            continue
        selected = start <= position < end
        if selected and not inside:
            out.append(style)
        elif inside and not selected:
            out.append(RESET + active)
        inside = selected
        out.append(token)
        position += char_width(token)
    if inside:
        out.append(RESET)
    return "".join(out)


def underline_range(text, start, end, keep=""):
    """`text` with the columns from `start` to `end` underlined and in the color of the letters: what can be opened,
    under the mouse. Where the code `keep` is in use (what is selected) the colors stay."""
    out, position, active, now = [], 0, "", None  # now: what the letters of the range are being written with
    for token in _TOKEN.findall(text):
        if token.startswith("\033"):
            active = _active_after(active, token)
            if now is None:
                out.append(token)
            continue
        wanted = None
        if start <= position < end:
            wanted = (active if keep and keep in active else "") + "\033[4m"
        if wanted != now:
            out.append(RESET + (active if wanted is None else wanted))
        now = wanted
        out.append(token)
        position += char_width(token)
    return "".join(out) + (RESET if now else "")


def columns_to_index(text, column):
    """The index of the character of plain `text` that is drawn at `column`."""
    used = 0
    for index, char in enumerate(text):
        w = char_width(char)
        if column < used + max(w, 1):
            return index
        used += w
    return len(text)


def slide_offset(step, maximum, pause):
    """How far a sliding text has moved at `step`: it moves to the end (`maximum` columns), waits `pause` steps
    and comes back, again and again."""
    if maximum <= 0:
        return 0
    period = 2 * maximum + pause
    f = step % period
    if f < maximum:
        return f
    if f < maximum + pause:
        return maximum
    return period - f - 1


def clean_paste(text):
    """Clipboard text made ready for a one-line box: line breaks and tabs become spaces, invisible characters
    are removed."""
    parts = []
    for line in text.splitlines():
        line = line.replace("\t", " ")
        line = "".join(c for c in line if unicodedata.category(c) not in ("Cc", "Cf"))
        line = unicodedata.normalize("NFC", line).strip()
        if line:
            parts.append(line)
    return " ".join(parts)


def word_at(text, position):
    """(start, end) of the word at `position` (double click). Letters and digits form words; spaces and
    symbols are grouped with their own kind."""
    if not text:
        return 0, 0
    position = max(0, min(position, len(text) - 1))

    def kind(c):
        return 0 if (c.isalnum() or c == "_") else (1 if c.isspace() else 2)

    k, start, end = kind(text[position]), position, position + 1
    while start > 0 and kind(text[start - 1]) == k:
        start -= 1
    while end < len(text) and kind(text[end]) == k:
        end += 1
    return start, end


def fold(text):
    """Text for searching: lowercase and without accents."""
    decomposed = unicodedata.normalize("NFD", strip_ansi(text).casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))
