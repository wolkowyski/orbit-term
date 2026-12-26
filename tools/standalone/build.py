"""Builds the program that is downloaded from Releases, for the system it runs on: a folder that works without Python
installed, packed in a .zip (Windows) or a .tar.gz (Linux). It needs PyInstaller:

    python tools/standalone/build.py          leaves it in dist/"""

import os
import shutil
import sys
import sysconfig
from pathlib import Path

import PyInstaller.__main__

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Orbit starts these with the Python of the project or by their path, so they go as files.
SCRIPTS = ("orbit/git/rename_editor.py", "orbit/project/unittest_live.py", "orbit/project/pytest_live/orbit_live.py")
FOLDERS = ("orbit/assets", "orbit/lang", "orbit/themes")
# Orbit never opens a secure connection by itself: without OpenSSL the download is 40 % smaller.
LEFT_OUT = ("_ssl", "_hashlib")


def python_license():
    places = (Path(sys.base_prefix) / "LICENSE.txt", Path(sysconfig.get_path("stdlib")) / "LICENSE.txt")
    return next(place for place in places if place.is_file())


def modules():
    """All of Orbit: catalog.py names the actions and each one is read when it runs, so PyInstaller misses them."""
    files = (path.relative_to(ROOT) for path in sorted((ROOT / "orbit").rglob("*.py")) if path.name != "__init__.py")
    return [".".join(file.with_suffix("").parts) for file in files if file.as_posix() not in SCRIPTS]


def main():
    system = "windows" if os.name == "nt" else "linux"
    name = f"orbit-{system}-x64"  # without the version: the buttons of the README always get the last one
    output, work = ROOT / "dist", ROOT / "build"
    options = ["--noconfirm", "--clean", "--console", "--log-level=WARN", "--name=orbit"]
    options += [f"--distpath={work}", f"--workpath={work / 'work'}", f"--specpath={work}", f"--paths={ROOT}"]
    options += [f"--icon={HERE / 'orbit.ico'}", "--hidden-import=http.server"]
    options += [f"--hidden-import={module}" for module in modules()]
    options += [f"--add-data={ROOT / script}{os.pathsep}{Path(script).parent}" for script in SCRIPTS]
    options += [f"--add-data={ROOT / folder}{os.pathsep}{folder}" for folder in FOLDERS]
    options += [f"--exclude-module={module}" for module in LEFT_OUT]
    if os.name != "nt":
        options.append("--strip")  # the Python of GitHub brings the symbols of its debugger, two thirds of the size
    PyInstaller.__main__.run([*options, str(ROOT / "main.py")])

    folder = output / name
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(work / "orbit", folder, symlinks=True)
    shutil.copy(HERE / "README.txt", folder)
    shutil.copy(ROOT / "LICENSE", folder / "LICENSE.txt")
    shutil.copy(python_license(), folder / "LICENSE-Python.txt")
    packed = shutil.make_archive(str(folder), "zip" if os.name == "nt" else "gztar", output, name)
    print(f"{Path(packed).name}: {Path(packed).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
