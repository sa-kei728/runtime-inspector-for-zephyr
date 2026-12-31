"""F23 on a real terminal: zri top as a program, with a prepared Target and the keys of a person."""

import codecs
import os
import re
import select
import signal
import socket
import subprocess
import sys
import time
import unittest

from host_cli import HOST_DIR, FakeTargetTest, finish, start_host, start_zri
from test_f02_host import BEAT, HELLO
from test_f04_host import sample, thread
from test_f07_host import heap, look, metric

sys.path.insert(0, str(HOST_DIR))

from zri.top import ENTER, LEAVE, width_of  # noqa: E402

DATA = b"".join([
    HELLO,
    BEAT,
    sample(0, thread("main", 0)),
    look(metric("cpu", 0, total=1000, busy=100), heap()),
    BEAT,
    sample(10_000, thread("main", 900, used=950)),
    look(metric("cpu", 0, total=2000, busy=452), heap()),
])  # fmt: skip
CODE = re.compile(r"\x1b\[(?:(?P<row>\d+);1H|(?P<erase>K)|(?P<clear>2J)|\?\d+[hl]|\d*m)")


class Terminal:
    """What a person sees and types. It understands only what zri top writes, and fails at anything else."""

    def __init__(self, test, port, *options, size=(24, 80), **environment):
        import fcntl
        import pty
        import termios

        self.test = test
        self.master, self.slave = pty.openpty()
        test.addCleanup(os.close, self.master)
        test.addCleanup(os.close, self.slave)
        self.resize(size)
        self.settings = termios.tcgetattr(self.slave)
        self.written = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")  # a read can end inside a character
        names = ("LINES", "COLUMNS", "LC_ALL", "LC_MESSAGES", "LC_CTYPE", "LANG")
        kept = {name: value for name, value in os.environ.items() if name not in names}
        self.host = subprocess.Popen(
            [sys.executable, "-m", "zri", "top", "127.0.0.1", "--port", str(port), *options],
            cwd=HOST_DIR,
            env={**kept, "TERM": "xterm", "PYTHONUTF8": "1", **environment},
            stdin=self.slave,
            stdout=self.slave,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0),  # so that Ctrl+C reaches it
        )
        test.addCleanup(self.host.wait)
        test.addCleanup(self.host.kill)

    def resize(self, size):
        import termios

        self.size = size
        termios.tcsetwinsize(self.slave, size)

    def press(self, keys):
        os.write(self.master, keys.encode())

    def read(self, seconds=0.1):
        while select.select([self.master], [], [], seconds)[0]:
            self.written += self.decoder.decode(os.read(self.master, 65536))
            seconds = 0

    def screen(self):
        """Return the lines that are on the screen now."""
        rows, at, place = [""] * self.size[0], 0, 0
        for code in CODE.finditer(self.written):
            rows[at] = self.put(rows[at], self.written[place : code.start()])
            place = code.end()
            if code["row"]:
                at = int(code["row"]) - 1
                self.test.assertLess(at, self.size[0])
                rows[at] = ""  # each line is written in full
            elif code["clear"]:
                rows = [""] * self.size[0]
        return rows

    def put(self, row, text):
        self.test.assertNotRegex(text, r"[\x00-\x1f]")
        self.test.assertLessEqual(width_of(row + text), self.size[1])
        return row + text

    def wait_for(self, *parts, without=()):
        """Wait until the screen has these parts, and return it."""
        end = time.monotonic() + 15
        while True:
            self.read()
            shown = "\n".join(self.screen())
            if all(part in shown for part in parts) and not any(part in shown for part in without):
                return shown
            self.test.assertIsNone(self.host.poll(), self.written)
            self.test.assertLess(time.monotonic(), end, f"{parts} not in\n{shown}")

    def assert_left(self):
        """Check that the program ended well, and left the terminal as it was."""
        import termios

        end = time.monotonic() + 10
        while self.host.poll() is None:
            self.read()  # the program waits until its last output is read
            self.test.assertLess(time.monotonic(), end)
        self.read()
        self.test.assertEqual((self.host.returncode, self.host.communicate()[1]), (0, ""))
        self.test.assertTrue(self.written.startswith(ENTER))
        self.test.assertTrue(self.written.endswith(LEAVE))
        self.test.assertEqual(termios.tcgetattr(self.slave), self.settings)


