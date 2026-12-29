"""What zri does when its standard output or error cannot be written, as docs/interfaces/cli.md says under "Exit codes"."""

import errno
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from host_cli import HOST_DIR, FakeTargetTest, finish, start_zri
from test_f01_host import BEAT_1, HELLO

sys.path.insert(0, str(HOST_DIR))

from zri import __main__ as cli  # noqa: E402
from zri.output import Output, OutputClosed  # noqa: E402
from zri.server import Server  # noqa: E402


def closed_pipe(test):
    """Return the writing end of a pipe whose reader is gone, as after head has what it wants."""
    reading, writing = os.pipe()
    os.close(reading)
    test.addCleanup(os.close, writing)
    return writing


def saved_boot(test, name="boot.json", end=1000, board="b"):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    step = {"level": "EARLY", "function": "a", "device": None, "start": 0, "end": end, "result": 0}
    result = {
        "format": 1, "time": "2026-01-01T00:00:00+00:00", "fw": "1", "board": board, "zephyr": "4.5.1",
        "hz": 1_000_000, "lost": 0, "main": end, "ready": None, "steps": [step],
    }  # fmt: skip
    file = Path(folder.name, name)
    file.write_text(json.dumps(result), encoding="utf-8")
    return str(file)


class ClosedPipeTest(FakeTargetTest):
    def test_commands_that_write_at_the_end(self):
        old, slower = saved_boot(self), saved_boot(self, end=9000)
        for arguments in (
            ("compare", old, old),
            ("compare", old, slower),  # instead of 3
            ("completion", "bash"),
            ("--help",),
            ("watch", "--help"),
            ("--version",),
        ):
            with self.subTest(arguments):
                code, _, err = finish(start_zri(*arguments, stdout=closed_pipe(self)))
                self.assertEqual((code, err), (141, ""))

    def test_a_command_that_writes_as_it_goes(self):
        host = start_zri("watch", "127.0.0.1", "--port", str(self.port))
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(HELLO)
        self.assertIn("firmware", host.stdout.readline())
        self.close_output(host)
        client.sendall(BEAT_1)
        code, _, err = finish(host)
        self.assertEqual((code, err), (141, ""))

    def test_serve_ends_when_it_writes_in_its_own_thread(self):
        host = start_zri("serve", "127.0.0.1", "--port", str(self.port), "--http-port", "0")
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        self.assertIn("serving", host.stdout.readline())
        self.close_output(host)
        client.sendall(HELLO)  # "connected to firmware ..." comes from the thread that follows the Target
        code, _, err = finish(host)
        self.assertEqual((code, err), (141, ""))

    def close_output(self, host):
        host.stdout.close()
        host.stdout = None  # so that finish() does not read it


class ClosedErrorTest(FakeTargetTest):
    def end(self, *arguments, both=False):
        """Run zri with a closed pipe for the standard error, and for the standard output too when both."""
        writing = closed_pipe(self)
        stdout = writing if both else subprocess.PIPE
        return finish(start_zri(*arguments, stdout=stdout, stderr=writing))

    def test_a_command_that_has_an_error_or_a_warning(self):
        old, other_board = saved_boot(self), saved_boot(self, board="c")
        for arguments in (
            ("compare", "none.json", "none.json"),  # instead of 1
            ("compare", old, other_board),  # a warning, before anything else
            ("unknown",),  # argparse, instead of 2
            ("boot", "host", "--save", "x.json"),  # instead of 2
        ):
            for both in (False, True):
                with self.subTest(arguments, both=both):
                    code, out, _ = self.end(*arguments, both=both)
                    self.assertEqual(code, 141)
                    self.assertFalse(out)  # it ended when it tried to write the warning

    def test_an_error_as_it_goes(self):
        host = start_zri("watch", "127.0.0.1", "--port", str(self.port), stderr=closed_pipe(self))
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        client.sendall(HELLO)
        client.close()  # the connection ends, which watch reports
        self.assertEqual(finish(host)[0], 141)

    def test_a_command_that_writes_nothing_there(self):
        old, slower = saved_boot(self), saved_boot(self, end=9000)
        for new, expected in ((old, 0), (slower, 3)):
            with self.subTest(expected):
                code, out, _ = self.end("compare", old, new)
                self.assertEqual(code, expected)
                self.assertIn("main", out)

    def test_serve_ends_when_it_reports_a_fault_of_a_request(self):
        server = Server.__new__(Server)  # without a port: only how it reports a fault counts
        server.shutdown = mock.Mock()
        with mock.patch.object(sys, "stderr", Output(open(os.dup(closed_pipe(self)), "w", buffering=1))) as errors:
            self.addCleanup(errors.close)
            try:
                raise ValueError("a bug")
            except ValueError:
                Server.handle_error(server, None, ("127.0.0.1", 1))
        self.assertTrue(errors.is_closed)
        server.shutdown.assert_called_once_with()


