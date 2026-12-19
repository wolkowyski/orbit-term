"""Draws the menu's screens into pictures for the README (and for comparing looks). From the menu's folder:

    python tools/capture/scenes.py docs/img           SVG pictures (only Python)
    python tools/capture/scenes.py docs/img --gif     also the animated GIF (needs Pillow)

It runs the real menu on a fake terminal with a demo project in a temporary folder: nothing of yours is used."""
import os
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

COLUMNS, ROWS = 92, 28


class CaptureTerminal(support.FakeTerminal):
    def __init__(self, script, columns=COLUMNS, rows=ROWS):
        super().__init__(script, columns, rows)
        self.color = ColorScreen(columns, rows)
        self.shots = {}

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


def run_app(script, theme="clasico", panel="tarjeta"):
    os.environ["PYKITO_PANEL"] = panel
    preferences.load()
    terminal = CaptureTerminal(script)
    original = style.use_theme
    style.use_theme(theme)
    preferences._values["tema"] = theme
    try:
        app.main(terminal_factory=lambda: terminal)
    except support.ScriptExhausted:
        pass
    return terminal


def pick(number):
    return [support.char(number), support.enter()]


def splash_frames(kind, fps=15, seconds=2.4, logo=None, columns=COLUMNS, rows=ROWS):
    """The opening animation, frame by frame, with a clock that moves only when we say."""
    from menu.ui.splash import Splash
    clock = [0.0]
    frames = []
    terminal = CaptureTerminal([], columns, rows)
    splash = Splash(kind, logo=logo)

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
    from PIL import Image
    bg = background()
    full = [to_image(f, title, background=bg) for f in frames]
    palette = full[-1].quantize(colors=48, method=Image.Quantize.MEDIANCUT)
    images = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in full]
    durations = [int(1000 / fps)] * len(images)
    durations[-1] = int(hold * 1000)
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=False,
                   disposal=1)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/img")
    i18n.load("es")
    demo_project()
    terminal = run_app([snap("lista"), *pick("1"), snap("proyecto"), *pick("3"), snap("git")])
    for name, shot in terminal.shots.items():
        save(shot, out / name, i18n.t("common.menu_name"), png="--png" in sys.argv)
    if "--gif" in sys.argv:
        save_gif(splash_frames("armado"), out / "inicio.gif", i18n.t("common.menu_name"))
    print("listo:", out)
