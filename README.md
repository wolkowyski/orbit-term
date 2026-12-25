<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg">
  <img src="docs/img/logo-light.svg" alt="Orbit" width="400">
</picture>

**Every project you have, in one terminal screen: start it, test it, save it and publish it, whatever its language.**

<a href="https://github.com/wolkowyski/orbit-term/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/wolkowyski/orbit-term/tests.yml?branch=main&style=flat-square&labelColor=171A24&color=9ECE6A&label=tests" alt="tests"></a>
<a href="https://github.com/wolkowyski/orbit-term/releases/latest"><img src="https://img.shields.io/github/v/release/wolkowyski/orbit-term?style=flat-square&labelColor=171A24&color=7DCFFF&label=version" alt="version"></a>
<img src="https://img.shields.io/badge/Python-3.11%2B-E0AF68?style=flat-square&labelColor=171A24&logo=python&logoColor=white" alt="Python: 3.11+">
<img src="https://img.shields.io/badge/dependencies-none-9ECE6A?style=flat-square&labelColor=171A24" alt="dependencies: none">
<img src="https://img.shields.io/badge/works%20on-Windows%20%C2%B7%20Linux%20%C2%B7%20macOS-7AA2F7?style=flat-square&labelColor=171A24" alt="works on: Windows · Linux · macOS">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8B93A7?style=flat-square&labelColor=171A24" alt="license: MIT"></a>

**English** | [Español](README.es.md)

