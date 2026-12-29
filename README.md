<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg"><img src="docs/img/logo-light.svg" alt="Orbit" width="360"></picture>

# Orbit: all your projects in one terminal

**Start, test, commit and publish any project, whatever its language.**

Orbit reads the files each project already has and gives all of them the same menu.<br>It runs in the terminal, with the mouse or the keyboard, on Windows, Linux and macOS.

<a href="https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-windows-x64.zip"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/en/download-windows-dark.svg"><img src="docs/img/en/download-windows-light.svg" alt="Download for Windows" height="46"></picture></a>
<a href="https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-linux-x64.tar.gz"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/en/download-linux-dark.svg"><img src="docs/img/en/download-linux-light.svg" alt="Download for Linux" height="46"></picture></a>

<a href="https://github.com/wolkowyski/orbit-term/releases/latest"><img src="https://img.shields.io/github/v/release/wolkowyski/orbit-term?style=flat-square&color=2f81f7&label=version" alt="version"></a>
<a href="https://github.com/wolkowyski/orbit-term/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/wolkowyski/orbit-term/tests.yml?branch=main&style=flat-square&label=tests" alt="tests"></a>
<img src="https://img.shields.io/badge/dependencies-none-3fb950?style=flat-square" alt="dependencies: none">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-6e7681?style=flat-square" alt="license: MIT"></a>

<img src="https://img.shields.io/badge/Python%203.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
<img src="https://img.shields.io/badge/Git-F05032?style=flat-square&logo=git&logoColor=white" alt="Git">
<img src="https://img.shields.io/badge/GitHub%20CLI-444444?style=flat-square&logo=github&logoColor=white" alt="GitHub CLI">
<img src="https://img.shields.io/badge/Windows-0078D4?style=flat-square" alt="Windows">
<img src="https://img.shields.io/badge/Linux-444444?style=flat-square&logo=linux&logoColor=white" alt="Linux">
<img src="https://img.shields.io/badge/macOS-444444?style=flat-square&logo=apple&logoColor=white" alt="macOS">
<img src="https://img.shields.io/badge/Ruff-444444?style=flat-square&logo=ruff&logoColor=white" alt="Ruff">
<img src="https://img.shields.io/badge/PyInstaller-4B6A88?style=flat-square" alt="PyInstaller">
<img src="https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions">

**English** · [Español](README.es.md)

