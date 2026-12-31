"""Shows prepared data in the window of zri window. Without a desktop, the tests of the window are skipped."""

import contextlib
import gc
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from host_cli import HOST_DIR, FakeTargetTest, finish, start_host, start_zri
from test_f02_host import BEAT, HELLO
from test_f04_host import sample, thread
from test_f07_host import heap, look, metric

sys.path.insert(0, str(HOST_DIR))

from zri.backend import Backend, Settings  # noqa: E402
from zri.connection import DEFAULT_PORT  # noqa: E402
from zri.words import LANGUAGE_NAMES, Words  # noqa: E402

try:
    import tkinter as tk

    from zri import window
except ImportError:
    tk = None

DATA = b"".join([
    HELLO,
    BEAT,
    sample(0, thread("main", 0)),
    look(metric("cpu", 0, total=1000, busy=100), heap()),
    BEAT,
    sample(10_000, thread("main", 900, used=950)),
    look(metric("cpu", 0, total=2000, busy=452), heap()),
])  # fmt: skip


def why_no_desktop():
    if sys.platform == "win32":
        return None  # Windows always has both, so that a failure there is an error.
    if not tk:
        return "no tkinter here"
    try:
        tk.Tk().destroy()
    except tk.TclError as error:
        return f"no desktop here: {error}"
    return None


WHY_NO_DESKTOP = why_no_desktop()


