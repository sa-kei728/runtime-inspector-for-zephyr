"""What zri does when its standard output cannot be written, as docs/interfaces/cli.md says under "Exit codes"."""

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


def closed_pipe(test):
    """Return the writing end of a pipe whose reader is gone, as after head has what it wants."""
    reading, writing = os.pipe()
    os.close(reading)
    test.addCleanup(os.close, writing)
    return writing


def saved_boot(test, name="boot.json", end=1000):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    step = {"level": "EARLY", "function": "a", "device": None, "start": 0, "end": end, "result": 0}
    result = {
        "format": 1, "time": "2026-01-01T00:00:00+00:00", "fw": "1", "board": "b", "zephyr": "4.5.1",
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

    def test_as_it_goes(self):
        host = start_zri("watch", "127.0.0.1", "--port", str(self.port), stdout=self.full())
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(HELLO)
        self.assert_one_error(finish(host))


@unittest.skipIf(sys.platform == "win32", "needs a shell that can close the standard output")
class NoOutputTest(unittest.TestCase):
    def run_without_output(self, *arguments):
        command = ["sh", "-c", 'exec "$@" >&-', "sh", sys.executable, "-m", "zri", *arguments]
        done = subprocess.run(command, cwd=HOST_DIR, capture_output=True, text=True, timeout=20)
        return done.returncode, done.stderr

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