[The problem](#-the-problem) &nbsp;·&nbsp;
[What it does](#-what-it-does) &nbsp;·&nbsp;
[Installation](#-installation) &nbsp;·&nbsp;
[Features](#-features) &nbsp;·&nbsp;
[Keys](#-keys) &nbsp;·&nbsp;
[Command line](#-command-line) &nbsp;·&nbsp;
[Questions](#-questions)

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/tour-phone.webp">
  <img src="docs/img/en/tour.webp" alt="Orbit opens, a project is found by typing, then come its changes and its history" width="100%">
</picture>

<sub>Find a project, see what changed, look at its history.</sub>

</div>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/problem-dark.svg"><img src="docs/img/icons/problem-light.svg" alt="" width="26" align="absmiddle"></picture> The problem

| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/terminal-dark.svg"><img src="docs/img/icons/terminal-light.svg" alt="" width="36" align="absmiddle"></picture><br>Each project starts in its own way | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/folder-dark.svg"><img src="docs/img/icons/folder-light.svg" alt="" width="36" align="absmiddle"></picture><br>Work is left half done | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/branch-dark.svg"><img src="docs/img/icons/branch-light.svg" alt="" width="36" align="absmiddle"></picture><br>Going back with Git is risky |
|:---:|:---:|:---:|
| <code>npm run dev</code> in one, <code>cargo run</code> in another, a script in the next. After a month away you have to look it up again. | Changes without a commit, commits that were never uploaded, a test that fails. With many folders, it is hard to remember where. | Undoing changes or returning to an old commit deletes things, and the command does not say which ones. |

An editor helps with the project that is open. Orbit is for the moment before that: choosing what to work on, seeing how it was left, and doing the usual things without remembering how each project does them.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/what-dark.svg"><img src="docs/img/icons/what-light.svg" alt="" width="26" align="absmiddle"></picture> What it does

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/how-phone.svg">
  <img src="docs/img/en/how.svg" alt="package.json, Cargo.toml, go.mod and others go into Orbit and come out as the same five tasks" width="100%">
</picture>

There is nothing to set up. A `package.json` says how a Node.js project starts and how it is tested, and a `Cargo.toml` says the same for Rust. Orbit reads those files and turns them into a menu with the same five options: start, tests, build, check and install.

If a repository has a `backend` and a `frontend`, it finds the tasks of both. For Python it uses the virtual environment of the project by itself. When it chooses the wrong command, you pick another one in the settings of the project or add your own.

<details>
<summary><b>The 19 technologies it recognizes</b></summary>

| Technology | It looks for |
|---|---|
| Python | `pyproject.toml`, `requirements.txt`, `main.py`, `manage.py`, pytest or unittest, uv, Poetry, poe, pdm |
| Node.js | the scripts of `package.json`, with npm, pnpm, Yarn or Bun, whichever the project uses |
| Rust, Go, Zig, Swift | `Cargo.toml`, `go.mod` (and each `cmd/`), `build.zig`, `Package.swift` |
| Java and Kotlin | `pom.xml`, `build.gradle`, Spring Boot, and the `mvnw` or `gradlew` of the project |
| .NET, PHP, Ruby, Elixir, Dart | `*.csproj`, `composer.json`, Laravel, `Gemfile`, Rails, `mix.exs`, Phoenix, `pubspec.yaml`, Flutter |
| Deno, C and C++ | the tasks of `deno.json`, `CMakeLists.txt` |
| Make, just, Docker Compose | the targets of the `Makefile`, the recipes of the `justfile`, `compose.yaml` |
| A web page | `index.html`: it serves it and opens the browser |

Without any of those files, it says which language most of the code is in, and the rest of the menu works the same.

</details>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/install-dark.svg"><img src="docs/img/icons/install-light.svg" alt="" width="26" align="absmiddle"></picture> Installation

<details open>
<summary><b>Windows</b></summary>

Download [orbit-windows-x64.zip](https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-windows-x64.zip), unzip it and open `orbit.exe`. You do not need Python.

It is not signed, so the first time Windows may show a warning: choose *More info → Run anyway*. The SHA-256 sum of each file is in [Releases](https://github.com/wolkowyski/orbit-term/releases/latest).

To have it as a command in any terminal, with Python 3.11 or newer:

```powershell
py -m pip install --user pipx
py -m pipx install git+https://github.com/wolkowyski/orbit-term
py -m pipx ensurepath
```

</details>

<details>
<summary><b>Linux</b></summary>

You do not need Python.

```bash
curl -LO https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-linux-x64.tar.gz
tar xzf orbit-linux-x64.tar.gz
./orbit-linux-x64/orbit
```

To have it as a command, link it from a folder of your `PATH`:

```bash
mkdir -p ~/.local/bin
ln -s "$PWD/orbit-linux-x64/orbit" ~/.local/bin/orbit
```

It is for 64-bit PCs with glibc 2.35 or newer. Every change is tested on Ubuntu 22.04 and Debian 12. On others, `pipx install git+https://github.com/wolkowyski/orbit-term` works with Python 3.11.

</details>

<details>
<summary><b>macOS</b></summary>

```bash
brew install pipx
pipx install git+https://github.com/wolkowyski/orbit-term
```

</details>

<details>
<summary><b>From the source code</b></summary>

```bash
git clone https://github.com/wolkowyski/orbit-term.git
cd orbit-term
python main.py
```

</details>

The first time, choose **Search a folder** and Orbit adds every project it finds inside. It speaks English and Spanish, and starts in the language of your computer. Git is optional: without it, everything but its menu works.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/features-dark.svg"><img src="docs/img/icons/features-light.svg" alt="" width="26" align="absmiddle"></picture> Features

### What did I leave half done?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/home-phone.webp">
  <img src="docs/img/en/home.webp" alt="The first screen: the logo, seven projects with how each one is, the properties of the marked one under them, and what else can be done" width="100%">
</picture>

The first screen says how each project is: what it is made with, its branch, the changes without a commit, the commits you have not uploaded and whether the last tests failed. The ones you opened last go first. Under the list are the properties of the marked one: its last commit, a bar for each of its last twelve weeks, how it starts and where it is. Type part of a name or a language to filter, and `Ctrl+K` finds any project, action or setting.

### What can I do with this one?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/project-phone.webp">
  <img src="docs/img/en/project.webp" alt="The menu of a project: twelve options in three cards, for working, for Git and for the project, and its properties" width="100%">
</picture>

Every project opens with the same menu, and each option says which command it runs. The numbers do not change, so after a few days `1` and `Enter` start any of them. In a small window the menu rearranges itself instead of being cut.

A program can also open in a terminal of its own. Go back or close Orbit whenever you want: the program goes on. Meanwhile every screen has at its top right how many are running, and with the mouse there (or with `F2`) you see for how long and can end them. One that fails stays there in red until you clear it.

### Which test failed, and where?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/tests-phone.webp">
  <img src="docs/img/en/tests.webp" alt="141 tests fill rows of dots. One turns red, and its reason and line appear" width="100%">
</picture>

Each file is a row and each test a dot that turns green or red while they run. When one fails, the reason and the line appear below the list, to copy them, open the test in your editor or run again only the ones that failed.

At the end, *One by one* has the ones that failed, the ones that passed, or all of them together, each one with its error and its code.

It understands unittest, pytest, `cargo test`, `go test`, Jest, Vitest, Mocha and `node --test`. With any other tool you see its output as it comes.

### Which Git command was it?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/git-phone.webp">
  <img src="docs/img/en/git.webp" alt="The Git menu, with a tab for each kind of thing: changes, history, branches, GitHub, versions and the repository" width="100%">
</picture>

There is none to remember. The options are written as what you want to do, and the ones that can lose work are in red. Saving, uploading and bringing changes are in the menu of the project, and the other options are here, with a tab for each kind of thing. On top is how the repository is, and a button proposes what is left: saving, uploading or bringing.

### What goes into this commit?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/changes-phone.webp">
  <img src="docs/img/en/changes.webp" alt="Two changed files marked, with the diff of the first one" width="100%">
</picture>

The files are on the left and what changed in the marked one is on the right. Mark the ones you want with the space bar, and commit or undo only those. If a merge leaves conflicts, Orbit goes through them file by file.

### How do I go back?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/history-phone.webp">
  <img src="docs/img/en/history.webp" alt="The history with a branch drawn as rails and a timeline on top" width="100%">
</picture>

The history draws the branches as rails, with the versions and the commits you have not uploaded. Choose one and press `V`: Orbit leaves the project as it was then, in a new commit, so you can also come back.

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/states-phone.svg">
  <img src="docs/img/en/states.svg" alt="Unsaved work can be put aside, committed or undone. What is undone goes to the trash and comes back from there" width="100%">
</picture>

Before deleting anything, Orbit saves a copy. The files, commits and branches you undo or delete stay in its trash for 14 days, and an action that cannot be undone asks you to type a word first.

### What is new in this version?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/release-phone.webp">
  <img src="docs/img/en/release.webp" alt="The window that publishes version 1.5.0, with what is new and what was fixed" width="100%">
</picture>

Orbit proposes the number from your commits, writes it where the project keeps it and prepares the notes. If there is a `CHANGELOG.md`, it adds them there too. Then it makes the commit and the tag, and uploads them if you want.

### Where was that file?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/en/files-phone.webp">
  <img src="docs/img/en/files.webp" alt="The file explorer with a file found by typing, and its code beside it" width="100%">
</picture>

A few letters of the path are enough. The code appears beside the list, in the colors of its language, and `Enter` opens it in your editor. The same menu searches a text in the whole project and lists the TODOs.

### And also

<table><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/packages-dark.svg"><img src="docs/img/icons/packages-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Packages</b></td><td>Add one seeing first what it is, remove the ones you mark, and update the ones that are out of date.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/github-dark.svg"><img src="docs/img/icons/github-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>GitHub</b></td><td>Pull requests, issues and checks, with GitHub CLI installed.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/clean-dark.svg"><img src="docs/img/icons/clean-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Free&nbsp;up&nbsp;space</b></td><td>Finds caches, builds and <code>node_modules</code>, with their size. It never touches a file that Git keeps.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/activity-dark.svg"><img src="docs/img/icons/activity-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Your&nbsp;activity</b></td><td>A year of commits in all your projects, day by day.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/notes-dark.svg"><img src="docs/img/icons/notes-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>To-do&nbsp;list</b></td><td>What is left and what is done in each project, kept outside the repository.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/dev-dark.svg"><img src="docs/img/icons/dev-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Tools</b></td><td>Which program has each port, what is new on GitHub in all your projects, how much space they can free, and whether Orbit has a new version.</td></tr></table>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/keys-dark.svg"><img src="docs/img/icons/keys-light.svg" alt="" width="26" align="absmiddle"></picture> Keys

Everything can be done with the mouse too: the bars are dragged (slowly, line by line), a click on a name of the top line goes back to that place, and a click on an address opens it in the browser, after asking.

| Key | What it does |
|---|---|
| Arrows and `Enter`, or a number and `Enter` | choose; left and right go to the next column or tab |
| Any word | filter the list; the box has the keys of any other: `Ctrl` with the arrows, `Ctrl+A`, `Ctrl+Z`… |
| `Tab` | go to the buttons, or to the next tab |
| `Ctrl+K` | find any action, setting or project |
| `Ctrl+F` on the list | mark a favorite |
| `Shift` and the arrows, or the wheel | scroll what is beside a list |
| `Esc` | clear what you typed, go back to the mouse, or leave the screen |
| `F2` | the programs that are running |
| `F1` | all the keys |

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/terminal-dark.svg"><img src="docs/img/icons/terminal-light.svg" alt="" width="26" align="absmiddle"></picture> Command line

For the times you do not need the screen. `--run` and `--test` end with the code of the program, so they also work inside a script.

```bash
orbit solar              # open a project
orbit solar --run        # start it here, without opening Orbit
orbit solar --run lint   # one of its tasks
orbit --test             # the tests of this folder
orbit --list             # every project, with its state
orbit --add              # add this folder
```

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/themes-dark.svg"><img src="docs/img/icons/themes-light.svg" alt="" width="26" align="absmiddle"></picture> Themes

<img src="docs/img/themes.webp" alt="The first screen in six themes: Graphite, Night, Light, Ember, Forest and Sakura" width="100%">

There are twelve. Choosing one shows it on the whole screen, and *Apply* keeps it. They look the same in every terminal, because Orbit paints its own colors and its own background; if you prefer to see yours behind, that can be turned off in the settings, and the Terminal theme uses the colors of your terminal. All have a contrast of 4.5 or more, and `NO_COLOR` is respected. If yours shows odd colors, `ORBIT_COLORS=256` uses fewer. A theme is a file of colors, so you can write your own.<br><br>The settings can also leave out the logo, the animations or the help texts.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/how-dark.svg"><img src="docs/img/icons/how-light.svg" alt="" width="26" align="absmiddle"></picture> How it is made

Orbit is written in Python with its standard library only. It draws the screens itself, asks Git by running `git`, and learns what a project can do by reading its files.

It opens in about a tenth of a second. Your projects are read in the background, and each key writes only the lines that changed. In a repository with 51,000 commits and 60 branches, the history opens in 88 ms and the list of branches in 47 ms.

<details>
<summary><b>How it was measured</b></summary>

On a Ryzen 5 7600 with Windows 11 and Python 3.14, with a made-up repository. Each number is the median of several runs, from the key to the drawn screen.

</details>

[docs/architecture.md](docs/architecture.md) has the diagrams of each part, and where to touch to add a technology, an action, a language or a theme.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/questions-dark.svg"><img src="docs/img/icons/questions-light.svg" alt="" width="26" align="absmiddle"></picture> Questions

<details>
<summary><b>Does it write anything inside my projects?</b></summary>

Only what you ask for, like a commit or a new version number. Your list and your settings are in your user folder: `%APPDATA%\Orbit` on Windows, `~/.config/Orbit` on Linux and macOS.

</details>

<details>
<summary><b>Does it send anything?</b></summary>

No. The only connections are the ones Git, `gh` or your package manager make when you ask for them.

</details>

<details>
<summary><b>How do I update it, or remove it?</b></summary>

To update, download it again and unpack it in the same place; your list and your settings are kept. With pipx, `pipx upgrade orbit-term`. To remove it, delete its folder and the one of the settings.

</details>

<details>
<summary><b>Does it replace my editor or lazygit?</b></summary>

No. For a complex rebase or a line-by-line commit, use Git itself or something like [lazygit](https://github.com/jesseduffield/lazygit).

</details>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/dev-dark.svg"><img src="docs/img/icons/dev-light.svg" alt="" width="26" align="absmiddle"></picture> Contributing

```bash
python tests/run.py      # all the tests, several files at a time
python tools/demo.py     # Orbit with seven made-up projects
```

The tests press keys and click on a pretend terminal, and use temporary repositories: they never touch yours. They run on Windows, Linux and macOS with every change. If something fails or a technology is missing, [open an issue](https://github.com/wolkowyski/orbit-term/issues).

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/license-dark.svg"><img src="docs/img/icons/license-light.svg" alt="" width="26" align="absmiddle"></picture> License

[MIT](LICENSE) © Braian Leonel Wolkowyski

Orbit started as **Pykito Menu**, a terminal menu for Python projects by [disruptedtag](https://github.com/disruptedtag), and what was set up with that name still works. The download includes Python, under the [PSF License](https://docs.python.org/3/license.html).

<sub>The pictures show the real program with made-up projects, at its real speed.</sub>
