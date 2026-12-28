"""Tests for scripts/check_code.py, without the tools that it runs."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_code import compare  # noqa: E402


def error(file, code, line=1):
    return {"file": file, "code": code, "line": line, "message": f"wrong in line {line}"}


class CompareTest(unittest.TestCase):
    def test_known_errors_pass(self):
        self.assertEqual(compare([error("a.py", "arg-type")], {"a.py": {"arg-type": 1}}), [])
        self.assertEqual(compare([], {}), [])

    def test_one_more_error_shows_all_that_it_can_be(self):
        errors = [error("a.py", "arg-type", 3), error("a.py", "arg-type", 7), error("a.py", "misc", 9)]
        first, *others = compare(errors, {"a.py": {"arg-type": 1, "misc": 1}})
        self.assertIn("a.py: 2 errors [arg-type], known: 1", first)
        self.assertEqual(others, ["  a.py:3: wrong in line 3", "  a.py:7: wrong in line 7"])

    def test_error_in_a_file_that_has_none(self):
        self.assertEqual(len(compare([error("new.py", "no-untyped-def")], {"a.py": {}})), 2)

    def test_an_error_does_not_make_room_for_another_kind(self):
        problems = compare([error("a.py", "misc")], {"a.py": {"arg-type": 1}})
        self.assertRegex("\n".join(problems), r"(?s)only 0 of 1 errors \[arg-type\].*1 errors \[misc\], known: 0")

    def test_fewer_errors_ask_for_a_shorter_list(self):
        [problem] = compare([], {"gone.py": {"misc": 2}})
        self.assertIn("only 0 of 2 errors [misc] are left. Run this with --update", problem)


if __name__ == "__main__":
    unittest.main()
