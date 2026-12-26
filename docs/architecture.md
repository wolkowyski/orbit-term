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
    cli["cli.py · app.py · home.py<br/>command line, list and project menu"] --> actions["catalog.py · actions.py<br/>one line per action"]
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
    home(["Your projects"]) --> project["A project<br/>its state and its menu"]
    home --> add["Add: a folder, all the ones<br/>inside another, or from GitHub"]
    home --> activity["Your activity"]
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

If the console cannot do full screens (`TERM=dumb`, or the output goes to a file), the same functions ask in plain
text, so no action has to know.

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

The loop sleeps until there is a key, or until the moment the screen asked for. With nothing to animate it uses no
processor.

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
| `proyectos.json` | the projects and their settings, with the last 30 copies beside it |
| `ajustes.json` | theme, language, animation |
| `recientes.json`, `abiertos.json` | last actions of each project, and when each one was opened |
| `pruebas.json` | how the last tests ended |
| `pendientes.json` | the to-do lists |
| `papelera/` | the trash |

The names are in Spanish since the first version and stay like that, so that an old list keeps working. Each file is
written to a temporary one that then takes its place, so a power cut leaves the old or the new, never half. Before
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

`tools/standalone/check.py` uses the result as a person would. The `Download` workflow runs it on Windows and Linux with
every change, and publishes both files when a tag is pushed.

## How to add something

| To add | Touch | Check |
|---|---|---|
| A technology | a line in `STACKS` and a function in `TASKS_OF`, in `orbit/stacks.py` | `tests/run.py stacks` |
| An action | its function, a line in `orbit/catalog.py`, its name in `orbit/lang/en` and `es` | `tests/run.py home texts` |
| A language | a copy of `orbit/lang/en` with the values translated | `tests/run.py texts` compares the keys and the gaps of every language |
| A theme | a file in `orbit/themes/` and its name in `themes.json` of each language | `tests/run.py looks` checks its contrast |

```bash
python tests/run.py
```

`tests/support.py` has the pretend terminal, that remembers what is drawn, and `TempRepo`, a temporary repository.
A test says what to press and looks at the screen:

```python
self.act(changes_screen.show, on_text("notes.txt"), key("enter"))
```