[How it works](#it-already-knows-your-project) &nbsp;|&nbsp; [Tests](#tests-one-by-one-while-they-run) &nbsp;|&nbsp; [Git](#git-with-a-way-back) &nbsp;|&nbsp; [Install](#install) &nbsp;|&nbsp; [Command line](#without-opening-it) &nbsp;|&nbsp; [Themes](#ten-themes)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/img/en/tour-still.webp">
  <img src="docs/img/en/tour.webp" alt="Orbit opens with its list of projects. One is found by typing, its board shows changes, tests and activity, then come the unsaved changes and the history" width="100%">
</picture>

<sub>The real program with made-up projects. It is not sped up. You can open the same ones with <code>python tools/demo.py</code>.</sub>

</div>

| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/any-dark.svg"><img src="docs/img/icons/any-light.svg" alt="" width="36"></picture><br>Any language | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/calm-dark.svg"><img src="docs/img/icons/calm-light.svg" alt="" width="36"></picture><br>Nothing gets lost | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/light-dark.svg"><img src="docs/img/icons/light-light.svg" alt="" width="36"></picture><br>Light |
|---|---|---|
| It reads the files your project already has, like `package.json` or `Cargo.toml`, and knows how to start it, test it and build it. There is nothing to set up. | The files, commits and branches you undo or delete stay in a trash for 14 days. Dangerous actions ask you to type a word first. | Only Python, with no other package. It opens in 93 ms, and reads your projects while you choose. |

Each project starts in its own way. After a month away from one, it is hard to remember whether it was `npm run dev`, `cargo run` or a script, and what was left half done. Orbit puts all of them on one screen with their state, and gives each one the same menu.

## It already knows your project

<img src="docs/img/en/how.svg" alt="package.json, pyproject.toml, Cargo.toml, go.mod, pom.xml and compose.yaml go into Orbit, and come out as the same five tasks: start, tests, build, check and install" width="100%">

A repository with a `backend` and a `frontend` gets the tasks of both. If Orbit guesses wrong, you choose the command in Settings or add your own. For Python, it uses the project's virtual environment by itself.

<details>
<summary>The 19 technologies it recognizes</summary>

| Technology | It looks for |
|---|---|
| Python | `pyproject.toml`, `requirements.txt`, `main.py`, `manage.py`, pytest or unittest, uv, Poetry, poe, pdm |
| Node.js | the scripts of `package.json`, with npm, pnpm, Yarn or Bun, whichever the project uses |
| Rust, Go, Zig, Swift | `Cargo.toml`, `go.mod` (and each `cmd/`), `build.zig`, `Package.swift` |
| Java and Kotlin | `pom.xml`, `build.gradle`, Spring Boot, and the `mvnw` or `gradlew` of the project |
| .NET, PHP, Ruby, Elixir, Dart | `*.csproj`, `composer.json`, Laravel, `Gemfile`, Rails, `mix.exs`, Phoenix, `pubspec.yaml`, Flutter |
| Deno, C and C++ | the tasks of `deno.json`, `CMakeLists.txt` |
| Make, just, Docker Compose | the targets of the `Makefile`, the recipes of the `justfile`, `compose.yaml` |
| A page | `index.html`: it serves it and opens the browser |

Without any of those files, it says which language most of the code is in, and the rest of the menu works the same.

</details>

## Tests, one by one, while they run

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/img/en/tests-still.webp">
  <img src="docs/img/en/tests.webp" alt="141 tests of five files fill rows of dots while they run. One turns red, and its name, the reason and the line appear under the list" width="100%">
</picture>

<sub>141 real tests in about four seconds, with a failure on purpose.</sub>

Each file is a row and each test a dot. When one fails you see why and in which line, and you can open it in your editor or run only that one again. It works with unittest, pytest, `cargo test`, `go test`, Jest, Vitest, Mocha and `node --test`. With any other tool you see its output as it comes.

## Git, with a way back

<img src="docs/img/en/states.svg" alt="Unsaved work can be put aside, committed or undone. What is undone or deleted goes to Orbit's trash for 14 days, and comes back from there. Commits are uploaded to GitHub and brought back" width="100%">

The Git menu says what it is going to do in plain words, and shows the commits or files involved before doing it.

| | |
|---|---|
| <img src="docs/img/en/changes.webp" alt="Two changed files marked, with the diff of the first one beside them" width="100%"><br>**Pick what goes into the commit.** Mark files, see what changed in each one, and save or undo only those. | <img src="docs/img/en/history.webp" alt="The history with a branch drawn as rails, a timeline on top and the detail of a commit" width="100%"><br>**The history, drawn.** Branches as rails, versions and what is not uploaded yet. From here you go back to any commit. |

There is more in the menu: merging with the conflicts solved file by file, renaming old commits, recovering deleted ones, putting changes aside for later, and searching commits by message, code or person. With [GitHub CLI](https://cli.github.com) installed, it also lists pull requests, issues and the checks of the last commits.

**Publishing a version** takes three keys. Orbit proposes the number from what changed, writes it in the file where your project keeps it, adds the notes to `CHANGELOG.md` if there is one, and makes the commit and the tag.

## Everything else in a project

<img src="docs/img/en/home.webp" alt="The list of projects with the technology, branch, unsaved changes, commits to upload, last commit and activity of each one" width="100%">

The first screen answers what you left half done: unsaved changes, commits that are not uploaded, tests that failed. Type part of a name or a language to filter, and `Ctrl+K` finds any project, action or setting.

| | |
|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/files-dark.svg"><img src="docs/img/icons/files-light.svg" alt="" width="28"></picture> **Files** | Browse with a preview, or find any file with a few letters of its path. Search a text or list the TODOs, and open the editor at that line. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/packages-dark.svg"><img src="docs/img/icons/packages-light.svg" alt="" width="28"></picture> **Packages** | See which ones have a new version, mark them and update them. For npm, pip, Cargo, Go, Composer, Bundler and others. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/commands-dark.svg"><img src="docs/img/icons/commands-light.svg" alt="" width="28"></picture> **Commands** | Everything your project can run, plus the commands you add. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/clean-dark.svg"><img src="docs/img/icons/clean-light.svg" alt="" width="28"></picture> **Free up space** | Finds caches, builds and `node_modules` with their size. Only what your tools can make again, never a file that Git keeps. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/activity-dark.svg"><img src="docs/img/icons/activity-light.svg" alt="" width="28"></picture> **Your activity** | A year of your commits in all your projects, day by day. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/notes-dark.svg"><img src="docs/img/icons/notes-light.svg" alt="" width="28"></picture> **To-do list** | A short list per project, kept outside the repository. |

| | |
|---|---|
| <img src="docs/img/en/activity.webp" alt="A map of a year of commits, and under it the commits of the marked day in each project" width="100%"><br>**Your activity.** What you did each day, in all your projects. | <img src="docs/img/en/files.webp" alt="The file explorer with a file found by typing, and its code beside it" width="100%"><br>**The files.** A few letters are enough to find one. |
| <img src="docs/img/en/project.webp" alt="The board of a project: changes, tests, last commit, GitHub and a map of twelve weeks, with the menu under it" width="100%"><br>**A project.** Its state on top, and the same menu for all of them. | <img src="docs/img/en/release.webp" alt="The window that publishes version 1.5.0, with what is new and what was fixed" width="100%"><br>**A new version.** The notes come from your commits. |

## Install

You need Python 3.11 or newer. Git is optional: without it, everything but its menu works.

```bash
pipx install git+https://github.com/wolkowyski/orbit-term
orbit
```

With [uv](https://docs.astral.sh/uv/), `uv tool install git+https://github.com/wolkowyski/orbit-term`. Without installing anything:

```bash
git clone https://github.com/wolkowyski/orbit-term.git
cd orbit-term
python main.py
```

The first time, choose **Search a folder** and Orbit adds every project it finds inside. It speaks English and Spanish, by default the language of your computer.

It works with the mouse or the keyboard:

| Key | What it does |
|---|---|
| Arrows and `Enter`, or a number and `Enter` | choose |
| Any word | filter the list |
| `Ctrl+K` | find any action, setting or project |
| `Ctrl+F` on the list | mark a favorite |
| `Shift` and the arrows | scroll what is beside a list |
| `Esc` | clear what you typed, or go back |
| `F1` | all the keys |

## Without opening it

```bash
orbit                    # the list of projects
orbit solar              # opens the project that starts like that
orbit solar --run        # starts it here, without opening Orbit
orbit solar --run lint   # one of its tasks
orbit --test             # the tests of the project of this folder
orbit --list             # every project with its state
orbit --add              # adds this folder
```

`--run` and `--test` end with the code of the program, so they can be used in a script.

## Ten themes

<img src="docs/img/themes.webp" alt="The board of a project in six themes: Night, Light, Ember, Forest, Sakura and Amber" width="100%">

You choose them in Settings, and the screen changes as you go through the list. All have a contrast of 4.5 or more, and `NO_COLOR` is respected. A theme is a file of colors in `orbit/themes/`.

## Faster than version 1

<img src="docs/img/en/speed.svg" alt="Milliseconds before and after: open Orbit 148 and 93, list 60 branches 3132 and 47, open the history 572 and 88, find deleted commits 4193 and 38, open a project 228 and 125" width="100%">

<details>
<summary>How it was measured</summary>

The same computer (Ryzen 5 7600, Windows 11, Python 3.14) and the same work in both versions, run in turns, and the median of all the runs. "Open Orbit" goes from the process to the first drawn list, and 20 of those milliseconds are Python itself. The other four use a made-up repository with 51,000 commits, 60 branches and 165 entries in its reflog.

Version 1 asked Git once per branch and once per commit; version 2 asks once. It also drew the whole screen for every key, and now it writes only the rows that changed.

</details>

## What it is not for

Orbit does not replace your editor, and it is not a full Git client: for a complex rebase or a line-by-line commit, use Git itself or something like [lazygit](https://github.com/jesseduffield/lazygit). It does not deploy anything either. And it only sees the projects on this computer.

## How it is made

Only the standard library: no framework draws the screens. [docs/architecture.md](docs/architecture.md) explains the parts, with diagrams, and where to touch to add a technology, an action, a language or a theme.

```bash
python tests/run.py          # all the tests, several files at a time
python tests/run.py sync     # one file
python tools/demo.py         # Orbit with made-up projects
```

There are more than 340 tests. They press keys and click on a pretend terminal, and use temporary repositories: they never touch yours. They run on Windows, Linux and macOS with every change.

Your list of projects and settings are in your user's configuration folder (`%APPDATA%\Orbit` on Windows, `~/.config/Orbit` on Linux and macOS), never inside a project. Orbit sends nothing anywhere: the only connections are the ones Git, `gh` or your package manager make when you ask for them.

## Where it comes from

Orbit started as **Pykito Menu**, a terminal menu for Python projects by [disruptedtag](https://github.com/disruptedtag). What was set up with that name still works.

[MIT](LICENSE) © Braian Leonel Wolkowyski
