"""F24-8 to F24-11: the package with zri-window.exe, which runs without an installed Python.

ZRI_WINDOW names a package to test. Otherwise, the tests make one. Both need Windows.
"""

import ctypes
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from host_cli import FakeTargetTest
from test_f17_package import release
from test_f24_window import DATA

from make_windows import make

PACKAGE = os.environ.get("ZRI_WINDOW")
TITLE = "Runtime Inspector for Zephyr"
WM_CLOSE = 0x10


def environment():
    """The variables of a computer without Python."""
    kept = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "TCL", "TK", "ZRI"))}
    return kept | {"PATH": rf"{os.environ['SystemRoot']}\System32"}


def text_of(window):
    text = ctypes.create_unicode_buffer(2000)
    ctypes.windll.user32.GetWindowTextW(window, text, len(text))
    return text.value


def listed(function, *arguments):
    """Return the windows that a function of Windows finds."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    def add(window, _):
        found.append(ctypes.c_void_p(window))
        return 1

    function(*arguments, add, None)
    return found


def windows_of(process):
    """Return the visible windows of a process."""
    user32 = ctypes.windll.user32

    def owner(window):
        number = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(window, ctypes.byref(number))
        return number.value

    return [w for w in listed(user32.EnumWindows) if user32.IsWindowVisible(w) and owner(w) == process.pid]


@unittest.skipUnless(sys.platform == "win32", "the package is for Windows")
class WindowPackageTest(FakeTargetTest):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.package = Path(PACKAGE) if PACKAGE else make(release(Path(folder.name), "v1.2.3"))
        # A space and other letters, as a user can have them in the name of a folder.
        with zipfile.ZipFile(cls.package) as packed:
            packed.extractall(Path(folder.name) / "展開 1")
        [cls.folder] = (Path(folder.name) / "展開 1").iterdir()

    def start(self, *arguments):
        process = subprocess.Popen(
            [self.folder / "zri-window.exe", *arguments], env=environment(), cwd=os.environ["SystemRoot"]
        )
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def window(self, process):
        """Wait for the window or the dialog of the process."""
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if found := windows_of(process):
                self.assertEqual([text_of(w) for w in found], [TITLE])
                return found[0]
            self.assertIsNone(process.poll(), "it ended without a window")
            time.sleep(0.05)
        self.fail("no window")

    def close(self, process, window):
        """Close the window as a user does, and return the exit code."""
        ctypes.windll.user32.PostMessageW(window, WM_CLOSE, None, None)
        return process.wait(20)

    def test_f24_8_it_shows_a_target_without_an_installed_python(self):
        before = sorted(self.folder.rglob("*"))
        process = self.start("127.0.0.1", "--port", str(self.port))
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(DATA)
        self.assertEqual(self.close(process, self.window(process)), 0)
        self.assertEqual(sorted(self.folder.rglob("*")), before)  # deleting the folder removes everything

    def test_f24_8_a_double_click_opens_the_window(self):
        process = self.start()
        self.assertEqual(self.close(process, self.window(process)), 0)

    def test_f24_9_a_dialog_tells_what_is_wrong(self):
        process = self.start("127.0.0.1", "--port", "none")
        dialog = self.window(process)
        texts = [text_of(part) for part in listed(ctypes.windll.user32.EnumChildWindows, dialog)]
        self.assertIn("argument --port: invalid tcp_port value: 'none'", "\n".join(texts))
        self.assertEqual(self.close(process, dialog), 2)

    def test_f24_10_the_licenses_are_there(self):
        root = Path(__file__).resolve().parent.parent
        self.assertEqual((self.folder / "LICENSE.txt").read_text("utf-8"), (root / "LICENSE").read_text("utf-8"))
        python = (self.folder / "LICENSE-Python.txt").read_text("utf-8")
        for part in ("PYTHON SOFTWARE FOUNDATION LICENSE", "Microsoft Distributable Code", "libffi", "Scriptics Corporation"):
            self.assertIn(part, python)

    def test_f24_11_every_program_file_has_a_valid_signature(self):
        """Smart App Control stops files without one."""
        script = (
            "Get-ChildItem -Recurse -Include *.exe,*.dll,*.pyd | "
            "ForEach-Object { \"$((Get-AuthenticodeSignature $_.FullName).Status) $($_.Name)\" }"
        )
        # Another version of PowerShell can have left its modules in the environment.
        clean = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
        command = ["powershell", "-NoProfile", "-Command", script]
        done = subprocess.run(command, cwd=self.folder, env=clean, check=True, capture_output=True, text=True)
        self.assertIn("Valid zri-window.exe", done.stdout.splitlines())
        self.assertEqual([line for line in done.stdout.splitlines() if not line.startswith("Valid ")], [])


if __name__ == "__main__":
    unittest.main()
