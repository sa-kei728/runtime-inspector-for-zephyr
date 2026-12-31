"""Starts zri window in the package for Windows. scripts/make_windows.py puts this file in it as sitecustomize.py.

The program is Python itself under another name, and Python imports sitecustomize before it looks at its arguments.
There is no terminal, so an error becomes a dialog.
"""

import io
import os
import sys
import traceback
from pathlib import Path


def run() -> int:
    """Open the window with the arguments of the program. Return the exit code."""
    from zri.__main__ import main

    # Python would take the arguments for its own, and has not put them in sys.argv yet.
    sys.argv = ["zri", "window", *sys.orig_argv[1:]]
    try:
        return main()
    except SystemExit as end:  # from argparse
        return end.code if isinstance(end.code, int) else 1


def show(error: str) -> None:
    """Show the text in a dialog, and wait until it is closed."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, error, "Runtime Inspector for Zephyr", 0x10)  # MB_ICONERROR


def start() -> int:
    sys.dont_write_bytecode = True  # the folder stays as it was unpacked
    for library in (Path(sys.executable).parent / "tcl").iterdir():
        if library.name.startswith(("tcl8.", "tk8.")):
            os.environ[f"{library.name.partition('8')[0].upper()}_LIBRARY"] = str(library)
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
    written = io.BytesIO()
    sys.stderr = io.TextIOWrapper(written, encoding="utf-8", newline="\n", write_through=True)
    try:
        code = run()
    except BaseException:
        traceback.print_exc()
        code = 1
    if code and written.getvalue():
        show(written.getvalue().decode())
    return code


# Not sys.exit: Python would go on, and read its arguments.
os._exit(start())