@unittest.skipIf(sys.platform == "win32", "needs a pseudo terminal")
class TerminalTest(FakeTargetTest):
    def accept(self, data=DATA):
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(data)
        return client

    def test_f23_1_one_screen_shows_the_target(self):
        terminal = Terminal(self, self.port)
        self.accept()
        terminal.wait_for(
            f"127.0.0.1:{self.port}", "Connected", "Firmware 0.1.0 on qemu_cortex_m3", "Simulator:",
            "Warning: main has used 95.0%", "Load of CPU 0: 35.2%", "Busiest threads", "9.0%", "Fullest memory", "0x1000",
        )  # fmt: skip

    def test_f23_2_it_connects_again_by_itself(self):
        terminal = Terminal(self, self.port)
        client = self.accept()
        terminal.wait_for("Connected", "main")
        client.close()
        terminal.wait_for("No connection to the target: the Target closed the connection", "are from 20", "main")
        self.accept()
        terminal.wait_for("Connected", without=("No connection", "are from"))

    def test_f23_3_it_listens_on_no_port(self):
        terminal = Terminal(self, self.port)
        self.accept()
        terminal.wait_for("Connected")
        sockets = set()
        for entry in os.scandir(f"/proc/{terminal.host.pid}/fd"):
            found = re.fullmatch(r"socket:\[(\d+)\]", os.readlink(entry.path))
            sockets.update(found.groups() if found else ())
        states = {}
        for table in ("tcp", "tcp6", "udp", "udp6"):
            with open(f"/proc/{terminal.host.pid}/net/{table}", encoding="ascii") as lines:
                states.update({part[9]: (table, part[3]) for part in map(str.split, list(lines)[1:])})
        self.assertEqual([states[inode] for inode in sockets if inode in states], [("tcp", "01")])  # 01: connected

    def test_f23_4_the_language(self):
        for options, environment, first, second in (
            ((), {"LANG": "ja_JP.UTF-8"}, "接続中", "Connected"),
            (("--lang", "en"), {"LANG": "ja_JP.UTF-8"}, "Connected", "接続中"),
            (("--lang", "ja"), {}, "接続中", "Connected"),
        ):
            with self.subTest(options=options, environment=environment):
                terminal = Terminal(self, self.port, *options, **environment)
                self.accept()
                terminal.wait_for(first)
                terminal.press("L")
                terminal.wait_for(second, without=(first,))
                terminal.press("l")
                terminal.wait_for(first, without=(second,))
                terminal.press("q")
                terminal.assert_left()

    def test_f23_6_q_and_ctrl_c_leave_the_terminal_as_it_was(self):
        for keys in ("q", "Q", "\x03"):
            with self.subTest(keys):
                terminal = Terminal(self, self.port)
                self.accept()
                terminal.wait_for("Connected")
                terminal.press("\x1a")  # Ctrl+Z does nothing
                terminal.press(keys)
                terminal.assert_left()

    def test_f23_6_it_also_ends_without_a_target(self):
        self.server.close()
        terminal = Terminal(self, self.port)
        terminal.wait_for("refused the connection")
        terminal.host.send_signal(signal.SIGINT)
        terminal.assert_left()

    def test_f23_7_it_follows_the_size_of_the_terminal(self):
        terminal = Terminal(self, self.port, size=(10, 40))
        self.accept()
        terminal.wait_for("Connected")
        terminal.written = ""
        terminal.resize((30, 100))
        shown = terminal.wait_for("Connected", "Fullest memory")
        self.assertIn("\x1b[2J", terminal.written)
        self.assertEqual(len(shown.splitlines()), 30)


class WithoutTerminalTest(FakeTargetTest):
    def test_f23_8_it_needs_a_terminal(self):
        code, out, err = finish(start_host(self.port, "top"))
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "error: zri top needs a terminal that understands escape sequences\n")
        self.server.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.server.accept()

    def test_a_wrong_elf_file_is_an_error_at_once(self):
        self.assert_reports_error(finish(start_host(self.port, "top", "--elf", __file__)))

    def test_an_unknown_language_is_an_error(self):
        code, out, err = finish(start_zri("top", "127.0.0.1", "--lang", "fr"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("--lang", err)


if __name__ == "__main__":
    unittest.main()
