# How Orbit works inside

Orbit is one Python program with no dependencies. It draws its own screens, asks Git by running `git`, and learns
what a project can do by reading its files. This page is for whoever wants to change it.

- [The parts](#the-parts)
- [The screens](#the-screens)
- [From a key to the screen](#from-a-key-to-the-screen)
- [How it knows a project](#how-it-knows-a-project)
- [Tests while they run](#tests-while-they-run)
- [What it keeps, and where](#what-it-keeps-and-where)
- [What is undone goes to the trash](#what-is-undone-goes-to-the-trash)
- [Where the time goes](#where-the-time-goes)
- [The program that is downloaded](#the-program-that-is-downloaded)
- [How to add something](#how-to-add-something)

## The parts

Each folder of `orbit/` has one job, and uses only the ones under it. The screens know nothing about Git, and `core/`
knows nothing about the screens.

```mermaid
flowchart TB
    cli["cli.py · app.py · home.py<br/>command line, first screen and project menu"] --> actions["catalog.py · actions.py<br/>one line per action"]
    actions -->|"read when it runs"| git["git/<br/>commits, branches, history, versions"]
    actions -->|"read when it runs"| project["project/<br/>run, tests, files, packages, settings"]
    git & project --> ui["ui/<br/>menus, questions, lists with a detail"]
    ui --> term["term/<br/>Windows console and Unix terminals"]
    git & project --> core["core/<br/>list of projects, trash, recents"]
    project --> stacks["stacks.py<br/>what a folder is made with"]
    ui --> texts["lang/ · themes/<br/>texts and colors, as data"]
```

An action is written as text, `"git.changes_screen:show"`, and its module is imported when it runs. That is why
having many does not make Orbit slower to open, and why the menus, `Ctrl+K` and the recent actions always agree: the
three are built from the same list.

## The screens

```mermaid
flowchart TB
    home(["Your projects"]) --> project["A project<br/>its properties and its menu"]
    home --> add["Add: a folder as it is or step by step,<br/>all the ones inside another, or from GitHub"]
    home --> activity["Your activity"]
    home --> tools["Tools: the computer, all the projects<br/>at once, the version of Orbit"]
    home --> settings["Settings of Orbit"]
    project --> run["Start · tests · commands"]
    project --> git["Git: changes, history, branches,<br/>versions, GitHub, trash"]
    project --> code["Code: files, search,<br/>TODOs, free up space"]
    project --> rest["Packages · to-do list ·<br/>open with · settings"]
    project -. "Ctrl+K, from any menu" .-> search["Search everything"]
```

A screen is a class with `render(columns, rows)`, that returns its lines, and `on_key` and `on_mouse`. When it
finishes, `run` returns its result to the function that opened it. There is no global state machine: a menu calls a
function, the function asks what it needs with `ui.ask`, `ui.confirm` or `ui.menu`, and returns.

### Where things go in the window

Orbit is used in windows of 60 columns and of 200, so no screen has fixed positions. Two modules decide, from the size
they get:

- `home_look.py`, the first screen. One card has the projects, a row for each one, and under them the properties of the
  marked one, in one or two columns. Then three cards with what else can be done, always in the same place. A card is as
  tall as what is in it, so one project does not take the window, and a list with many scrolls by itself. The logo has
  two sizes and a one-line version.
- `ui/menu_look.py`, every menu. Each section is a card that ends where its options do. It tries several ways of placing
  them, from the most comfortable (one under the other) to the most compact (side by side and, in a window of less than
  24 rows, without frames), and keeps the first one in which everything is in view. A longer list keeps its frame and
  gets a bar. The room of what can unfold, of the tallest tab and of the longest explanation is kept, so nothing jumps
  while a menu is used.

`ui/cards.py` has the frames. Buttons that do not fit are shared out between rows; nothing fixed is cut.
`tests/test_fits.py` walks through the program in 15 window sizes and two languages and fails if a row is wider than the
window.

### The same language in every screen

- **An option is next to what it is about, and near.** What is done every day is in the menu of the project, in three
  cards: working, Git and the project. A menu with many options has a tab for each kind of thing (`tabs=True`), so all of
  them are one step away and only a few are in view. There is one *See more*, the one of the properties of a project.
- **Numbers are for what is used all the time:** the projects, the menus of actions and the lists to pick one thing from
  (`numbers=True`). Typing one lights its option up before Enter chooses it. Settings, what is marked, what is found and
  the buttons have none.
- **What is done with a menu goes in a row of buttons under it:** going back, applying, adding one, marking all.
- **A name and its value are written the same everywhere:** «Theme: Graphite» (`values=True` in a menu, `panel.grid` for
  what is known of a project). A word alone, like the name of a language, says nothing.
- **Only what the name does not say is explained,** and only for the marked option, in the last row. The gray text that
  explains a whole screen goes through `ui.hint`. Each of the two has its setting.
- **A button never changes its size,** also the ones that change their name (`buttons.steady`).
- **What may take a while never stops the screen.** `ui.wait` runs it apart and, after a moment, says what is being done
  with a button to give up.
- **After opening or doing something one is where one was,** and the screen says how it went in its last row (`ui.tell`),
  instead of asking to press a key.
- **Nothing is marked until one points at it or moves.** With the mouse, only what is under it is marked; with the
  arrows, where one is, and the mouse counts for nothing until it moves or until `Esc`. What `Enter` would choose of what
  is being typed has a softer mark, because one is not there. The loop keeps which of the three is being used (`hand` in
  `ui/render.py`) and tells every screen (`mouse_mode`), so a screen only says which keys move (`moves`).
- **What does nothing now is never marked:** an option that needs another one keeps its value, in gray, and says what it
  needs. What is already chosen, like the tab in view, is not a button any more either.
- **A screen slides in when one goes deeper and out when one goes back,** and something pressed meanwhile ends the slide.
- **The only key that is always in view is F1,** at the end of the box to search or of the row of buttons, and it can be
  clicked. The help shows first the keys of the screen that is open (`keys_help`).
- **There is one box to type in,** `ui/textfield.py`, with the same keys everywhere. The one to search
  (`ui/searchbox.py`) lights up when something is typed or with a click, and a click outside lets it go.
- **Color means something.** Yellow is work to save, green is fine, red is a problem or a danger, and the color of the
  theme says where you are.
- **What is under the mouse is always marked, and nothing else,** also when a menu opens or scrolls and the mouse does
  not move: the loop tells the screen (`_point` in `ui/screen.py`). On the first screen the project that the properties
  are about keeps a softer mark.

### What the mouse does in all of them

`ui/pointer.py` works for every screen, and none of them knows about it. A screen only says in its `Frame` where things
are:

| In the `Frame` | What the mouse does |
|---|---|
| `edge`, `bars` | drags the bar (`ui/scrollbar.py`): the one of a screen longer than the window, or the ones of its lists |
| `with_way` | a click on a name of the top line goes back to that place |
| `cuts` | a text that does not fit slides while the mouse is on it |
| `zones`, `off`, `still`, `reading` | has the shape of what is under it: a hand, a bar to write or to select, a sign that it does nothing now |
| nothing | an address on the screen is a link: it asks, and opens it in the browser |

A place of a bar can be worth many lines. Moving fast goes through all of them; staying a moment before the next one
moves a single line (`Grip`), so a bar can stop wherever the wheel can. A screen that does not fit has its bar even if it
says nothing. A text that can be selected is an `Area` (`ui/selection.py`): it knows its place, so nothing is selected
from outside of it, and the wheel goes on selecting. The shape of the pointer is asked with OSC 22:
kitty, foot, Ghostty, iTerm2 and xterm know it, and the others, like Windows Terminal, take no notice. That the mouse
left the window is only said by kitty, and only with the places in pixels, so there Orbit asks for them. On Windows it is
known because the pointer goes far away without the console saying anything, and in the other terminals when another
window is used.

Going back several places needs no global state either. The session keeps where one is going (`Session.go_to`), and each
screen that would open on the way closes at once with `leave()`, as if one had pressed Esc, until the menu of that place
is reached.

### Other windows

A program can open in a terminal of its own (`project/own_terminal.py`): the one Orbit is being used in or, if it is not
known, the first of a list. It runs a small script there that says what it runs and waits for Enter at the end, so the
error of a program that fails at once can be read. The script also leaves how it ended in a temporary file, and that is
what `project/launch_screen.py` shows meanwhile: that it is running, for how long, and how it ended. It is stopped with
the signal that asks a program to end, and not with the one of Ctrl+C, that a program with a window shows as an error.
Going back from that screen forgets nothing: `project/running.py` keeps the ones that are running, and the ones that
failed until somebody clears them. `ui/dock.py` draws them over the top right of whatever screen there is. No screen
knows about it: the loop draws it last and gives it its part of the mouse and of the keyboard.
Whatever Orbit starts gets nowhere to write (`start_quietly`): terminals, editors and browsers talk about themselves,
and it would be drawn over the screen.

An option that fails does not close Orbit (`actions.safely`). It says what happened and leaves the details in
`last_error.txt`, in the data folder.

### The logo

It is pixel art (`ui/logo.py`). Each letter of the terminal holds two square pixels, its upper and its lower half, so
nothing is stretched and any font can draw it. There are two drawings, each one made for its size. The satellite moves
whole pixels around the ring, and the part of the ring behind it fades. The logo of the README is the same, with curves.

When Orbit opens (`ui/splash.py`) the ring turns alone in the middle while the projects are read, and then it goes to its
place and the letters come out of it: `rows(size, moment, arrived)` draws every step between the two.

### Colors that look the same everywhere

A person can paint the 16 colors of a terminal as they like, and two of them can end up being the same beige. So a theme
brings its own colors and paints its own background, and looks the same in every terminal. Almost all of them have the
16 million colors, also many that only say 256, so that is what they get; `color_depth` knows the exceptions, where the
colors are rounded.

Between the last letter and the edge of the window there is a strip that no program can write on. On Linux and macOS
Orbit gives the terminal the background of the theme for it, and the color of the letters for its cursor (`dress` in
`term/posix.py`), and leaves both as they were when it closes.

Two things are left to who prefers the terminal's: a setting to keep its background, and the Terminal theme, that takes
its colors. For both, the terminal is asked which ones it has (`term/answers.py`), and the ones that would not be read
move as little as needed. If it does not answer, letters and background are swapped, which is always readable.
`tests/test_readable.py` checks a contrast of 4.5 for every letter of the main screens, in every theme and over three
real palettes.

The classic console of Windows and the Linux console draw with one font. For them `ui/signs.py` replaces the signs that
font lacks.

If the console cannot do full screens (`TERM=dumb`, or the output goes to a file), the same functions ask in plain
text, so no action has to know.

### Two at the same time

Orbit can be open twice with the same data. Each one keeps a file locked while it lives (`core/instances.py`), so one
that was closed badly is never taken for open. The second one says that there is another, and can ask it to close: the
loop looks once a second. The files are read again before they are written, so one does not undo what the other changed.

## From a key to the screen

```mermaid
sequenceDiagram
    autonumber
    participant T as term/
    participant L as loop (ui/screen.py)
    participant S as a screen
    participant P as Painter (ui/render.py)

    T->>L: Key("down"), the same on every system
    L->>S: on_key(event)
    S-->>L: another row is marked
    L->>S: render(columns, rows)
    S-->>L: Frame: lines, fixed rows, focus
    L->>P: the rows that fit in the window
    P->>T: only the ones that changed
```

`Painter` compares each row with the one that is already on the terminal. Marking another option writes two rows. It
also cuts every row to the width of the window, counting an emoji as two columns, and removes any code that is not a
color, because file names, commits and the output of programs can hold codes that would move the cursor.

Some terminals draw the cursor of the text flying from one place to the next, also from where it was hidden. So a
drawing never leaves it where the last row was written. While nobody types it waits, hidden, in the box to search, and
everything between two drawings is seen at once (synchronized output). `tests/test_cursor.py` follows it.

The loop sleeps until there is a key, or until the moment the screen asked for. With nothing to animate it uses no
processor. The satellite of the logo moves three or four times a second, which takes less than 1 % of one core. The
settings can stop it, or leave the logo out of every screen.

## How it knows a project

`stacks.look(folder)` reads the names in the folder, and in the ones right inside, once. `STACKS` says which file
gives away each technology, and `TASKS_OF` has a function for each one that turns its files into tasks:

```python
Task("cargo test", ["cargo", "test"], TEST, live="cargo")
```

The kind (`START`, `TEST`, `BUILD`, `CHECK`, `INSTALL` or `OTHER`) decides where it appears. Nothing in this module runs
or draws anything. What the user chose in the project's settings goes first.

## Tests while they run

```mermaid
flowchart TB
    python["unittest and pytest<br/>with a small plugin"] -->|"@orbit {json}"| run
    cargo["cargo test"] -->|"test name ... ok"| run
    go["go test"] -->|"-json"| run
    js["Jest, Vitest, Mocha, Node"] -->|"✓ and ✗"| run
    run["LiveRun<br/>groups, results, first failure"] --> screen["live_tests.py<br/>a dot per test"]
```

The two Python plugins run with the Python of the project, so they import nothing from Orbit. If the program ends
without saying how a test went, that test counts as failed. The tools without a reader show their output as it is.

## What it keeps, and where

In `%APPDATA%\Orbit` on Windows and `~/.config/Orbit` on Linux and macOS, or wherever `ORBIT_MENU_CONFIG` says:

| File | What it has |
|---|---|
| `projects.json` | the projects and their settings, with the last 30 copies in `backups/` |
| `settings.json` | theme, language, the logo, what moves, the help texts |
| `recent.json`, `opened.json` | last actions of each project, and when each one was opened |
| `test_results.json` | how the last tests ended, and which ones failed |
| `to_do.json` | the to-do lists |
| `trash/` | the trash |

Before 2.3 these files and their keys had names in Spanish. `core/old_data.py` copies them the first time and leaves the
old ones where they were; it is the only module that knows those names. Each file is written to a temporary one that then takes its place, so a power cut leaves the old or the new, never half. Before
writing the list, Orbit reads it again and changes only what it has to: two windows can be open at once.

## What is undone goes to the trash

Everything that removes work saves it first, and stops if it could not. Files are copied whole, and commits stay
alive with a reference of their own (Git would delete them at some point). After 14 days Orbit deletes the entry.

An option that rewrites commits checks first that there is nothing half done (a merge, a rebase), says which commits
it touches, and if Git fails it leaves the repository as it was.

## Where the time goes

Almost all of it goes to starting programs: each `git` costs about 20 ms on Windows. So the rules are:

- One question to Git for the whole list, never one per row. `for-each-ref` gives every branch with its state.
- Names always with `-z`, that is, separated by a zero, because a file can have quotes or line breaks in its name.
- The state of the projects is read in the background and stays valid for 20 seconds. The list appears at once.
- The history is read 200 commits at a time, when the mark reaches the end of the list.

## The program that is downloaded

`tools/standalone/build.py` packs Orbit with a Python inside, so it opens on a computer without one. That Python is only
for Orbit, and `core/python.py` keeps the two apart:

- `own()` runs Orbit's scripts: the editor that Git opens while a commit is renamed, and the server of a plain page.
- `of_the_computer()` runs the projects: their programs, their tests and their virtual environments.

On Linux the packed program looks for libraries in its own folder. `release_libraries()` undoes that for the programs
Orbit starts, so Git and npm use the ones of the system.

PyInstaller packs what it sees imported, and the actions are named as text, so the build lists every module of Orbit by
itself. `tools/standalone/check.py` uses the result as a person would, and loads every action with the Python inside. The
`Download` workflow runs it on Windows and Linux with every change, and publishes both files when a tag is pushed.

Somebody can unpack a version over the one before, and what that one had and this one does not stays there. So nothing is
taken from a folder without looking at it: a theme without a name is of a version before 2.3.

## How to add something

| To add | Touch | Check |
|---|---|---|
| A technology | a line in `STACKS` and a function in `TASKS_OF`, in `orbit/stacks.py` | `tests/run.py stacks` |
| An action | its function, a line in `orbit/catalog.py` and its name in `orbit/lang/en` and `es`, with what it is for (`about.json`) if the name does not say it | `tests/run.py home texts readable` |
| A language | a copy of `orbit/lang/en` with the values translated | `tests/run.py texts` compares the keys and the gaps of every language |
| A theme | a file in `orbit/themes/`, with its name, and a few words about it in `themes.json` of each language | `tests/run.py readable` checks its contrast |

```bash
python tests/run.py
```

`tests/support.py` has the pretend terminal, that remembers what is drawn, and `TempRepo`, a temporary repository.
A test says what to press and looks at the screen:

```python
self.act(changes_screen.show, on_text("notes.txt"), key("enter"))
```
