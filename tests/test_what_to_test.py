"""Tests for scripts/what_to_test.py, with a small repository of their own."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from what_to_test import what_to_test  # noqa: E402

# Not the settings of the person who runs the tests.
SETTINGS = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    **{f"GIT_{who}_{what}": "test" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")},
}
MAIN = "refs/heads/main"


class WhatToTestTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q", "-b", "main")
        self.commit("target/src/agent.c", "docs/a.md")

    def git(self, *arguments):
        subprocess.run(["git", *arguments], cwd=self.root, env={**os.environ, **SETTINGS}, check=True, stdout=subprocess.DEVNULL)

    def commit(self, *paths, text="new"):
        for path in paths:
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "a")

    def merge(self, *paths, main_moves=False):
        """Merge a change of these files, as GitHub does for the test of a pull request and on main."""
        self.git("switch", "-q", "-c", "work")
        self.commit(*paths, text="changed")
        self.git("switch", "-q", "main")
        if main_moves:
            self.commit("host/other.py")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "work")

    def ask(self, event, ref, passed=True):
        return what_to_test(self.root, event, ref, lambda commit: passed)

    def test_pull_request_with_documents_only(self):
        self.merge("README.ja.md", "docs/images/日本 語.png", "web/README.md", "site/sidebars.js",
                   ".claude/skills/a/SKILL.md", ".github/ISSUE_TEMPLATE/bug.yml")  # fmt: skip
        self.assertEqual(self.ask("pull_request", "refs/pull/1/merge"), "documents")

    def test_pull_request_that_can_change_a_result(self):
        test_yml = ".github/workflows/test.yml"
        plan = "docs/e2e.md"  # which the dashboard reads
        for path in ("target/src/agent.c", "web/src/a.md.ts", "tests/a.py", "scripts/a.py", test_yml, "LICENSE", plan):
            with self.subTest(path):
                self.merge("docs/a.md", path)
                self.assertEqual(self.ask("pull_request", "refs/pull/1/merge"), "all")
                self.git("reset", "-q", "--hard", "HEAD^1")
                self.git("branch", "-q", "-D", "work")

    def test_source_that_becomes_a_document_counts_as_a_change(self):
        self.git("switch", "-q", "-c", "work")
        self.git("mv", "target/src/agent.c", "docs/agent.c")
        self.git("commit", "-q", "-m", "a")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "work")
        self.assertEqual(self.ask("pull_request", "refs/pull/1/merge"), "all")

    def test_main_with_the_files_of_a_tested_pull_request(self):
        self.merge("target/src/agent.c")
        self.assertEqual(self.ask("push", MAIN), "none")
        self.assertEqual(self.ask("push", MAIN, passed=False), "all")

    def test_main_that_moved_meanwhile(self):
        self.merge("target/src/agent.c", main_moves=True)
        self.assertEqual(self.ask("push", MAIN), "all")

    def test_main_that_moved_and_back(self):
        self.git("switch", "-q", "-c", "work")
        self.commit("target/src/agent.c", text="changed")
        self.git("switch", "-q", "main")
        self.commit("host/other.py")
        self.git("revert", "--no-edit", "HEAD")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "work")
        self.assertEqual(self.ask("push", MAIN), "all")

    def test_second_of_two_pull_requests_on_top_of_each_other(self):
        self.git("switch", "-q", "-c", "first")
        self.commit("host/first.py")
        self.git("switch", "-q", "-c", "second")
        self.commit("host/second.py")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "first")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "second")
        self.assertEqual(self.ask("push", MAIN), "none")

    def test_documents_on_top_of_a_merge_that_only_main_tests(self):
        """So the run of the first merge has to finish. The concurrency in test.yml sees to that."""
        self.merge("target/src/agent.c", main_moves=True)
        self.assertEqual(self.ask("push", MAIN), "all")
        self.git("branch", "-q", "-D", "work")
        self.merge("docs/a.md")
        self.assertEqual(self.ask("pull_request", "refs/pull/2/merge"), "documents")
        self.assertEqual(self.ask("push", MAIN), "none")

    def test_main_with_a_conflict_on_the_way(self):
        self.git("switch", "-q", "-c", "work")
        self.commit("target/src/agent.c", text="changed")
        self.git("switch", "-q", "main")
        self.commit("target/src/agent.c", text="other")
        self.git("revert", "--no-edit", "HEAD")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "work")
        self.assertEqual(self.ask("push", MAIN), "all")

    def test_commit_without_a_pull_request(self):
        self.commit("docs/a.md", text="changed")
        self.assertEqual(self.ask("push", MAIN), "all")

    def test_release_and_start_by_hand(self):
        self.merge("docs/a.md")
        self.assertEqual(self.ask("push", "refs/tags/v1.2.3"), "all")
        self.assertEqual(self.ask("workflow_dispatch", MAIN), "all")


if __name__ == "__main__":
    unittest.main()
