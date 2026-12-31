"""How the Target tests wait for a firmware in QEMU (#47)."""

import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from zephyr_target import SECONDS_AFTER_THE_START, wait_for_hello

BANNER = b"*** Booting Zephyr OS build v4.5.1 ***\n"


class WaitForHelloTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.console = Path(directory.name, "console.txt")
        self.console.write_bytes(b"SeaBIOS\n")
        # Like QEMU, it accepts connections from the start.
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        self.port = self.server.getsockname()[1]

    def test_connects_once_and_only_after_the_start(self):
        early = []

        def run_firmware():
            self.server.settimeout(0.5)
            try:
                early.append(self.server.accept()[0])
            except TimeoutError:
                pass
            self.console.write_bytes(b"SeaBIOS\n" + BANNER)
            self.server.settimeout(10)
            connection, _ = self.server.accept()
            with connection:
                time.sleep(1.5)  # a busy computer
                connection.sendall(b"{")

        firmware = threading.Thread(target=run_firmware)
        firmware.start()
        wait_for_hello(self.port, self.console, lambda: True)
        firmware.join()
        self.assertEqual(early, [])
        self.server.settimeout(0.2)
        with self.assertRaises(TimeoutError):  # no connection was given up
            self.server.accept()

    def test_waits_a_moment_after_the_start(self):
        """A connection right at the start makes QEMU often take 5 s longer (#332)."""
        self.console.write_bytes(BANNER)
        connected = []

        def run_firmware():
            with self.server.accept()[0] as connection:
                connected.append(time.perf_counter())
                connection.sendall(b"{")

        firmware = threading.Thread(target=run_firmware)
        firmware.start()
        # Not time.monotonic(): before Python 3.13, it goes on in steps of 16 ms on Windows (#346).
        began = time.perf_counter()
        wait_for_hello(self.port, self.console, lambda: True)
        firmware.join()
        self.assertGreaterEqual(connected[0] - began, SECONDS_AFTER_THE_START)

    def test_tries_again_when_the_firmware_does_not_listen_yet(self):
        self.console.write_bytes(BANNER)

        def run_firmware():
            self.server.accept()[0].close()
            with self.server.accept()[0] as connection:
                connection.sendall(b"{")

        firmware = threading.Thread(target=run_firmware)
        firmware.start()
        wait_for_hello(self.port, self.console, lambda: True)
        firmware.join()

    def test_shows_the_console_without_a_hello(self):
        for name, is_running, seconds in (("stopped", lambda: False, 30), ("silent", lambda: True, 0.3)):
            with self.subTest(name), self.assertRaisesRegex(AssertionError, "no hello from QEMU\nSeaBIOS"):
                wait_for_hello(self.port, self.console, is_running, seconds)


if __name__ == "__main__":
    unittest.main()
