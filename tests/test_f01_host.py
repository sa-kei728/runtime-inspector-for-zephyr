"""F01 on the Host side, without Zephyr: the command (F01-4, F01-6) and message parsing."""

import contextlib
import os
import signal
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

from fake_zephyr import make_tree
from host_cli import HOST_DIR, FakeTargetTest, finish, run_host, start_zri

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import (  # noqa: E402
    Beat,
    Hello,
    ProtocolError,
    UnsupportedProtocol,
    parse,
)

HELLO = (
    b'{"type": "hello", "proto": 7, "fw": "0.1.0", "board": "native_sim", "zephyr": "4.5.1", '
    b'"trace_buffer": null, "build": "0123456789abcdef0123456789abcdef01234567"}\n'
)
BEAT_1 = b'{"type": "beat", "seq": 1, "uptime_ms": 1000}\n'
BEAT_2 = b'{"type": "beat", "seq": 2, "uptime_ms": 2000}\n'
BEAT_3 = b'{"type": "beat", "seq": 3, "uptime_ms": 3000}\n'


class CommandTest(FakeTargetTest):
    def test_supported_proto_shows_target_and_beats(self):
        host, _ = self.serve(HELLO + BEAT_1 + BEAT_2 + BEAT_3, "watch", "--count", "2")
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("0.1.0", out)
        self.assertIn("native_sim", out)
        self.assertRegex(out, r"beat 1\b.*1000\b")
        self.assertRegex(out, r"beat 2\b.*2000\b")
        self.assertNotIn("beat 3", out)

    def test_f01_4_unsupported_proto_is_an_error(self):
        host, _ = self.serve(HELLO.replace(b'"proto": 7', b'"proto": 5') + BEAT_1, "watch")
        result = finish(host)
        self.assert_reports_error(result)
        self.assertIn("protocol 5", result[2])
        self.assertNotIn("beat", result[1])

    def test_malformed_message_is_an_error(self):
        host, _ = self.serve(HELLO + b"garbage\n", "watch")
        self.assert_reports_error(finish(host))

    def test_target_closing_the_connection_is_an_error(self):
        host, client = self.serve(HELLO + BEAT_1, "watch")
        client.close()
        self.assert_reports_error(finish(host))

    def test_refused_connection_is_an_error(self):
        self.server.close()
        self.assert_reports_error(run_host(self.port, "watch"))

    def test_f01_6_silent_target_is_an_error(self):
        for data in (b"", HELLO[:20], HELLO, HELLO + BEAT_1):
            with self.subTest(data):
                host, _ = self.serve(data, "watch", "--timeout", "0.3")
                result = finish(host)
                self.assert_reports_error(result)
                self.assertIn("sent nothing for 0.3 s", result[2])
                self.assertIn("--timeout", result[2])

    def test_f01_6_only_silence_counts(self):
        # The beats together take longer than the timeout.
        host, client = self.serve(HELLO, "watch", "--count", "3", "--timeout", "1")
        for beat in (BEAT_1, BEAT_2, BEAT_3):
            time.sleep(0.5)
            client.sendall(beat)
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("beat 3", out)

    @unittest.skipUnless(sys.platform == "linux", "only Linux leaves the connection unanswered here")
    def test_f01_6_unanswered_connection_is_an_error(self):
        # Nobody accepts, and the one place in the queue is taken.
        with socket.create_server(("127.0.0.1", 0), backlog=0) as server:
            port = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)):
                result = run_host(port, "watch", "--timeout", "0.3")
        self.assert_reports_error(result)
        self.assertIn("no answer from 127.0.0.1.", result[2])

    def test_timeout_must_be_a_usable_time(self):
        for seconds in ("0", "-1", "nan", "inf", "86401", "soon"):
            with self.subTest(seconds):
                host = start_zri("watch", "127.0.0.1", f"--timeout={seconds}")
                self.assertEqual(finish(host)[0], 2)

    @unittest.skipIf(sys.platform == "win32", "Windows cannot send SIGINT to one process")
    def test_ctrl_c_exits_cleanly(self):
        # A shell starts background jobs with SIGINT ignored, and the Host would inherit that.
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        host, _ = self.serve(HELLO + BEAT_1, "watch")
        while "beat 1" not in host.stdout.readline():
            self.assertIsNone(host.poll())
        host.send_signal(signal.SIGINT)
        code, _, err = finish(host)
        self.assertEqual((code, err), (0, ""))


