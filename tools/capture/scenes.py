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
from menu import app, i18n  # noqa: E402
from menu.core import preferences, store, test_results  # noqa: E402
from menu.ui import style  # noqa: E402
from menu.ui.render import Painter  # noqa: E402
from menu.ui.screen import run  # noqa: E402

COLUMNS, ROWS = 92, 30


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


def demo_project():
    repo = support.TempRepo(commits=[
        ("README.md", "# Demo\n", "Primera versión"),
        ("app/core/constants.py", 'APP_VERSION = "1.4.0"\n', "Versión 1.4.0"),
        ("app/main.py", "print('hola')\n", "Pantalla de inicio más rápida"),
    ])
    (repo.path / "tools" / "tests").mkdir(parents=True)
    repo.write("app/main.py", "print('hola de nuevo')\n")
    repo.write("app/login.py", "# nuevo\n")
    repo.write("docs/notas.md", "notas\n")
    _paths.append(str(repo.path))
    project = store.new_project("Cancionero", repo.path)
    store.save([project, store.new_project("Mi web", repo.path), store.new_project("Bot de Discord", repo.path)])
    test_results.remember(str(repo.path), True, time.time() - 2 * 3600)
    return repo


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
    from menu.ui.splash import Splash
    clock = [0.0]
    frames = []
    terminal = CaptureTerminal([], columns, rows)
    splash = Splash(logo=logo)

    def read(timeout=None):
        frames.append(terminal.color.clone())
        clock[0] += 1 / fps
        if clock[0] > seconds:
            splash.finish(True)
        return None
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
    """The README's animation: the opening, the list, a project with its panel, the Git menu and Ctrl+K."""
    from support import key, ctrl, esc
    frames = [(f, 66) for f in splash_frames(fps=15, seconds=2.2)]
    frames[-1] = (frames[-1][0], 900)
    script = [keep("lista", 1100), key("down"), keep("", 350), key("down"), keep("", 350), key("up"), keep("", 350),
              key("up"), keep("", 500), support.enter(), keep("proyecto", 1800), key("down"), keep("", 300),
              key("down"), keep("", 600), support.enter(), keep("git", 1800), esc(), keep("", 400),
              ctrl("k"), keep("buscar", 700)]
    for ch in "commit":
        script += [support.char(ch), keep("", 160)]
    script += [keep("", 1600)]
    terminal = run_app(script, theme=theme)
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
    terminal = run_app([snap("lista"), *pick("1"), snap("proyecto"), *pick("3"), snap("git"), support.esc(),
                        support.esc(), *pick("6"), snap("ajustes")], theme=args.theme)
    for name, shot in terminal.shots.items():
        to_image(shot, title, background=background()).save(out / f"{name}.png")
    theme_grid(args.themes.split(","), out / "temas.png")
    if args.gif:
        save_gif(tour(args.theme), out / "demo.gif", title)
    print("listo:", out)
