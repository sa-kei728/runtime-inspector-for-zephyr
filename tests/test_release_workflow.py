"""F16-5, F16-6: what GitHub Actions does before it makes the draft of a release.

GitHub skips a job when one of the jobs that it needs has failed, unless the job has a condition of its own.
"""

import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github/workflows"


def jobs(text):
    """Return the text of each job. Every job starts with its name, indented by two spaces."""
    parts = re.split(r"^  ([\w-]+):\n", text.partition("\njobs:\n")[2], flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


class ReleaseWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.release = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        cls.e2e = (WORKFLOWS / "e2e.yml").read_text(encoding="utf-8")
        cls.jobs = jobs(cls.release)

    def test_f16_5_the_tests_can_run_before_there_is_a_tag(self):
        self.assertRegex(self.e2e, r"(?m)^  workflow_dispatch:")

    def test_f16_5_no_draft_when_the_end_to_end_tests_fail(self):
        self.assertIn("uses: ./.github/workflows/e2e.yml", self.jobs["e2e"])
        self.assertRegex(self.jobs["draft"], r"(?m)^    needs: \[test, e2e\]$")
        self.assertNotRegex(self.jobs["draft"], r"(?m)^    if:")
        for text in (self.release, self.e2e):
            self.assertNotIn("continue-on-error", text)
        makers = [name for name, job in self.jobs.items() if "gh release create" in job]
        self.assertEqual(makers, ["draft"])

    def test_the_draft_is_a_normal_release(self):
        """D-302: GitHub never shows a prerelease as the latest release."""
        by_hand = (WORKFLOWS.parent.parent / "docs/releases/README.md").read_text(encoding="utf-8")
        for text in (self.jobs["draft"], by_hand):
            self.assertIn("gh release create", text)
            self.assertNotIn("--prerelease", text)

    def test_f16_6_the_draft_gets_the_files_that_were_tested_and_the_results(self):
        [upload] = re.findall(r"name: release\n +path: \|\n((?: +build/.+\n)+)", self.e2e)
        self.assertEqual(upload.split(), ["build/zri-*.zip", "build/zri_*_all.deb", "build/e2e-*.md"])
        self.assertIn('"zri-$GITHUB_REF_NAME.zip" "zri-window-$GITHUB_REF_NAME-win-amd64.zip"', self.jobs["draft"])
        self.assertIn('zri_*_all.deb "e2e-$GITHUB_REF_NAME.md"', self.jobs["draft"])
        self.assertLess(self.e2e.index("ZRI_DEB=$package"), self.e2e.index("name: release\n"))
        windows = jobs(self.e2e)["windows"]
        self.assertIn("needs: e2e\n", windows)
        self.assertLess(windows.index("ZRI_WINDOW=$package"), windows.index("path: build/zri-window-*.zip\n"))
        for script in ("make_release.py", "make_deb.py", "make_windows.py"):
            self.assertNotIn(script, self.release)  # nobody packs them a second time


if __name__ == "__main__":
    unittest.main()
