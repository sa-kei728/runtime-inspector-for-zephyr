#!/usr/bin/env python3
"""Write the notes of a release: its files in docs/releases and docs/ja/releases, and the changes since the one before.

Usage: python3 scripts/release_notes.py VERSION [output file]

Needs only the repository with its tags and its history, so that the same version always gives the same notes.
"""

import re
import subprocess
import sys
from collections.abc import Iterator
from io import TextIOWrapper
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parent.parent
MERGE = re.compile(r"Merge pull request (#\d+) from ")


def notes(root: Path, version: str) -> str:
    if not re.fullmatch(r"v\d+\.\d+\.\d+(-[\w.]+)?", version):
        raise ValueError(f"the version must be like v1.2.3, not {version!r}")
    english, japanese = (_text(root / folder / f"{version}.md") for folder in ("docs/releases", "docs/ja/releases"))
    if _git(root, "rev-parse", "--is-shallow-repository") == "true":
        raise ValueError("this clone has only a part of the history. Run git fetch --unshallow --tags")
    before = _tag_before(root, version)
    title = f"# Changes since {before} / {before}からの変更" if before else "# Changes / 変更"
    changes = "\n".join(f"- {change}" for change in _changes(root, before, version))
    parts = ("日本語の説明は、英語の説明の後にあります。", "# English", english, "# 日本語", japanese, title, changes)
    return "\n\n".join(parts) + "\n"


def _text(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"write the notes of this release first, in English and Japanese: {path} is missing")
    return path.read_text(encoding="utf-8").strip()


def _tag_before(root: Path, version: str) -> str | None:
    """Return the nearest release in the history before this one, or None for the first."""
    if not _git(root, "tag", "--list", version):
        raise ValueError(f"there is no tag {version}. Run git fetch --tags, or git tag {version}")
    try:
        return _git(root, "describe", "--first-parent", "--tags", "--abbrev=0", "--match=v*", f"--exclude={version}",
                    f"refs/tags/{version}")  # fmt: skip
    except ValueError:
        return None


def _changes(root: Path, before: str | None, version: str) -> Iterator[str]:
    """Give each pull request with its title, and each commit that came without one. The newest comes first."""
    commits = f"refs/tags/{before}..refs/tags/{version}" if before else f"refs/tags/{version}"
    for commit in _git(root, "log", "--first-parent", "-z", "--format=%s%n%b", commits).split("\0")[:-1]:
        subject, _, body = commit.partition("\n")
        merge = MERGE.match(subject)
        yield f"{body.strip().partition('\n')[0]} ({merge[1]})" if merge and body.strip() else subject


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(["git", *arguments], cwd=root, capture_output=True, encoding="utf-8")
    if result.returncode != 0:
        raise ValueError(f"git {arguments[0]}: {result.stderr.strip()}")
    return result.stdout.strip()


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        text = notes(ROOT, sys.argv[1])
        if len(sys.argv) == 3:
            output = Path(sys.argv[2])
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8", newline="\n")
        else:
            # sys.stdout is typed as TextIO, which has no reconfigure.
            cast(TextIOWrapper, sys.stdout).reconfigure(encoding="utf-8")
            print(text, end="")
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
