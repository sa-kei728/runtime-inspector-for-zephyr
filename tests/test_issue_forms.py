"""The issue forms for people and the skill for agents ask for the same sections."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMS = ROOT / ".github/ISSUE_TEMPLATE"
SKILL = ROOT / ".claude/skills/track-work/SKILL.md"


class IssueFormTest(unittest.TestCase):
    def test_forms_and_skill_have_the_same_sections(self):
        rows = re.findall(r"^\| `(\w+)` \| .+ \| (.+) \|$", SKILL.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertEqual([kind for kind, _ in rows], ["Bug", "Feature", "Task"])
        for kind, sections in rows:
            with self.subTest(kind):
                form = (FORMS / f"{kind.lower()}.yml").read_text(encoding="utf-8")
                self.assertRegex(form, rf"(?m)^type: {kind}$")
                self.assertEqual(re.findall(r"^ +label: (.+)$", form, re.MULTILINE), sections.split(", "))


if __name__ == "__main__":
    unittest.main()