@unittest.skipIf(WHY_NO_DESKTOP, WHY_NO_DESKTOP)
class WindowTest(FakeTargetTest):
    def open(self, host="127.0.0.1", language="en"):
        """Show the window in this process, connected to the prepared Target if a host is given."""
        failed = threading.Event()
        backend = Backend(Settings(5, None, None, None), failed.set, say=lambda _: None)
        self.addCleanup(backend.close)
        if host:
            backend.choose(host, self.port)
        shown = window.Window(backend, Words(language), failed, host, self.port if host else DEFAULT_PORT)
        self.addCleanup(gc.collect)  # not in the thread of a later backend
        self.addCleanup(self.close, shown)
        return shown

    def close(self, shown):
        for each in shown.root.tk.call("after", "info"):
            shown.root.after_cancel(each)
        shown.root.destroy()

    def accept(self, data=DATA):
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(data)
        return client

    def texts(self, part):
        """Return every text that a person can read in this part of the window, by its place."""
        found = {}
        if part.winfo_class() == "Treeview":
            for column in part["columns"]:
                found[f"{part}/{column}"] = part.heading(column, "text")
            for at, row in enumerate(part.get_children()):
                found.update({f"{part}/{at}/{place}": str(cell) for place, cell in enumerate(part.item(row, "values"))})
        elif part.winfo_class() == "Canvas":
            texts = [item for item in part.find_all() if part.type(item) == "text"]
            found.update({f"{part}/{at}": part.itemcget(item, "text") for at, item in enumerate(texts)})
        elif part.winfo_class() in ("TLabel", "TButton"):
            found[str(part)] = str(part["text"])
        for child in part.winfo_children():
            if child.winfo_manager():  # what is hidden has none
                found.update(self.texts(child))
        return found

    def wait_for(self, shown, *parts, without=()):
        """Wait until the window has these texts, and return all of them."""
        end = time.monotonic() + 15
        while True:
            shown.root.update()
            self.assertIsNone(shown.error)
            text = "\n".join(self.texts(shown.root).values())
            if all(part in text for part in parts) and not any(part in text for part in without):
                return text
            self.assertLess(time.monotonic(), end, f"{parts} not in\n{text}")
            time.sleep(0.02)

    def test_f24_1_one_window_shows_the_target(self):
        shown = self.open()
        self.accept()
        self.wait_for(
            shown, "Connected", f"127.0.0.1:{self.port}", "Firmware 0.1.0 on qemu_cortex_m3",
            "Warning: main has used 95.0%", "Load of CPU 0: 35.2%", "Busiest threads", "9.0%", "Fullest memory", "0x1000",
        )  # fmt: skip
        self.assertTrue(shown.graph.find_withtag("load"))

    def test_f24_2_the_target_is_chosen_in_the_window(self):
        shown = self.open(host="")
        self.wait_for(shown, "No target")
        for host, port, why in (
            ("127.0.0.1:80", str(self.port), "host must be a name"),
            ("", str(self.port), "host must be a name"),
            ("127.0.0.1", "65536", "port must be a whole number"),
            ("127.0.0.1", "x", "port must be a whole number"),
        ):
            with self.subTest(host=host, port=port):
                shown.host.set(host)
                shown.port.set(port)
                shown.connect.invoke()
                self.wait_for(shown, why, "No target", without=("Busiest threads", "No data"))
        shown.host.set(" 127.0.0.1 ")
        shown.port.set(str(self.port))
        shown.connect.invoke()
        self.accept()
        self.wait_for(shown, "Connected", "main", without=("must be",))

    def test_f24_3_it_connects_again_by_itself(self):
        shown = self.open()
        client = self.accept()
        self.wait_for(shown, "Connected", "main")
        client.close()
        self.wait_for(shown, "No connection to the target: the Target closed the connection", "are from 20", "main")
        self.accept()
        self.wait_for(shown, "Connected", without=("No connection", "are from"))

    def test_f24_4_it_listens_on_no_port(self):
        with mock.patch.object(socket.socket, "listen") as listen, mock.patch.object(socket.socket, "bind") as bind:
            shown = self.open()
            self.accept()
            self.wait_for(shown, "Connected", "main")
        listen.assert_not_called()
        bind.assert_not_called()

    def test_f24_5_the_language(self):
        shown = self.open()
        self.accept()
        self.wait_for(shown, "Connected", "Warning", "0x1000")
        english = self.texts(shown.root)
        self.assertTrue("".join(english.values()).replace("–", "").isascii(), english)
        shown.language.set(LANGUAGE_NAMES["ja"])
        shown.language.event_generate("<<ComboboxSelected>>")
        self.wait_for(shown, "接続中", "警告", "0x1000", without=("Connected", "Warning"))
        japanese = self.texts(shown.root)
        self.assertEqual(set(japanese), set(english))
        same = {text for place, text in english.items() if text and japanese[place] == text}
        # Names and numbers are the same in both languages.
        self.assertEqual({text for text in same if not any(sign.isdigit() for sign in text)}, {"CPU", "main"})

    def test_f24_6_a_simulator_is_no_real_hardware(self):
        shown = self.open()
        self.accept()
        self.wait_for(shown, "Simulator:")

    def test_an_error_in_the_window_ends_it(self):
        failed = threading.Event()
        with contextlib.closing(Backend(Settings(5, None, None, None), failed.set, say=lambda _: None)) as backend:
            with mock.patch.object(window.Window, "refresh", side_effect=[None, ValueError("wrong")]):
                with self.assertRaisesRegex(ValueError, "wrong"):
                    window.show(backend, Words("en"), failed, None, DEFAULT_PORT)

    def test_closing_the_window_ends_the_command(self):
        """The window closes itself, as when a person closes it."""
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "sitecustomize.py").write_text(
                "import tkinter\n"
                "loop = tkinter.Misc.mainloop\n"
                "def close_soon(self, n=0):\n"
                "    self.after(100, self.destroy)\n"
                "    loop(self, n)\n"
                "tkinter.Misc.mainloop = close_soon\n"
            )
            with mock.patch.dict(os.environ, PYTHONPATH=folder):
                self.assertEqual(finish(start_zri("window")), (0, "", ""))


class WithoutWindowTest(FakeTargetTest):
    def test_f24_7_without_tkinter_it_says_how_to_get_it(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "tkinter.py").write_text("raise ModuleNotFoundError(\"No module named 'tkinter'\")\n")
            with mock.patch.dict(os.environ, PYTHONPATH=folder):
                code, out, err = finish(start_host(self.port, "window"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("error: zri window needs tkinter: No module named 'tkinter'\n", err)
        self.assertIn("sudo apt install python3-tk", err)

    @unittest.skipIf(sys.platform in ("win32", "darwin") or not tk, "needs tkinter with X11")
    def test_without_a_desktop_it_names_the_other_way(self):
        with mock.patch.dict(os.environ, DISPLAY=""):
            code, out, err = finish(start_zri("window"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("error: cannot show a window: ", err)
        self.assertIn("zri top", err)

    def test_a_wrong_elf_file_is_an_error_at_once(self):
        self.assert_reports_error(finish(start_host(self.port, "window", "--elf", __file__)))

    def test_an_unknown_language_is_an_error(self):
        code, out, err = finish(start_zri("window", "--lang", "fr"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("--lang", err)


if __name__ == "__main__":
    unittest.main()
