"""What the converter of Zephyr gets as standard input (#293)."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fake_zephyr import make_tree
from host_cli import HOST_DIR
from test_f08_host import TRACE

# Converts as zri trace does, and then as zri serve does.
PROGRAM = """\
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from zri.zephyr_tree import Conversions, ZephyrTree

zephyr, folder, data = ZephyrTree(Path(sys.argv[2])), Path(sys.argv[3]), bytes.fromhex(sys.argv[4])
zephyr.save(folder, data, 20)
zephyr.convert(folder)
print((folder / "trace.json").read_text(), flush=True)
print(Conversions().convert(zephyr, data, 20)[1].decode(), flush=True)
"""


class ConverterInputTest(unittest.TestCase):
    def test_the_converter_does_not_wait_for_the_input_of_the_host(self):
        """On Windows, Python does not even start while another program reads the pipe that it inherits."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        converter = make_tree(folder / "zephyr") / "scripts/tracing/ctf2perfetto.py"
        converter.write_text(converter.read_text(encoding="utf-8") + "assert sys.stdin.read() == ''\n", encoding="utf-8")
        command = [sys.executable, "-c", PROGRAM, HOST_DIR, folder / "zephyr", folder / "trace", TRACE.hex()]
        # The pipe stays open while the program runs, and nobody writes to it. communicate() would close it.
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as program:
            try:
                self.assertEqual(program.wait(timeout=20), 0)
            except subprocess.TimeoutExpired:
                program.stdin.close()  # ends the converter, and with it the program
                self.fail("the converter waits for the input of the Host")
            self.assertEqual(program.stdout.read(), "2 events for Perfetto\n" * 2)


if __name__ == "__main__":
    unittest.main()
