"""The ports that the Target tests build into their firmware (#151)."""

import socket
import sys
import unittest

from zephyr_target import reserve_port


@unittest.skipIf(sys.platform == "win32", "nothing is built on Windows")
class ReservePortTest(unittest.TestCase):
    def setUp(self):
        self.cleanups = []
        self.port = reserve_port(self.cleanups.append)
        self.addCleanup(self.release)

    def release(self):
        while self.cleanups:
            self.cleanups.pop()()

    def test_nobody_else_gets_the_port_until_the_cleanup(self):
        # A port that is bound is also not given to a server that asks for any port.
        with socket.socket() as other, self.assertRaises(OSError):
            other.bind(("127.0.0.1", self.port))
        self.release()
        with socket.socket() as other:
            other.bind(("127.0.0.1", self.port))

    def test_a_target_can_listen(self):
        # The test waits for a Target by this error.
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection(("127.0.0.1", self.port), timeout=5)
        # As the agent does, on all addresses, and QEMU, on one. create_server() sets SO_REUSEADDR.
        for address in ("", "127.0.0.1"):
            with self.subTest(address), socket.create_server((address, self.port)):
                socket.create_connection(("127.0.0.1", self.port), timeout=5).close()


if __name__ == "__main__":
    unittest.main()
