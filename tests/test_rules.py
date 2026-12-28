"""The files that keep the rules of maintenance in docs/rules.md running."""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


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
