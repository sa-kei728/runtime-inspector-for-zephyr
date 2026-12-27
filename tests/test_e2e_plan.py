"""F16-1: scripts/check_docs.py compares docs/e2e.md with the requirements."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_docs import check  # noqa: E402

REQUIREMENTS = """
| ID | 要求 | 理由 | 優先度 | 対応 |
|---|---|---|---|---|
| REQ-001 | a | r | 必須 | 手引き |
| REQ-002 | b | r | 必須 | 手引き |
| REQ-003 | c | r | 推奨 | 手引き |
| REQ-004 | d | r | 取り下げ | - |
"""
PLAN = """
| 番号 | 確かめること | 要求 |
|---|---|---|
| E2E-01 | a | REQ-001, REQ-002 |
"""


UNKNOWN = "F99" + "-1"  # in two parts, because check_docs.py reads this file too


class PlanTest(unittest.TestCase):
    def check(self, plan):
        with tempfile.TemporaryDirectory() as folder:
            docs = Path(folder, "docs")
            docs.mkdir()
            files = {"requirements": REQUIREMENTS, "STATUS": "", "architecture": "", "e2e": plan}
            for name, text in files.items():
                (docs / f"{name}.md").write_text(text, encoding="utf-8")
            return check(Path(folder))

    def test_f16_1_requirement_that_must_be_met_is_missing(self):
        self.assertEqual(self.check(PLAN), [])
        [problem] = self.check(PLAN.replace(", REQ-002", ""))
        self.assertIn("e2e.md: REQ-002 is missing", problem)

    def test_plan_names_what_does_not_exist(self):
        rows = f"| E2E-01 | b | REQ-009 |\n| REQ-004 | {UNKNOWN} | - |\n"
        self.assertEqual(
            self.check(PLAN + rows),
            [
                "e2e.md: E2E-01 is defined twice",
                "e2e.md: REQ-004 is not a valid requirement",
                "e2e.md: REQ-009 is not a valid requirement",
                f"e2e.md: {UNKNOWN} is not defined in any specification",
            ],
        )


if __name__ == "__main__":
    unittest.main()
