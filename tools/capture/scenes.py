"""Draws the menu's screens into pictures for the README (and for comparing looks). From the menu's folder:

    python tools/capture/scenes.py docs/img           the pictures (needs Pillow)
    python tools/capture/scenes.py docs/img --gif     also the animated tour

It runs the real menu on a fake terminal with a demo project in a temporary folder: nothing of yours is used."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tools" / "tests"), str(HERE)]

import support  # noqa: E402  (temporary home, fake terminal)
from screen import ColorScreen, replace_text, to_image, to_svg  # noqa: E402

from orbit import app, i18n  # noqa: E402
from orbit.core import preferences, store, test_results  # noqa: E402
from orbit.ui import style  # noqa: E402
from orbit.ui.render import Painter  # noqa: E402
from orbit.ui.screen import run  # noqa: E402

COLUMNS, ROWS = 100, 34


class CaptureTerminal(support.FakeTerminal):
    def __init__(self, script, columns=COLUMNS, rows=ROWS):
        super().__init__(script, columns, rows)
        self.color = ColorScreen(columns, rows)
        self.shots = {}
        self.tour = []

    def write(self, data):
        super().write(data)
        self.color.feed(data)


def snap(name):
    """A script step that keeps a copy of the screen as it is now."""
    def step(terminal):
        terminal.shots[name] = tidy(terminal.color.clone())
        return []
    return step


DEMO_PATH = "D:/Proyectos/Cancionero"
_paths = []


def tidy(screen):
    for path in _paths:
        replace_text(screen, path, DEMO_PATH)
    replace_text(screen, str(store.data_folder()), "C:/Users/demo/AppData/Roaming/Orbit")
    return screen


def _commit_on(repo, day, name, content, message):
    """A commit dated `day` days ago (at a time of the afternoon), so the activity map has something to show."""
    import os
    import subprocess
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - day * 86400 - 3600 * (day % 5)))
    repo.write(name, content)
    repo.git("add", "--", name)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo.path, check=True,
                   env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})


def demo_project():
    """«Cancionero»: some weeks of work, a branch that was merged, a version tag, two commits not uploaded to
    its server (a bare repository in a temporary folder) and the last test runs."""
    repo = support.TempRepo()
    days = [80, 78, 74, 73, 66, 60, 59, 58, 52, 45, 44, 38, 31, 30, 29, 24, 17, 16, 15, 10, 9, 8, 3, 2]
    for n, day in enumerate(days):
        _commit_on(repo, day, "notas.txt", f"{n}\n", f"Avance {n + 1} del cancionero")
    _commit_on(repo, 2, "app/core/constants.py", 'APP_VERSION = "1.4.0"\n', "Versión 1.4.0")
    repo.git("tag", "v1.4.0")
    repo.git("checkout", "-q", "-b", "acordes")
    _commit_on(repo, 1, "app/acordes.py", "ACORDES = []\n", "Diagramas de acordes")
    _commit_on(repo, 1, "app/acordes.py", "ACORDES = ['La', 'Re']\n", "Acordes en pantalla completa")
    repo.git("checkout", "-q", "main")
    _commit_on(repo, 1, "app/main.py", "print('hola')\n", "Pantalla de inicio más rápida")
    import subprocess
    subprocess.run(["git", "merge", "-q", "--no-edit", "-m", "Fusionar la rama 'acordes'", "acordes"],
                   cwd=repo.path, check=True)
    server = support.TempRepo(init=False)
    repo.git("init", "-q", "--bare", str(server.path))
    repo.git("remote", "add", "origin", str(server.path))
    repo.git("push", "-q", "-u", "origin", "main", "v1.4.0")
    _commit_on(repo, 0, "app/main.py", "print('hola de nuevo')\n", "Buscar canciones por tono")
    _commit_on(repo, 0, "README.md", "# Cancionero\n", "README con capturas")
    (repo.path / "tools" / "tests").mkdir(parents=True)
    repo.write("app/main.py", "print('hola otra vez')\n")
    repo.write("app/login.py", "# nuevo\n")
    _paths.append(str(repo.path))
    _paths.append(str(server.path))
    project = store.new_project("Cancionero", repo.path)
    store.save([project, store.new_project("Mi web", repo.path), store.new_project("Bot de Discord", repo.path)])
    for hours, passed in ((90, True), (70, True), (50, False), (30, True), (20, True), (5, True), (2, True)):
        test_results.remember(str(repo.path), passed, time.time() - hours * 3600)
    return repo


def live_tests_screen():
    """The live tests of Herramientas, caught in the middle of a run with one failure."""
    import json
    import queue

    from orbit.project import live_tests
    from orbit.project import test_report as R
    counts = {"piezas": 24, "busqueda": 9, "raton": 18, "pantallas": 14, "git": 33, "navegacion": 12,
              "papelera": 9, "github": 11, "apariencia": 31}
    done = {"piezas": 24, "busqueda": 9, "raton": 18, "pantallas": 14, "git": 33, "navegacion": 7}
    source = queue.Queue()
    groups = [{"key": k, "name": R.group_name(k), "count": n} for k, n in counts.items()]
    source.put((live_tests.PREFIX + json.dumps({"kind": "plan", "groups": groups}), True))
    for key, n in done.items():
        for i in range(n):
            event = {"kind": "result", "id": f"{key}.{i}", "group": key, "outcome": "ok"}
            if key == "git" and i == 20:
                event.update(outcome="fail", description=i18n.t("tests.descriptions.test_sync.SyncTests."
                                                                 "test_both_sides_changed_are_joined"),
                             reason=i18n.t("tests.reason_not_on_screen", text="Listo: la rama main está al día"),
                             file="tools/tests/test_sync.py", line=83)
            source.put((live_tests.PREFIX + json.dumps(event), True))
    screen = live_tests.LiveTestsScreen(i18n.t("tools.running_all").rstrip("."), source)
    screen.tick(0)
    screen.run.started = time.monotonic() - 9
    terminal = CaptureTerminal([])
    painter = Painter(terminal)
    frame = screen.render(COLUMNS, ROWS)
    painter.paint(frame.lines)
    return tidy(terminal.color.clone())


def background():
    return (style.read_theme(style.theme()).get("base") or {}).get("bg")


def run_app(script, theme="clasico"):
    preferences.load()
    preferences.set("tema", theme)
    terminal = CaptureTerminal(script)
    try:
        app.main(terminal_factory=lambda: terminal)
    except support.ScriptExhausted:
        pass
    return terminal


def pick(number):
    return [support.char(number), support.enter()]


def splash_frames(fps=15, seconds=2.4, logo=None, columns=COLUMNS, rows=ROWS):
    """The opening animation, frame by frame, with a clock that moves only when we say."""
    from orbit.ui.splash import Splash
    clock = [0.0]
    frames = []
    terminal = CaptureTerminal([], columns, rows)
    splash = Splash(logo=logo)

    def read(timeout=None):
        frames.append(terminal.color.clone())
        clock[0] += 1 / fps
        if clock[0] > seconds:
            splash.finish(True)
        return
    terminal.read = read
    run(splash, terminal, Painter(terminal), clock=lambda: clock[0])
    return frames


def save(screen, path, title, gif_frames=None, png=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    bg = background()
    path.with_suffix(".svg").write_text(to_svg(screen, title, background=bg), encoding="utf-8")
    if png:
        to_image(screen, title, background=bg).save(path.with_suffix(".png"))


def save_gif(frames, path, title, fps=20, hold=1.5):
    """`frames`: screens (shown 1/fps each, the last one `hold` seconds) or (screen, milliseconds) pairs."""
    from PIL import Image
    bg = background()
    timed = [f if isinstance(f, tuple) else (f, int(1000 / fps)) for f in frames]
    if not isinstance(frames[-1], tuple):
        timed[-1] = (timed[-1][0], int(hold * 1000))
    full = [to_image(f, title, background=bg) for f, _ in timed]
    sample = Image.new("RGB", (full[0].width, full[0].height * 3))
    for n, frame in enumerate((full[0], full[len(full) // 2], full[-1])):
        sample.paste(frame.convert("RGB"), (0, n * full[0].height))
    palette = sample.quantize(colors=96, method=Image.Quantize.MEDIANCUT)
    images = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in full]
    images[0].save(path, save_all=True, append_images=images[1:], duration=[ms for _, ms in timed], loop=0,
                   optimize=False, disposal=1)


def keep(name, ms):
    """A script step for the tour: this screen stays `ms` milliseconds in the GIF."""
    def step(terminal):
        terminal.tour.append((tidy(terminal.color.clone()), ms))
        return []
    return step


def tour(theme):
    """The README's animation: the opening, the list, a project with its board, the Git menu sliding in, the
    history and Ctrl+K. The frames of each slide are kept too."""
    import os

    from support import ctrl, esc, key
    frames = [(f, 66) for f in splash_frames(fps=15, seconds=2.2)]
    frames[-1] = (frames[-1][0], 900)
    os.environ.pop("ORBIT_NO_TRANSITIONS", None)
    original = Painter.paint

    def paint(self, rows, cursor=None, shift=0):
        original(self, rows, cursor, shift)
        if shift and isinstance(self.terminal, CaptureTerminal):
            self.terminal.tour.append((tidy(self.terminal.color.clone()), 40))
    Painter.paint = paint
    try:
        script = [keep("lista", 1100), key("down"), keep("", 350), key("up"), keep("", 500), support.enter(),
                  keep("proyecto", 2200), key("down"), keep("", 300), key("down"), keep("", 600), support.enter(),
                  keep("git", 1400), *pick("7"), keep("historial", 700), key("down"), keep("", 500), key("down"),
                  keep("", 500), key("down"), keep("", 1400), esc(), keep("", 600), ctrl("k"), keep("buscar", 700)]
        for ch in "github":
            script += [support.char(ch), keep("", 160)]
        script += [keep("", 1600)]
        terminal = run_app(script, theme=theme)
    finally:
        Painter.paint = original
        os.environ["ORBIT_NO_TRANSITIONS"] = "1"
    return frames + terminal.tour


def theme_grid(themes, path, columns=3, gap=24):
    """The project's menu in several themes, in one picture (a short last row is centered)."""
    from PIL import Image
    tiles = []
    for theme in themes:
        terminal = run_app([support.enter(), snap("p")], theme=theme)
        tiles.append(to_image(terminal.shots["p"], f"{i18n.t('common.menu_name')} · {i18n.t('themes.' + theme)}",
                              background=background()))
    w, h = tiles[0].size
    rows = (len(tiles) + columns - 1) // columns
    grid = Image.new("RGBA", (w * columns + gap * (columns - 1), h * rows + gap * (rows - 1)), (0, 0, 0, 0))
    for n, tile in enumerate(tiles):
        row, col = divmod(n, columns)
        in_row = min(columns, len(tiles) - row * columns)
        left = (columns - in_row) * (w + gap) // 2
        grid.paste(tile, (left + col * (w + gap), row * (h + gap)))
    grid.save(path)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("out", nargs="?", default="docs/img")
    parser.add_argument("--theme", default="nocturno")
    parser.add_argument("--themes", default="clasico,nocturno,claro,contraste,brasa")
    parser.add_argument("--gif", action="store_true")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    i18n.load("es")
    demo_project()
    title = i18n.t("common.menu_name")
    terminal = run_app([snap("lista"), *pick("1"), snap("proyecto"), *pick("3"), snap("git"), *pick("7"),
                        snap("historial"), support.esc(), support.esc(), support.esc(), *pick("6"), snap("ajustes")],
                       theme=args.theme)
    for name, shot in terminal.shots.items():
        to_image(shot, title, background=background()).save(out / f"{name}.png")
    to_image(live_tests_screen(), title, background=background()).save(out / "tests-en-vivo.png")
    theme_grid(args.themes.split(","), out / "temas.png")
    if args.gif:
        save_gif(tour(args.theme), out / "demo.gif", title)
    print("listo:", out)
