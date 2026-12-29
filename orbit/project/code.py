"""Looking at the project's code: searching a text, the marks left in it (TODO, FIXME...) and what it is made of."""

import re
import time
from pathlib import Path

from orbit import actions, catalog, stacks, ui
from orbit.core import project as P
from orbit.git.runner import file_names, run
from orbit.i18n import t
from orbit.project.open_with import open_in_editor
from orbit.ui import style
from orbit.ui.menu_screen import Entry, back, item
from orbit.ui.text import cut, pad, sanitize, width

BIGGEST = 2_000_000  # bytes of a file that is still searched
MOST_FOUND = 500
MARKS = re.compile(r"(?:^|[^\w\"'`])(TODO|FIXME|HACK|XXX|BUG)\b(?:\([^)]*\))?[:\s-]+(\S.*)")


def code_menu():
    focus = None
    while True:
        ui.clear()
        rows = [
            item(str(n), t(label), danger=action_id == "code:clean", about=actions.get(action_id).about())
            for n, (action_id, label, _) in enumerate(catalog.CODE_OPTIONS, 1)
        ]
        choice = ui.menu(
            [*rows, back()], focus=focus, numbers=True, header=[style.head(P.current.name, t("code.title"))]
        )
        if choice == "0":
            return
        focus = choice
        ui.clear()
        actions.run(catalog.CODE_OPTIONS[int(choice) - 1][0])


def files():
    """The project's files (relative, with /): the ones Git would keep or, without Git, all of its own."""
    if (P.folder() / ".git").exists():
        found = file_names("ls-files", "--cached", "--others", "--exclude-standard", "--deduplicate")
        if found:
            return found
    return list(stacks.own_files(P.folder()))


def read_lines(name):
    """The lines of a text file; nothing for a picture, a program or something too big."""
    path = P.folder() / name
    try:
        if path.stat().st_size > BIGGEST:
            return []
        raw = path.read_bytes()
    except OSError:
        return []
    return [] if b"\0" in raw[:8000] else raw.decode("utf-8", "replace").splitlines()


def find(matches):
    """[(file, line number, text)] of the lines for which `matches` says something, up to MOST_FOUND."""
    found = []
    for name in files():
        for number, line in enumerate(read_lines(name), 1):
            said = matches(line)
            if said:
                found.append((name, number, said))
                if len(found) == MOST_FOUND:
                    return found
    return found


def show_places(found, title, about):
    """The places as a list; choosing one opens the editor there."""
    focus = None
    while True:
        rows, last = [], None
        for i, (name, number, text) in enumerate(found):
            if name != last:
                rows.append(Entry(label=name, title=True))
                last = name
            shown = sanitize(text.strip())
            rows.append(Entry(key=f"#{i}", label=cut(shown, 200), full=shown, extra=t("code.line", n=number)))
        choice = ui.menu(
            [*rows, back()], header=[style.head(P.current.name, title), style.gray(about), ""], focus=focus
        )
        if choice == "0":
            return
        focus = choice
        name, number, _ = found[int(choice[1:])]
        ui.clear()
        open_in_editor(P.folder() / name, number)
        ui.pause_if_unseen()
        ui.clear()


def search_text():
    text = ui.ask_text(t("code.option_search"), t("code.search_field"), [(t("code.search_hint"), "hint")])
    if not text:
        return
    exact = text != text.lower()  # with a capital, capitals matter
    wanted = text if exact else text.lower()
    ui.clear()
    found = ui.wait(
        t("code.searching"), find, lambda line: line if wanted in (line if exact else line.lower()) else None
    )
    if found is None:
        return
    if not found:
        ui.say(t("code.nothing", text=text))
        return
    about = t("code.found", n=len(found)) if len(found) < MOST_FOUND else t("code.found_many", n=MOST_FOUND)
    show_places(found, text, about)


def show_marks():
    """TODO, FIXME and the like."""

    def mark(line):
        said = MARKS.search(line)
        return f"{said.group(1)}  {said.group(2)}" if said else None

    found = ui.wait(t("code.searching"), find, mark)
    if found is None:
        return
    if not found:
        ui.say(style.green("✓ " + t("code.no_marks")))
        return
    show_places(found, t("code.option_todo"), t("code.found", n=len(found)))


# --------------------------------------------------------------------------- statistics


def languages():
    """[(language, files, lines)] the one with more lines first."""
    totals = {}
    for name in files():
        language = stacks.language_of(Path(name).name)
        if language and language not in stacks.NOT_CODE:
            lines = sum(1 for line in read_lines(name) if line.strip())
            had = totals.get(language, (0, 0))
            totals[language] = (had[0] + 1, had[1] + lines)
    return sorted(((name, *numbers) for name, numbers in totals.items()), key=lambda row: -row[2])


def bars(rows, room, color="green"):
    """Rows of (name, number) as horizontal bars."""
    top, names = max(n for _, n in rows) or 1, max(width(name) for name, _ in rows)
    size = max(10, room - names - 12)
    return [
        f"{pad(name, names)}  {style.color(color, '█' * max(1, round(n / top * size)) if n else '')} {n:,}".replace(
            ",", " "
        )
        for name, n in rows
    ]


def show_statistics():
    lines = ui.wait(t("code.counting"), statistics)
    if lines:
        ui.view(lines)
    elif lines is not None:
        ui.say(t("code.nothing_to_count"))


def statistics():
    """What the project is made of and how it was made: languages, authors, days and hours, and the files that change
    the most. The lines to show, or none."""
    lines = []

    def part(title, rows, color="green"):
        if rows:
            lines.extend([style.section(title.upper(), 72), *bars(rows, 72, color), ""])

    found = languages()
    part(t("code.stats_languages"), [(f"{name} · {n}", total) for name, n, total in found[:8]])
    log = run("log", "--no-merges", "-n", "5000", "--format=%aN%x1f%at").lines if (P.folder() / ".git").exists() else []
    commits = [
        (author, time.localtime(int(stamp)))
        for author, _, stamp in (line.partition("\x1f") for line in log)
        if stamp.isdigit()
    ]
    if commits:
        authors, days, hours = {}, [0] * 7, [0] * 8
        for author, when in commits:
            authors[author] = authors.get(author, 0) + 1
            days[when.tm_wday] += 1
            hours[when.tm_hour // 3] += 1
        part(t("code.stats_authors"), sorted(authors.items(), key=lambda a: -a[1])[:6], "cyan")
        part(t("code.stats_days"), list(zip(t("history.weekdays").split(), days, strict=True)), "yellow")
        part(
            t("code.stats_hours"), [(f"{n * 3:02}-{n * 3 + 3:02} h", total) for n, total in enumerate(hours)], "yellow"
        )
        changed = {}
        for name in run("log", "--no-merges", "-n", "1000", "--format=", "--name-only").lines:
            if name:
                changed[name] = changed.get(name, 0) + 1
        part(t("code.stats_files"), sorted(changed.items(), key=lambda f: -f[1])[:8], "cyan")
    if not lines:
        return []
    total = sum(row[2] for row in found)
    summary = t(
        "code.stats_summary",
        lines=f"{total:,}".replace(",", " "),
        files=sum(r[1] for r in found),
        commits=run("rev-list", "--count", "HEAD").out or 0,
    )
    return [summary, "", *lines]
