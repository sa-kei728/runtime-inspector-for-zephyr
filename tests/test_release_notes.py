"""Tests for scripts/release_notes.py, with a small repository of their own."""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from release_notes import notes  # noqa: E402

# Not the settings of the person who runs the tests.
SETTINGS = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    **{f"GIT_{who}_{what}": "test" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")},
}


def write_notes(root, version, english="Text.", japanese="説明。"):
    for folder, text in (("docs/releases", english), ("docs/ja/releases", japanese)):
        (root / folder).mkdir(parents=True, exist_ok=True)
        (root / folder / f"{version}.md").write_text(f"{text}\n", encoding="utf-8")


def body(changes, english="Text.", japanese="説明。"):
    """Return the whole notes, with what comes before the changes."""
    start = "日本語の説明は、英語の説明の後にあります。"
    return f"{start}\n\n# English\n\n{english}\n\n# 日本語\n\n{japanese}\n\n{changes}"


class ReleaseNotesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.root = self.folder / "repository"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("Start the project")

    def git(self, *arguments):
        subprocess.run(["git", *arguments], cwd=self.root, env={**os.environ, **SETTINGS}, check=True)

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def merge(self, number, title):
        self.git("switch", "-q", "-c", "work")
        self.commit("A step on the way")
        self.git("switch", "-q", "main")
        message = f"Merge pull request #{number} from someone/work"
        self.git("merge", "-q", "--no-ff", "work", "-m", message, "-m", title)
        self.git("branch", "-q", "-D", "work")

    def release(self, version, **texts):
        write_notes(self.root, version, **texts)
        self.git("tag", version)

    def test_first_release(self):
        self.merge(1, "feat: 起動時間を表示する")
        self.release("v0.1.0", english="The first version", japanese="最初の版")
        changes = "# Changes / 変更\n\n- feat: 起動時間を表示する (#1)\n- Start the project\n"
        self.assertEqual(notes(self.root, "v0.1.0"), body(changes, "The first version", "最初の版"))

    def test_only_the_changes_since_the_release_before(self):
        self.merge(1, "one")
        self.release("v0.9.0")
        self.merge(2, "two")
        self.commit("Without a pull request")
        self.release("v0.10.0")
        self.merge(3, "three")
        self.release("v0.11.0")
        expected = body("# Changes since v0.9.0 / v0.9.0からの変更\n\n- Without a pull request\n- two (#2)\n")
        self.assertEqual(notes(self.root, "v0.10.0"), expected)
        self.assertIn("since v0.10.0 / v0.10.0からの変更\n\n- three (#3)\n", notes(self.root, "v0.11.0"))

        # The same later, and in another clone.
        self.merge(4, "four")
        self.git("clone", "-q", ".", str(self.folder / "clone"))
        write_notes(self.folder / "clone", "v0.10.0")
        self.assertEqual(notes(self.folder / "clone", "v0.10.0"), expected)

    def test_release_after_a_candidate(self):
        self.release("v1.0.0-rc1")
        self.merge(1, "one")
        self.release("v1.0.0")
        self.merge(2, "two")
        self.release("v1.1.0")
        self.assertIn("since v1.0.0-rc1 / v1.0.0-rc1からの変更\n\n- one (#1)\n", notes(self.root, "v1.0.0"))
        self.assertIn("since v1.0.0 / v1.0.0からの変更\n\n- two (#2)\n", notes(self.root, "v1.1.0"))

    def test_what_is_missing(self):
        for folder in ("docs/releases", "docs/ja/releases"):
            write_notes(self.root, "v0.1.0")
            (self.root / folder / "v0.1.0.md").unlink()
            missing = re.escape(str(Path(folder, "v0.1.0.md")))  # with "\\" on Windows
            with self.subTest(folder), self.assertRaisesRegex(FileNotFoundError, f"write the notes.*{missing}"):
                notes(self.root, "v0.1.0")
        write_notes(self.root, "v0.1.0")
        with self.assertRaisesRegex(ValueError, "there is no tag v0.1.0"):
            notes(self.root, "v0.1.0")
        with self.assertRaisesRegex(ValueError, "must be like"):
            notes(self.root, "../v0.1.0")

    def test_clone_without_the_history(self):
        self.release("v0.1.0")
        self.commit("Another")
        self.git("tag", "v0.2.0")
        clone = self.folder / "clone"
        self.git("clone", "-q", "--depth", "1", self.root.as_uri(), str(clone))
        write_notes(clone, "v0.2.0")
        with self.assertRaisesRegex(ValueError, "unshallow"):
            notes(clone, "v0.2.0")


if __name__ == "__main__":
    unittest.main()