def saved_usage(test, heaps=True):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    heap = {"name": "h", "most_used": 1, "size": 100}
    result = {
        "format": 2, "time": "2026-01-01T00:00:00+00:00", "fw": "1", "board": "b", "zephyr": "4.5.1",
        "start_ms": 0, "end_ms": 1000, "threads": None,
        "heaps": {"full": False, "items": [heap]} if heaps else None,
    }  # fmt: skip
    file = Path(folder.name, "usage.json")
    file.write_text(json.dumps(result), encoding="utf-8")
    return str(file)


@unittest.skipUnless(os.path.exists("/dev/full"), "needs /dev/full, a device that has no space left")
class FullDiskTest(FakeTargetTest):
    def full(self):
        file = open("/dev/full", "w")
        self.addCleanup(file.close)
        return file

    def assert_one_error(self, result):
        self.assert_reports_error(result)
        self.assertRegex(result[2], r"\Aerror: .*No space left.*\n\Z")

    def test_at_the_end(self):
        old = saved_boot(self)
        self.assert_one_error(finish(start_zri("compare", old, old, stdout=self.full())))

    def test_of_the_standard_error(self):
        for arguments, expected in ((("compare", "none.json", "none.json"), 1), (("unknown",), 2)):
            with self.subTest(arguments):
                code, out, _ = finish(start_zri(*arguments, stderr=self.full()))
                self.assertEqual((code, out), (expected, ""))

    def test_as_it_goes(self):
        host = start_zri("watch", "127.0.0.1", "--port", str(self.port), stdout=self.full())
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(HELLO)
        self.assert_one_error(finish(host))


