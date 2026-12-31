"""Values that are written in more than one language. A change on one side only fails here.

What is written twice in Python is one constant there, so only the other languages are compared with it.
The answers of zri serve, and the number of their format, are in test_api_types.py.
"""

import ast
import re
import sys
import unittest
from pathlib import Path

from host_cli import HOST_DIR

sys.path.insert(0, str(HOST_DIR))

from zri.api import LONGEST_TRACE_MS  # noqa: E402
from zri.compare import DEFAULT_LIMIT_MS, DEFAULT_LIMIT_PERCENT  # noqa: E402
from zri.compare_usage import DEFAULT_LIMIT_BYTES, DEFAULT_LIMIT_CPU  # noqa: E402
from zri.connection import DEFAULT_PORT  # noqa: E402
from zri.reason import KINDS  # noqa: E402
from zri.threads import DEFAULT_STACK_LIMIT  # noqa: E402
from zri.words import REASONS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class SharedValuesTest(unittest.TestCase):
    def written(self, path, pattern):
        """Return what the group of the pattern finds, which must be at exactly one place of the file."""
        found = re.findall(pattern, (ROOT / path).read_text(encoding="utf-8"), re.MULTILINE)
        self.assertEqual(len(found), 1, f"{pattern} in {path}")
        return found[0]

    def number(self, path, pattern):
        return int(self.written(path, pattern))

    def test_longest_trace(self):
        for path, pattern in (
            ("target/src/agent.c", r"^#define LONGEST_TRACE_MS (\d+)$"),
            ("web/src/trace.tsx", r"^const LONGEST_MS = ([\d_]+);$"),
        ):
            with self.subTest(path):
                self.assertEqual(self.number(path, pattern), LONGEST_TRACE_MS)

    def test_port_of_the_agent(self):
        kconfig = self.number("target/Kconfig", r'"TCP port to listen on"\n\trange 1 65535\n\tdefault (\d+)$')
        self.assertEqual(kconfig, DEFAULT_PORT)

    def test_port_in_the_texts_of_the_dashboard(self):
        """Two texts name the port, each in English and in Japanese."""
        texts = (ROOT / "web/src/messages.ts").read_text(encoding="utf-8")
        ports = re.findall(r"(?:it is |省くと|192\.0\.2\.1:)(\d+)", texts)
        self.assertEqual([int(port) for port in ports], [DEFAULT_PORT] * 4)

    def test_port_that_qemu_forwards(self):
        for path in ("target/app/boards/qemu_x86.conf", "target/snippets/zri/qemu_x86.conf"):
            with self.subTest(path):
                pattern = r'^CONFIG_NET_QEMU_USER_EXTRA_ARGS="hostfwd=tcp:127\.0\.0\.1:(\d+)-:(\d+)"$'
                ports = self.written(path, pattern)
                self.assertEqual([int(port) for port in ports], [DEFAULT_PORT] * 2)

    def test_default_length_of_a_trace(self):
        host = self.number("host/zri/__main__.py", r'"--ms", type=recording_time, default=(\d+),')
        web = self.number("web/src/trace.tsx", r'<input type="number" name="ms" [^>]*defaultValue="(\d+)"')
        self.assertEqual(web, host)

    def test_limits_of_a_comparison(self):
        limits = self.written("web/src/limits.ts", r"^export const COMPARE_LIMITS = \{(.*)\};$")
        self.assertEqual(
            {name.strip(): float(value) for name, value in (item.split(":") for item in limits.split(","))},
            {
                "percent": DEFAULT_LIMIT_PERCENT,
                "ms": DEFAULT_LIMIT_MS,
                "bytes": DEFAULT_LIMIT_BYTES,
                "cpu": DEFAULT_LIMIT_CPU,
            },
        )

    def test_stack_limit(self):
        self.assertEqual(self.number("web/src/limits.ts", r"^export const STACK_LIMIT = (\d+);$"), DEFAULT_STACK_LIMIT)

    def test_japanese_reasons(self):
        text = (ROOT / "web/src/reasons.ts").read_text(encoding="utf-8")
        found = re.findall(r"^  (\w+): \([^)]*\) =>\s+([`\"])(.*)\2,$", text, re.MULTILINE)
        web = {kind: re.sub(r"\$\{(\w+)\}", r"{\1}", reason) for kind, _, reason in found}
        self.assertEqual({kind: web.get(kind) for kind in REASONS}, REASONS)

    def test_reasons_of_a_connection_are_all_in_japanese(self):
        used = {"bad_message"}  # the others of backend.py are about traces
        for name in ("connection", "elf", "metrics", "overview", "protocol"):
            tree = ast.parse((HOST_DIR / "zri" / f"{name}.py").read_text(encoding="utf-8"))
            used |= {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and node.value in KINDS}
        self.assertGreater(len(used), 10)
        self.assertEqual(used - REASONS.keys(), set())


if __name__ == "__main__":
    unittest.main()