@unittest.skipUnless(sys.platform == "linux", "needs SIGINT to one process, and what Linux tells about it")
class InterruptTest(FakeTargetTest):
    """The exit codes after Ctrl+C."""

    def setUp(self):
        super().setUp()
        # A shell starts background jobs with SIGINT ignored, and the Host would inherit that.
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def interrupt(self, host, code):
        """Send Ctrl+C, and expect this exit code and nothing on the standard error."""
        host.send_signal(signal.SIGINT)
        ended, _, err = finish(host)
        self.assertEqual((ended, err), (code, ""))

    def start(self, *arguments, **streams):
        host = start_zri(*map(str, arguments), **streams)
        self.addCleanup(host.kill)
        return host

    def wait_until(self, is_true):
        deadline = time.monotonic() + 10
        while not is_true():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.02)

    def test_boot_before_the_result(self):
        host, _ = self.serve(b"", "boot")
        self.interrupt(host, 130)

    def test_usage_before_the_result(self):
        host, _ = self.serve(HELLO, "usage")
        self.interrupt(host, 130)

    def test_trace_before_the_result(self):
        saved = self.folder / "trace"
        zephyr = make_tree(self.folder / "zephyr")
        hello = HELLO.replace(b'"trace_buffer": null', b'"trace_buffer": 16384')
        host, client = self.serve(hello, "trace", "--zephyr", zephyr, "--save", saved)
        with client.makefile("rb") as stream:
            self.assertEqual(stream.readline(), b"trace 1000\n")
        self.interrupt(host, 130)
        self.assertFalse(saved.exists())

    def test_intervals_before_the_result(self):
        zephyr = make_tree(self.folder / "zephyr")
        (zephyr / "scripts/tracing/trace_viewer.py").write_text(
            "import time\nprint('decoding', flush=True)\ntime.sleep(60)\n"
        )
        (self.folder / "channel0_0").write_bytes(b"")
        host = self.start("intervals", "--zephyr", zephyr, self.folder, "main")
        self.assertEqual(host.stdout.readline(), "decoding\n")
        self.interrupt(host, 130)

    def test_compare_before_the_result(self):
        old = self.folder / "old.json"
        os.mkfifo(old)  # nothing comes from it
        host = self.start("compare", old, old)
        writing = []

        def is_read():
            with contextlib.suppress(OSError):  # until the Host opens it
                writing.append(os.open(old, os.O_WRONLY | os.O_NONBLOCK))
            return writing

        self.wait_until(is_read)
        self.addCleanup(os.close, writing[0])
        time.sleep(0.2)  # for the Host to wait in the read
        self.interrupt(host, 130)

    def test_completion_while_its_reader_does_not_read(self):
        reading, writing = os.pipe()
        self.addCleanup(os.close, reading)
        os.set_blocking(writing, False)
        with contextlib.suppress(BlockingIOError):
            while True:
                os.write(writing, b"\n" * 4096)
        os.set_blocking(writing, True)
        host = self.start("completion", "bash", stdout=writing)
        os.close(writing)
        wchan = Path(f"/proc/{host.pid}/wchan")
        self.wait_until(lambda: "pipe_write" in wchan.read_text())
        host.send_signal(signal.SIGINT)
        time.sleep(0.5)  # for the Host to act on it, while the pipe is still full
        while os.read(reading, 65536):  # lets the Host end
            pass
        code, _, err = finish(host)
        self.assertEqual((code, err), (130, ""))

    def test_commands_that_end_with_ctrl_c(self):
        for command in ("watch", "threads", "metrics"):
            with self.subTest(command):
                host, _ = self.serve(HELLO, command)
                self.interrupt(host, 0)
        with self.subTest("serve"):
            host = self.start("serve", "--http-port", "0")
            self.assertIn("until Ctrl+C", host.stdout.readline())
            self.interrupt(host, 0)


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(
            parse(HELLO, "hello"),
            Hello(
                fw="0.1.0", board="native_sim", zephyr="4.5.1", trace_buffer=None,
                build="0123456789abcdef0123456789abcdef01234567",
            ),  # fmt: skip
        )
        self.assertEqual(parse(BEAT_1, "beat"), Beat(seq=1, uptime_ms=1000))

    def test_unknown_keys_are_ignored(self):
        self.assertEqual(parse(BEAT_1.replace(b"{", b'{"new": [], '), "beat"), Beat(1, 1000))

    def test_unsupported_proto_wins_over_other_differences(self):
        with self.assertRaises(UnsupportedProtocol):
            parse(b'{"type": "hello", "proto": 4}\n', "hello")

    def test_malformed_hello(self):
        for line in (
            BEAT_1,
            HELLO.replace(b'"proto": 7, ', b""),
            HELLO.replace(b'"proto": 7', b'"proto": "5"'),
            HELLO.replace(b'"proto": 7', b'"proto": true'),
            HELLO.replace(b'"fw": "0.1.0", ', b""),
            HELLO.replace(b'"0.1.0"', b"1"),
            HELLO.replace(b', "zephyr": "4.5.1"', b""),
            HELLO.replace(b'"4.5.1"', b"4.5"),
            HELLO.replace(b"native_sim", b"\\u001b[2J"),
            HELLO.replace(b'"build"', b'"other"'),
            HELLO.replace(b"01234567\"}", b"0123456\"}"),
            HELLO.replace(b"abcdef", b"ABCDEF"),
        ):
            with self.subTest(line=line):
                with self.assertRaises(ProtocolError) as raised:
                    parse(line, "hello")
                self.assertNotIsInstance(raised.exception, UnsupportedProtocol)

    def test_malformed_beat(self):
        for line in (
            HELLO,
            b"\n",
            b"garbage\n",
            b"\xff\n",
            b"[]\n",
            b"[" * 100_000 + b"\n",
            BEAT_1.rstrip(b"\n"),
            BEAT_1.replace(b'"seq": 1, ', b""),
            BEAT_1.replace(b'"seq": 1', b'"seq": "1"'),
            BEAT_1.replace(b'"seq": 1', b'"seq": 1.0'),
            BEAT_1.replace(b'"seq": 1', b'"seq": true'),
            BEAT_1.replace(b"1000", b"null"),
        ):
            with self.subTest(line=line[:80]), self.assertRaises(ProtocolError):
                parse(line, "beat")


if __name__ == "__main__":
    unittest.main()