@unittest.skipIf(sys.platform == "win32", "needs a shell that can close the standard output")
class NoOutputTest(unittest.TestCase):
    def run_closing(self, redirection, *arguments, **streams):
        command = ["sh", "-c", f'exec "$@" {redirection}', "sh", sys.executable, "-m", "zri", *arguments]
        streams = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **streams}
        return subprocess.run(command, cwd=HOST_DIR, text=True, timeout=20, **streams)

    def run_without_output(self, *arguments):
        done = self.run_closing(">&-", *arguments)
        return done.returncode, done.stderr

    def test_without_the_standard_error(self):
        usage, lacking = saved_usage(self), saved_usage(self, heaps=False)
        self.assertIn("has no heaps", self.run_closing("", "compare", usage, lacking).stderr)
        for arguments, expected in (
            (("compare", "none.json", "none.json"), 1),
            (("compare", usage, lacking), 1),  # an error that ends zri by sys.exit()
            (("unknown",), 2),  # argparse
            ((b"\xff",), 2),  # a name that the encoding does not have
            (("boot", "host", "--save", "x.json"), 2),
        ):
            with self.subTest(arguments):
                done = self.run_closing("2>&-", *arguments)
                self.assertEqual(done.returncode, self.run_closing("2>/dev/null", *arguments).returncode)
                self.assertEqual(done.returncode, expected)
                # The result of the comparison is there before its error. Nothing else is.
                self.assertEqual(done.stdout, self.run_closing("2>/dev/null", *arguments).stdout)

    def test_a_warning_without_the_standard_error(self):
        old, other_board = saved_boot(self), saved_boot(self, board="c")
        done = self.run_closing("2>&-", "compare", old, other_board)
        self.assertEqual(done.returncode, 0)
        self.assertIn("main", done.stdout)
        self.assertNotIn("warning", done.stdout)
        self.assertIn("warning", self.run_closing("", "compare", old, other_board).stderr)

    def test_without_both(self):
        for arguments, expected in ((("compare", "none.json", "none.json"), 1), (("unknown",), 2), (("--help",), 0)):
            with self.subTest(arguments):
                self.assertEqual(self.run_closing(">&- 2>&-", *arguments).returncode, expected)

    def test_one_is_missing_and_the_other_is_a_closed_pipe(self):
        old = saved_boot(self)
        self.assertEqual(self.run_closing("2>&-", "compare", old, old, stdout=closed_pipe(self)).returncode, 141)
        self.assertEqual(self.run_closing(">&-", "completion", "bash", stderr=closed_pipe(self)).returncode, 141)

    def test_version_and_help_end_as_usual(self):
        for argument in ("--version", "--help"):
            with self.subTest(argument):
                code, err = self.run_without_output(argument)
                self.assertEqual(code, 0, err)
                self.assertNotIn("Traceback", err)

    def test_a_command_reports_an_error(self):
        self.assertEqual(self.run_without_output("completion", "bash"), (1, "error: there is no standard output\n"))


class BrokenConnectionTest(unittest.TestCase):
    def test_a_broken_pipe_of_the_connection_is_an_error(self):
        output, errors = io.TextIOWrapper(io.BytesIO()), io.StringIO()
        broken = BrokenPipeError(errno.EPIPE, "Broken pipe")
        with (
            mock.patch.object(sys, "argv", ["zri", "watch", "127.0.0.1"]),
            mock.patch.object(sys, "stdout", output),
            mock.patch.object(sys, "stderr", errors),
            mock.patch.object(cli, "open_target", side_effect=broken),
            mock.patch.object(cli.signal, "signal"),
        ):
            code = cli.main()
        self.assertEqual(code, 1)
        self.assertEqual(errors.getvalue(), f"error: {broken}\n")


class KindOfFailureTest(unittest.TestCase):
    def write_fails(self, error, platform, pipe):
        """Return what Output raises when a write fails with this, on a pipe or a file."""
        if pipe:
            reading, fd = os.pipe()
            self.addCleanup(os.close, reading)
        else:
            fd, name = tempfile.mkstemp()
            self.addCleanup(os.remove, name)
        self.addCleanup(os.close, fd)
        stream = mock.Mock(**{"write.side_effect": error, "fileno.return_value": fd})
        with mock.patch.object(sys, "platform", platform):
            try:
                Output(stream).write("text")
            except (OSError, OutputClosed) as raised:
                return type(raised)

    def test_only_a_closed_reader_counts(self):
        invalid = OSError(errno.EINVAL, "Invalid argument")  # what Windows may say for a closed pipe
        full = OSError(errno.ENOSPC, "No space left on device")
        for case, error, platform, pipe, expected in (
            ("broken pipe", BrokenPipeError(errno.EPIPE, "Broken pipe"), "linux", True, OutputClosed),
            ("a pipe on Windows", invalid, "win32", True, OutputClosed),
            ("a file on Windows", invalid, "win32", False, OSError),
            ("elsewhere", invalid, "linux", True, OSError),
            ("a full disk", full, "win32", True, OSError),
        ):
            with self.subTest(case):
                self.assertIs(self.write_fails(error, platform, pipe), expected)


if __name__ == "__main__":
    unittest.main()
