"""The files that keep the rules of maintenance in docs/rules.md running."""

import ast
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def helpers_of(path):
    """Return the files of tests/ that a Python file imports, also through each other."""
    found, unread = set(), [path]
    while unread:
        for node in ast.walk(ast.parse(read(unread.pop()))):
            names = [node.module] if isinstance(node, ast.ImportFrom) else []
            names += [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            helpers = {f"tests/{name}.py" for name in names if (ROOT / f"tests/{name}.py").is_file()}
            unread += helpers - found
            found |= helpers
    return found


class RulesTest(unittest.TestCase):
    def test_dependabot_looks_at_every_npm_project(self):
        tracked = subprocess.run(
            ["git", "ls-files", "*package-lock.json"], cwd=ROOT, check=True, capture_output=True, encoding="utf-8"
        ).stdout.split()
        self.assertTrue(tracked)
        [directories] = re.findall(r"directories: \[(.+)\]", read(".github/dependabot.yml"))
        self.assertEqual(sorted(directories.split(", ")), sorted(f"/{Path(path).parent.as_posix()}" for path in tracked))

    def test_the_inspection_has_a_list_to_tick(self):
        self.assertIn("body=@.github/inspection.md", read(".github/workflows/inspection.yml"))
        self.assertRegex(read(".github/inspection.md"), r"(?m)^- \[ \] ")

    def test_the_inspection_asks_for_open_issues_in_a_way_that_finds_them(self):
        """gh issue list --author gives no issue of GitHub Actions, so every run made another one."""
        workflow = read(".github/workflows/inspection.yml")
        self.assertIn("issues?state=open&creator=github-actions%5Bbot%5D", workflow)
        self.assertNotRegex(workflow, r"\$\(gh issue list")

    def test_only_a_pull_request_replaces_its_older_tests(self):
        """GitHub cancels a run that waits in a group when the next one comes, even without cancel-in-progress."""
        [group, cancel] = re.findall(
            r"(?m)^concurrency:\n  group: (.+)\n  cancel-in-progress: (.+)$", read(".github/workflows/test.yml")
        )[0]
        self.assertEqual(group, "test-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}")
        self.assertEqual(cancel, "${{ github.event_name == 'pull_request' }}")

    def test_a_change_of_a_helper_starts_the_tests_of_a_release(self):
        """bench.py called a function by its old name, and the tests of the pull request passed."""
        workflow = read(".github/workflows/e2e.yml")
        [paths] = re.findall(r"(?m)^  pull_request:.*\n    paths:\n((?:      - .+\n)+)", workflow)
        started_by = set(re.findall(r"(?m)^      - (\S+)", paths))
        helpers = helpers_of("web/release/bench.py")
        self.assertTrue(helpers)
        self.assertEqual(helpers - started_by, set())

    def test_the_rules_for_c_are_those_of_the_zephyr_of_the_tests(self):
        [version] = re.findall(r"default: (v[\d.]+)", read(".github/actions/zephyr/action.yml"))
        [rules] = re.findall(r"zephyrproject-rtos/zephyr\n +ref: (\S+)", read(".github/workflows/test.yml"))
        self.assertEqual(rules, version)

    def test_external_actions_are_pinned(self):
        for path in [*ROOT.glob(".github/workflows/*.yml"), *ROOT.glob(".github/actions/*/action.yml")]:
            for action in re.findall(r"uses: ([^.\s]\S*)", path.read_text(encoding="utf-8")):
                with self.subTest(file=path.name, action=action):
                    self.assertRegex(action, r"@[0-9a-f]{40}$")


if __name__ == "__main__":
    unittest.main()
