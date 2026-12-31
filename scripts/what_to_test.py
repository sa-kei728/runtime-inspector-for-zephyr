#!/usr/bin/env python3
"""Print what GitHub Actions has to test for the commit that is checked out: all, documents, or none.

Usage: python3 scripts/what_to_test.py

- none: main got exactly the files of a pull request whose checks have passed.
- documents: a pull request changes only files that neither the firmware, the host, nor the dashboard uses.
- all: everything else, such as a release.

Needs both parents of the commit with their history, and on main also GitHub CLI with the permission checks: read.
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDERS_OF_DOCUMENTS = ("docs/", "site/", ".claude/skills/", ".github/ISSUE_TEMPLATE/")
READ_BY_THE_DASHBOARD = "docs/e2e.md"  # web/release/report.ts reads its tables, and a test the real file.


def what_to_test(root: Path, event: str, ref: str, has_passed: Callable[[str], bool]) -> str:
    """has_passed tells whether all checks of a commit have passed."""
    _, *parents = _git(root, "rev-list", "--parents", "-n", "1", "HEAD").split()
    if len(parents) != 2:
        return "all"
    base, head = parents
    if event == "pull_request":
        files = _git(root, "diff", "--name-only", "--no-renames", "-z", base, "HEAD").split("\0")[:-1]
        return "documents" if files and all(map(_is_document, files)) else "all"
    if event == "push" and ref == "refs/heads/main":
        return "none" if _same_files_were_tested(root, base, head) and has_passed(head) else "all"
    return "all"


def _is_document(path: str) -> bool:
    return path != READ_BY_THE_DASHBOARD and (path.endswith(".md") or path.startswith(FOLDERS_OF_DOCUMENTS))


def _same_files_were_tested(root: Path, base: str, head: str) -> bool:
    """GitHub tested head together with main as it was then, so every main since head left it must add nothing."""
    files = _git(root, "rev-parse", f"{head}^{{tree}}")
    mains = _git(root, "rev-list", "--first-parent", base, f"^{head}").split()
    return files == _git(root, "rev-parse", "HEAD^{tree}") and all(_merged(root, main, head) == files for main in mains)


def _merged(root: Path, main: str, head: str) -> str:
    # After a conflict, git reports an error, and files with marks that no commit has.
    command = ["git", "merge-tree", "--write-tree", main, head]
    answer = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8").stdout
    return answer.partition("\n")[0] + "\n"


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True, encoding="utf-8").stdout


def _has_passed(commit: str) -> bool:
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/commits/{commit}/check-runs?check_name=All%20checks"
    answer = subprocess.run(["gh", "api", path], check=True, capture_output=True, encoding="utf-8").stdout
    runs = json.loads(answer)["check_runs"]
    return bool(runs) and all(run["conclusion"] == "success" for run in runs)


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit(__doc__)
    print(what_to_test(ROOT, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"], _has_passed))
