"""The stand-ins for the Target that the browser tests use (#176)."""

import socket
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "e2e"))

from backend import Target, looks  # noqa: E402


@unittest.skipIf(sys.platform == "win32", "the port is not held on Windows")
class StandInPortTest(unittest.TestCase):
    def test_nobody_else_gets_the_port_while_the_stand_in_does_not_listen(self):
        target = Target(b"0.1.0", lambda: looks("worker"))
        self.assert_held(target.port)
        for start in ("first", "again"):
            with self.subTest(start):
                target.start()
                with socket.create_connection(("127.0.0.1", target.port), timeout=5) as client:
                    self.assertTrue(client.recv(1))
                    target.stop()
                self.assert_held(target.port)

    def assert_held(self, port):
        # A port that is bound is also not given to a server that asks for any port.
        with socket.socket() as other, self.assertRaises(OSError):
            other.bind(("127.0.0.1", port))
        # The browser tests expect this from a stopped Target.
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection(("127.0.0.1", port), timeout=5)


if __name__ == "__main__":
    unittest.main()
