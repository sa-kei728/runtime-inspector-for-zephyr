#!/usr/bin/env python3
"""Make the package with zri-window.exe, for Windows without Python, from an archive that make_release.py has written.

Usage: python3 scripts/make_windows.py ARCHIVE

Writes the package next to the archive. Run it on Windows, with Python from python.org: the package gets the files of
the Python that runs this script. Their signatures stay valid, also that of pythonw.exe under its new name (D-335).
"""

import sys
import sysconfig
import zipfile
from pathlib import Path
from typing import IO

ROOT = Path(__file__).resolve().parent.parent
PYTHON = Path(sys.base_prefix)
PROGRAM = "zri-window"
# What the window needs of the folder DLLs of Python, with patterns where the name has a version in it.
EXTENSIONS = ("_ctypes.pyd", "_socket.pyd", "_sqlite3.pyd", "_tkinter.pyd", "select.pyd", "unicodedata.pyd")
LIBRARIES = ("libffi-*.dll", "sqlite3.dll", "tcl8*t.dll", "tk8*t.dll", "zlib1.dll")
WITHOUT = {"__pycache__", "ensurepip", "idlelib", "lib2to3", "pydoc_data", "site-packages", "test", "turtledemo"}
# Where Python looks for modules, instead of the registry and the environment.
PATHS = "python/stdlib.zip\npython\napp\nimport site\n"


def make(archive: Path) -> Path:
    """Write the package and return its path. Everything in it is in one folder."""
    with zipfile.ZipFile(archive) as release:
        [folder] = {name.partition("/")[0] for name in release.namelist()}
        version = release.read(f"{folder}/zri/VERSION").decode().strip()
        texts = {"LICENSE.txt": release.read(f"{folder}/LICENSE"), f"{PROGRAM}._pth": PATHS.encode()}
        for name in release.namelist():
            inside = name.removeprefix(f"{folder}/")
            if inside.startswith("zri/") and not inside.startswith("zri/web/"):  # the window has no web page
                texts[f"app/{inside}"] = release.read(name)

    name = f"{PROGRAM}-v{version}-{sysconfig.get_platform()}"
    package = archive.parent / f"{name}.zip"
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as packed:
        for path, content in texts.items():
            packed.writestr(f"{name}/{path}", content)
        for path, source in _python().items():
            packed.write(source, f"{name}/{path}")
        with packed.open(f"{name}/python/stdlib.zip", "w") as library:
            _pack_library(library)
    return package


def _python() -> dict[str, Path]:
    """Return the files of Python by their path in the package."""
    major, minor = sys.version_info[:2]
    files = {f"{PROGRAM}.exe": PYTHON / "pythonw.exe", "LICENSE-Python.txt": PYTHON / "LICENSE.txt"}
    for name in ("python3.dll", f"python{major}{minor}.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        files[name] = PYTHON / name
    for pattern in EXTENSIONS + LIBRARIES:
        found = _the_only(PYTHON / "DLLs", pattern)
        files[f"python/{found.name}"] = found
    for pattern in ("tcl8", "tcl8.*", "tk8.*"):
        found = _the_only(PYTHON / "tcl", pattern)
        files |= {f"tcl/{p.relative_to(PYTHON / 'tcl').as_posix()}": p for p in found.rglob("*") if p.is_file()}
    return files


def _the_only(folder: Path, pattern: str) -> Path:
    found = list(folder.glob(pattern))
    if len(found) != 1:
        raise FileNotFoundError(f"{folder} must have one {pattern}, but has {len(found)}. Is Python from python.org?")
    return found[0]


def _pack_library(output: IO[bytes]) -> None:
    library = PYTHON / "Lib"
    with zipfile.ZipFile(output, "w") as packed:  # the package compresses it
        for path in sorted(library.rglob("*.py")):
            inside = path.relative_to(library)
            if not WITHOUT & set(inside.parts):
                packed.write(path, inside.as_posix())
        packed.write(ROOT / "scripts/window_launcher.py", "sitecustomize.py")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    if sys.platform != "win32":
        print("error: this needs Windows", file=sys.stderr)
        return 1
    try:
        print(make(Path(sys.argv[1])))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
