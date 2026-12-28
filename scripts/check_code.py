#!/usr/bin/env python3
"""Check the Python and the C code, as docs/rules.md says under "コードの保守".

Usage: python3 scripts/check_code.py [--update]

--update writes scripts/type_errors.json again, after errors in the types are gone. Do not use it to accept a new error.

Needs the packages of scripts/requirements.txt, perl, and Zephyr in ~/zephyrproject (or ZEPHYR_WORKSPACE), which has the
rules for C. For the dashboard, run npm run lint in web/.
"""

import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# {file: {kind of error: how many}}, from before there was this check. A file may have fewer, but not more.
KNOWN = ROOT / "scripts/type_errors.json"
ZEPHYR = Path(os.environ.get("ZEPHYR_WORKSPACE", "~/zephyrproject")).expanduser() / "zephyr"
CHECKPATCH_OPTIONS = [
    "--no-tree",
    "--no-summary",
    "--terse",
    "--quiet",
    # A macro that defines a whole function, as tests/boot_app has, needs a return.
    "--ignore=MACRO_WITH_FLOW_CONTROL",
]

type Counts = dict[str, dict[str, int]]


def main(arguments: list[str]) -> int:
    if arguments not in ([], ["--update"]):
        sys.exit(__doc__)
    errors = type_errors()
    if arguments:
        KNOWN.write_text(json.dumps(count(errors), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    problems = compare(errors, json.loads(KNOWN.read_text(encoding="utf-8")))
    print("\n".join(problems) or "Types: OK")
    # Not a generator: every check runs, also after one has failed.
    others = [
        passes("ruff", ["ruff", "check", "."]),
        passes(
            "clang-format",
            ["clang-format", "--dry-run", "--Werror", f"--style=file:{ZEPHYR / '.clang-format'}", *c_files()],
        ),
        passes(
            "checkpatch",
            ["perl", "scripts/checkpatch.pl", *CHECKPATCH_OPTIONS, "--file", *c_files()],
            folder=ZEPHYR,
        ),
    ]
    return 0 if not problems and all(others) else 1


def type_errors() -> list[dict[str, str]]:
    """Return what mypy reports, with the file as it is in KNOWN."""
    answer = subprocess.run(["mypy", "--output", "json"], cwd=ROOT, capture_output=True, encoding="utf-8")
    if answer.returncode not in (0, 1):  # 1: there are errors
        sys.exit(answer.stdout + answer.stderr)
    found = [json.loads(line) for line in answer.stdout.splitlines() if line.startswith("{")]
    return [{**error, "file": Path(error["file"]).as_posix()} for error in found if error["severity"] == "error"]


def count(errors: Iterable[dict[str, str]]) -> Counts:
    counts: Counts = {}
    for (file, code), number in Counter((error["file"], error["code"]) for error in errors).items():
        counts.setdefault(file, {})[code] = number
    return counts


def compare(errors: list[dict[str, str]], known: Counts) -> list[str]:
    """Return a problem for each kind of error that a file has more or less often than known says."""
    now = count(errors)
    problems = []
    for file, code in sorted({(file, code) for counts in (now, known) for file in counts for code in counts[file]}):
        number, before = (counts.get(file, {}).get(code, 0) for counts in (now, known))
        if number > before:
            problems.append(f"{file}: {number} errors [{code}], known: {before}. The new one is among these:")
            problems += [
                f"  {file}:{error['line']}: {error['message']}"
                for error in errors
                if (error["file"], error["code"]) == (file, code)
            ]
        elif number < before:
            problems.append(f"{file}: only {number} of {before} errors [{code}] are left. Run this with --update.")
    return problems


def c_files() -> list[str]:
    files = subprocess.run(
        ["git", "ls-files", "*.c", "*.h"], cwd=ROOT, check=True, capture_output=True, encoding="utf-8"
    ).stdout
    return [str(ROOT / file) for file in files.splitlines()]


def passes(name: str, command: list[str], folder: Path = ROOT) -> bool:
    ok = subprocess.run(command, cwd=folder).returncode == 0
    print(f"{name}: {'OK' if ok else 'failed'}", flush=True)
    return ok


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
