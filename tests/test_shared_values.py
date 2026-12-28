"""Values that are written in more than one language. A change on one side only fails here.

What is written twice in Python is one constant there, so only the other languages are compared with it.
The answers of zri serve, and the number of their format, are in test_api_types.py.
"""

import re
import sys
import unittest
from pathlib import Path

from host_cli import HOST_DIR

sys.path.insert(0, str(HOST_DIR))

from zri.api import LONGEST_TRACE_MS  # noqa: E402
from zri.compare import DEFAULT_LIMIT_MS, DEFAULT_LIMIT_PERCENT  # noqa: E402
from zri.compare_usage import DEFAULT_LIMIT_BYTES, DEFAULT_LIMIT_CPU  # noqa: E402
from zri.threads import DEFAULT_STACK_LIMIT  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
