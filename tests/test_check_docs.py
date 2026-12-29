"""Tests for scripts/check_docs.py."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from check_docs import check  # noqa: E402

REQUIREMENTS = """
| ID | 要求 | 理由 | 優先度 | 対応 |
|---|---|---|---|---|
| REQ-001 | a | r | 必須 | F01 |
| REQ-002 | b | r | 必須 | 手引き |
"""
FEATURE = """
| 項目 | 内容 |
|---|---|
| 状態 | 未着手 |
| 対応する要求 | REQ-001 |
| テスト | なし |
"""
PLAN = """
| 番号 | 確かめること | 要求 |
|---|---|---|
| E2E-01 | a | REQ-001, REQ-002 |
"""
STATUS = """
| 機能 | 内容 | 状態 |
|---|---|---|
| [F01](features/F01-a.md) | a | 未着手 |
"""


class CheckDocsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write("docs/requirements.md", REQUIREMENTS)
        self.write("docs/features/F01-a.md", FEATURE)
        self.write("docs/STATUS.md", STATUS)
        self.write("docs/architecture.md", "`boot.py`、sent.c")
        self.write("docs/e2e.md", PLAN)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def assert_problem(self, expected):
        problems = check(self.root)
        self.assertTrue(any(expected in p for p in problems), problems)

    def test_consistent_documents_pass(self):
        self.assertEqual(check(self.root), [])

    def test_this_repository_passes(self):
        self.assertEqual(check(ROOT), [])

    def test_undefined_requirement(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("REQ-001", "REQ-001, REQ-009"))
        self.assert_problem("REQ-009 is not defined")

    def test_requirement_missing_from_feature(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | r | 必須 | F01 |\n")
        self.assert_problem("F01: REQ-003 is missing")

    def test_feature_missing_from_requirement(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("REQ-001", "REQ-001, REQ-002"))
        self.assert_problem("REQ-002 does not list F01")

    def test_requirement_without_specification(self):
        self.write("docs/requirements.md", REQUIREMENTS.replace("F01", "F01, F02"))
        self.assert_problem("points to F02, which has no specification")

    def test_uncovered_requirement(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | r | 必須 | - |\n")
        self.assert_problem("REQ-003 is not covered")

    def test_duplicate_requirement(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-001 | c | r | 必須 | F01 |\n")
        self.assert_problem("REQ-001 is defined twice")

    def test_requirement_without_a_reason(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | | 必須 | 手引き |\n")
        self.assert_problem("REQ-003 has no reason")

    def test_withdrawn_requirement_needs_no_feature(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | r | 取り下げ | - |\n")
        self.assertEqual(check(self.root), [])

    def test_unknown_state(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("未着手", "たぶん完了"))
        self.assert_problem("状態 must be one of")

    def test_done_needs_a_test(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("未着手", "完了"))
        self.write("docs/STATUS.md", STATUS.replace("未着手", "完了"))
        self.assert_problem("完了 needs at least one test file")

    def test_tests_of_the_dashboard_and_the_site(self):
        for test in ("web/src/a.test.ts", "site/tests/a.spec.js"):
            with self.subTest(test):
                self.write("docs/features/F01-a.md", FEATURE.replace("なし", f"`{test}`"))
                self.assert_problem(f"{test} does not exist")
                self.write(test, "")
                self.assertEqual(check(self.root), [])

    def finish(self, conditions, test):
        done = FEATURE.replace("未着手", "完了").replace("なし", "`tests/test_a.py`")
        self.write("docs/features/F01-a.md", f"{done}\n| 番号 | 条件 | 要求 |\n|---|---|---|\n{conditions}")
        self.write("docs/STATUS.md", STATUS.replace("未着手", "完了"))
        self.write("tests/test_a.py", test)

    def test_done_with_a_test_passes(self):
        self.finish("| F01-1 | a | REQ-001 |\n| F01-2 | b | REQ-001 |\n", '"""F01-1"""\ndef test_f01_2_b(): pass')
        self.assertEqual(check(self.root), [])
        (self.root / "tests/test_a.py").unlink()
        self.assert_problem("tests/test_a.py does not exist")

    def test_done_needs_a_condition(self):
        self.finish("", "")
        self.assert_problem("完了 needs at least one acceptance condition")

    def test_condition_that_no_test_names(self):
        self.finish("| F01-1 | a | REQ-001 |\n", "def test_f01_10_a(): pass")
        self.assertEqual(
            check(self.root),
            [
                "tests/test_a.py: F01-10 is not defined in any specification",
                "F01: no test of this feature names F01-1",
            ],
        )

    def test_condition_of_an_unfinished_feature_needs_no_test(self):
        self.write("docs/features/F01-a.md", FEATURE + "\n| 番号 | 条件 | 要求 |\n|---|---|---|\n| F01-1 | a | REQ-001 |\n")
        self.assertEqual(check(self.root), [])

    def test_requirement_without_a_condition(self):
        self.write("docs/requirements.md", REQUIREMENTS.replace("手引き", "F01"))
        self.finish("| F01-1 | a | REQ-001 |\n", "# F01-1")
        self.write("docs/features/F01-a.md", (self.root / "docs/features/F01-a.md").read_text(encoding="utf-8")
                   .replace("対応する要求 | REQ-001", "対応する要求 | REQ-001, REQ-002"))  # fmt: skip
        self.assertEqual(check(self.root), ["F01: no acceptance condition is for REQ-002"])

    def test_condition_without_the_right_requirement(self):
        self.finish("| F01-1 | a | REQ-001 |\n| F01-2 | b | - |\n| F01-3 | c | REQ-002 |\n", "# F01-1, F01-2, F01-3")
        self.assertEqual(
            check(self.root),
            ["F01: F01-2 names no requirement", "F01: F01-3 names REQ-002, which is missing from 対応する要求"],
        )

    def test_wrong_condition_numbers(self):
        self.finish("| F01-1 | a | REQ-001 |\n| F01-1 | b | REQ-001 |\n| F02-1 | c | REQ-001 |\n", "# F01-1, F02-1")
        self.assert_problem("F01-1 is defined twice")
        self.assert_problem("F02-1 belongs to another feature")

    def test_status_disagrees(self):
        self.write("docs/STATUS.md", STATUS.replace("未着手", "作業中"))
        self.assert_problem("STATUS.md: F01 is '作業中'")

    def test_source_file_missing_from_the_architecture(self):
        for name in ("host/zri/__init__.py", "host/zri/boot.py", "target/src/sent.c"):
            self.write(name, "")
        self.assertEqual(check(self.root), [])
        self.write("host/zri/oot.py", "")
        self.write("target/src/new.c", "")
        self.assertEqual(
            check(self.root),
            [
                "architecture.md: host/zri/oot.py is not in the diagrams",
                "architecture.md: target/src/new.c is not in the diagrams",
            ],
        )

    def test_broken_link(self):
        self.write("README.md", "[a](docs/none.md) [b](https://example.com) `[c](x.md)`")
        problems = check(self.root)
        self.assertEqual(problems, ["README.md: broken link docs/none.md"])

    def test_link_to_a_heading(self):
        self.write("docs/a.md", "# A\n\n## `main`の保護\n\n## Twice\n\n## Twice\n\n```sh\n# no heading\n```\n")
        self.write("README.md", "[a](docs/a.md#mainの保護) [b](docs/a.md#twice-1) [c](#start)\n\n## Start\n")
        self.assertEqual(check(self.root), [])
        self.write("README.md", "[a](docs/a.md#twice-2) [b](docs/a.md#no-heading) [c](#end)\n\n## Start\n")
        broken = [f"README.md: broken link {link}" for link in ("docs/a.md#twice-2", "docs/a.md#no-heading", "#end")]
        self.assertEqual(check(self.root), broken)

    def test_translation_with_another_shape(self):
        text = "## A\n\n### B\n\n- c\n\n| d |\n|---|\n\n```sh\n# e\nf\n```\n"
        for english, japanese in (("README.md", "README.ja.md"), ("docs/guide/a.md", "docs/ja/guide/a.md")):
            with self.subTest(japanese):
                self.write(english, text)
                self.write(japanese, text.replace("# e\n", ""))  # a comment in the code may differ
                self.assertEqual(check(self.root), [])
                self.write(japanese, "")
                parts = ("1 in", "1 in", "2 in", "1 in", "1 in")
                names = ("headings of level 2", "headings of level 3", "table rows", "list items", "lines of code")
                expected = [f"{japanese}: 0 {name}, but {part} English" for name, part in zip(names, parts)]
                self.assertEqual(check(self.root), expected)
                self.write(japanese, text)

    def test_release_without_japanese_notes(self):
        self.write("docs/releases/README.md", "# Releases\n")
        self.write("docs/releases/v0.1.0.md", "Text.\n")
        self.write("docs/releases/v0.2.0.md", "Text.\n")
        self.write("docs/ja/releases/v0.1.0.md", "説明。\n")
        self.assertEqual(check(self.root), ["docs/releases/v0.2.0.md: the Japanese notes are missing in docs/ja/releases"])

    def test_translation_without_the_english_document(self):
        self.write("docs/ja/a.md", "")
        self.assertEqual(check(self.root), ["docs/ja/a.md: the English document is missing"])

    def test_sections_that_the_instructions_name(self):
        self.write("docs/rules.md", "## 4. 保守\n\n### `main`の保護\n")
        agents = '`docs/rules.md` says more under "`main`の保護". `docs/rules.md` lists the places under `保守`.'
        self.write("AGENTS.md", agents)
        self.assertEqual(check(self.root), [])
        self.write("docs/rules.md", "## 4. ルール\n")
        problem = "AGENTS.md: docs/rules.md has no section"
        self.assertEqual(check(self.root), [f"{problem} `main`の保護", f"{problem} 保守"])

    def assert_tables(self, text, *expected):
        """Check a document in two folders. Each expected problem is (line number, the start of its text)."""
        for name in ("README.md", "web/README.md"):
            with self.subTest(name=name, text=text):
                self.write(name, text)
                problems = check(self.root)
                self.assertEqual(len(problems), len(expected), problems)
                for problem, (number, start) in zip(problems, expected):
                    self.assertTrue(problem.startswith(f"{name}:{number}: {start}"), problem)
                (self.root / name).unlink()

    def test_table_without_a_header_and_a_delimiter_row(self):
        no_start = "table does not start with"
        table = "| a | b |\n|---|---|\n| 1 | 2 |\n"
        self.assert_tables(f"{table}\n| 3 | 4 |\n| 5 | 6 |\n", (5, no_start))
        self.assert_tables("| a | b |\n| 1 | 2 |\n", (1, no_start))
        self.assert_tables("|---|---|\n| 1 | 2 |\n", (1, no_start))
        self.assert_tables("| a | b |\n\n|---|---|\n| 1 | 2 |\n", (1, no_start), (3, no_start))
        self.assert_tables("- item\n\n  | a |\n\n> | b |\n", (3, no_start), (5, no_start))

    def test_row_with_another_number_of_columns(self):
        table = "| a | b |\n|---|---|\n"
        one, three = "table row has 1 columns", "table row has 3 columns"
        self.assert_tables(f"{table}| 1 |\n| 1 | 2 |\n| 1 | 2 | 3 |\n", (3, one), (5, three))
        self.assert_tables("| a | b |\n|---|\n| 1 |\n", (2, one))
        self.assert_tables(f"{table}text right after the table\n", (3, one))
        self.assert_tables("a | b\n--|--\n1 | 2 | 3\n", (3, three))
        self.assert_tables("> | a | b |\n> |---|---|\n> | 1 |\n", (3, one))
        self.assert_tables("- item\n\n      {'| a | b |'}\n\n1. item\n\n   | a | b |\n   |:--|--:|\n   | 1 |\n", (9, one))
        # GitHub splits a cell at | even in code, and drops the value that is left over.
        self.assert_tables(f"{table}| `x|y` | 2 |\n", (3, three))

    def test_pipes_in_code_and_escaped_pipes_are_not_reported(self):
        self.assert_tables("| a | b |\n|---|---|\n| `x\\|y` | 1 \\| 2 |\n| 3 | 4\\| |\n")
        self.assert_tables("Run `a | b`.\n\n`|` separates cells.\n")
        for code in (
            "```sh\n| a |\n```\n",
            "~~~\n| a |\n```\n| b |\n~~~\n",
            "````md\n```\n| a |\n```\n````\n",
            "- item\n\n  ```\n  | a |\n  ```\n",
            "- ```\n  | a |\n  ```\n",
            "> ```\n> | a |\n> ```\n",
            "text\n\n    | a |\n\n    | b |\n",
        ):
            self.assert_tables(code)
        no_start = "table does not start with"
        self.assert_tables("```\ncode\n```\n\n| a |\n", (5, no_start))
        # A block that is not closed ends with the quote or the list item that holds it.
        self.assert_tables("> ```\n> code\n\n| a |\n", (4, no_start))
        self.assert_tables("- item\n\n  ```\n  code\n\n| a |\n", (6, no_start))

    def test_table_ends_where_another_block_starts(self):
        table = "| a | b |\n|---|---|\n| 1 | 2 |\n"
        for after in ("\ntext\n", "# title\n", "- item\n", "> quote\n", "```\n| a |\n```\n", "<!-- comment -->\n"):
            self.assert_tables(table + after)


if __name__ == "__main__":
    unittest.main()
