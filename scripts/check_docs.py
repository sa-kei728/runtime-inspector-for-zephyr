#!/usr/bin/env python3
"""Check that requirements, feature specifications, acceptance conditions, tests, the plan of the end-to-end tests, source files, links, and translations agree, and that no table is broken.

Usage: python3 scripts/check_docs.py [repository root]

Exits with 0 when everything agrees, and with 1 after listing the problems.
"""

import re
import sys
from pathlib import Path
from typing import TypedDict, TypeGuard, cast

STATES = ("未着手", "作業中", "完了")
GUIDE = "手引き"  # requirements covered by the guide instead of a feature
MUST = "必須"
WITHDRAWN = "取り下げ"

REQ_ID = re.compile(r"REQ-\d{3}")
FEATURE_ID = re.compile(r"F\d{2}")
CONDITION_ID = re.compile(r"F\d{2}-\d+")
PLANNED_ID = re.compile(r"E2E-\d{2}")
CONDITION_IN_TEST = re.compile(r"(?<![A-Za-z0-9])[Ff](\d{2})[-_](\d+)(?!\d)")  # F01-2, or f01_2 in a name
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.DOTALL)
QUOTE = re.compile(r"(?: {0,3}> ?)*")
LIST_ITEM = re.compile(r" *(?:[-*+]|\d+[.)]) +")
FENCE = re.compile(r"(`{3,}(?=[^`]*$)|~{3,})")
DELIMITER_ROW = re.compile(r"\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?")
BLOCK_START = re.compile(r"#{1,6}(?:\s|$)|[-*+](?:\s|$)|\d+[.)]\s|<[A-Za-z!/?]|(?:[-*_] *){3,}$|```|~~~")
FENCED = re.compile(r"^ *```[^\n]*\n(.*?)^ *```", re.DOTALL | re.MULTILINE)
SHAPE = {  # what a document and its translation have in the same number
    "headings of level 2": re.compile(r"^## ", re.MULTILINE),
    "headings of level 3": re.compile(r"^### ", re.MULTILINE),
    "table rows": re.compile(r"^\|", re.MULTILINE),
    "list items": re.compile(r"^ *(?:-|\d+\.) ", re.MULTILINE),
}
NAMED_SECTION = re.compile(r"`docs/rules\.md`[^.\n]* under (?:\"([^\"\n]+)\"|`([^`\n]+)`)")  # in AGENTS.md
IGNORED_DIRS = {".git", ".venv", "build", "node_modules"}

type Requirements = dict[str, set[str] | None]  # ID: its features, or None if withdrawn


class Feature(TypedDict):
    state: str
    reqs: set[str]
    conditions: dict[str, set[str]]  # ID: its requirements
    tests: list[str]


type Features = dict[str, Feature]


def table_rows(text: str) -> list[list[str]]:
    """Return the cells of every Markdown table row."""
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.lstrip().startswith("|")
    ]


def markdown_lines(text: str) -> list[tuple[int, str | None]]:
    """Return (quote depth, text without indentation) of every line, with None as the text of code blocks."""
    lines: list[tuple[int, str | None]] = []
    fence = ""  # the opening of the fenced code block that we are in
    container = (0, 0)  # the quote depth and the list column of that block
    items: list[int] = []  # the columns where the contents of the open list items start
    after_blank = True  # an indented code block cannot interrupt a paragraph or a table
    for line in text.splitlines():
        quote = cast(re.Match[str], QUOTE.match(line)).group()  # it can be empty, so it always matches
        rest = line[len(quote) :].expandtabs(4)
        body = rest.strip()
        depth = quote.count(">")
        indent = len(rest) - len(rest.lstrip())
        if fence and depth >= container[0] and (not body or indent >= container[1]):
            if body.startswith(fence) and not body.strip(fence[0]):
                fence = ""
            lines.append((depth, None))
            continue
        fence = ""  # the quote or the list item that holds the block has ended, and the block with it
        if not body:
            after_blank = True
            lines.append((depth, ""))
            continue
        while items and indent < items[-1]:
            items.pop()
        if after_blank and indent >= (items[-1] if items else 0) + 4:
            lines.append((depth, None))
            continue
        after_blank = False
        item = LIST_ITEM.match(rest)
        if item:
            items.append(item.end())
        opening = FENCE.match(rest[item.end() :] if item else body)
        if opening:
            fence, container = opening.group(), (depth, items[-1] if items else 0)
            lines.append((depth, None))
            continue
        lines.append((depth, body))
    return lines


def is_delimiter_row(line: str | None) -> TypeGuard[str]:
    return line is not None and "|" in line and DELIMITER_ROW.fullmatch(line) is not None


def count_columns(row: str) -> int:
    """Count the cells as GitHub does: every | separates two, also in code, unless it is written as \\|."""
    row = row.removeprefix("|")
    if row.endswith("|") and not row.endswith("\\|"):
        row = row[:-1]
    return len(re.split(r"(?<!\\)\|", row))


def table_problems(text: str) -> list[tuple[int, str]]:
    """Return (line number, problem) for every broken table."""
    problems: list[tuple[int, str]] = []
    lines = markdown_lines(text)
    columns = None  # of the header of the table that we are in, or 0 if its delimiter row is wrong
    table_depth = 0
    stray = False  # the line before is a row that belongs to no table, and has been reported
    number = 0
    while number < len(lines):
        depth, line = lines[number]
        number += 1
        if columns is not None:
            if line and depth == table_depth and not BLOCK_START.match(line):
                found = count_columns(line)
                if columns and found != columns:
                    problems.append((number, f"table row has {found} columns, but the header has {columns}"))
                continue
            columns = None
        following = lines[number] if number < len(lines) else (0, None)
        if line and not BLOCK_START.match(line) and following[0] == depth and is_delimiter_row(following[1]):
            columns, table_depth, stray = count_columns(line), depth, False
            found = count_columns(following[1])
            number += 1  # the delimiter row
            if found != columns:
                problems.append((number, f"table row has {found} columns, but the header has {columns}"))
                columns = 0
        elif line and line.startswith("|"):
            if not stray:
                problems.append((number, "table does not start with a header row and a delimiter row"))
            stray = True
        else:
            stray = False
    return problems


def read_requirements(root: Path, problems: list[str]) -> Requirements:
    """Return {requirement ID: set of features, or None if withdrawn}."""
    requirements: Requirements = {}
    for row in table_rows((root / "docs/requirements.md").read_text(encoding="utf-8")):
        if not REQ_ID.fullmatch(row[0]):
            continue
        req = row[0]
        if len(row) != 5:
            problems.append(f"requirements.md: {req} needs 5 columns, found {len(row)}")
            continue
        if req in requirements:
            problems.append(f"requirements.md: {req} is defined twice")
        if not row[2]:
            problems.append(f"requirements.md: {req} has no reason")
        if row[3] == WITHDRAWN:
            requirements[req] = None
            continue
        features = set(FEATURE_ID.findall(row[4]))
        if not features and row[4] != GUIDE:
            problems.append(f"requirements.md: {req} is not covered by any feature")
        requirements[req] = features
    if not requirements:
        problems.append("requirements.md: no requirements found")
    return requirements


def read_features(root: Path, problems: list[str]) -> Features:
    """Return {feature ID: {"state": str, "reqs": set, "conditions": {ID: set of requirements}, "tests": list}}, checking each file."""
    features: Features = {}
    for path in sorted((root / "docs/features").glob("F*.md")):
        match = FEATURE_ID.match(path.name)
        if not match:
            problems.append(f"{path.name}: the file name must start with F and two digits")
            continue
        feature = match.group()
        if feature in features:
            problems.append(f"{path.name}: {feature} is used by two files")
        features[feature] = read_feature(root, path, feature, problems)
    return features


def read_feature(root: Path, path: Path, feature: str, problems: list[str]) -> Feature:
    """Read and check the specification of one feature."""
    rows = table_rows(path.read_text(encoding="utf-8"))
    fields = {row[0]: row[1] for row in rows if len(row) == 2}
    state = fields.get("状態", "")
    if state not in STATES:
        problems.append(f"{path.name}: 状態 must be one of {', '.join(STATES)}, found '{state}'")
    tests = read_tests(root, path, state, fields.get("テスト", ""), problems)
    condition_rows = [row for row in rows if CONDITION_ID.fullmatch(row[0])]
    check_condition_ids(path, feature, state, [row[0] for row in condition_rows], problems)
    return {
        "state": state,
        "reqs": set(REQ_ID.findall(fields.get("対応する要求", ""))),
        "conditions": {row[0]: set(REQ_ID.findall(row[2] if len(row) > 2 else "")) for row in condition_rows},
        "tests": tests,
    }


def read_tests(root: Path, path: Path, state: str, cell: str, problems: list[str]) -> list[str]:
    """Return the test files that a specification names and that exist."""
    tests = re.findall(r"\b(?:tests|web|site)/[\w./-]+", cell)
    for test in tests:
        if not (root / test).is_file():
            problems.append(f"{path.name}: test file {test} does not exist")
    if state == "完了" and not tests:
        problems.append(f"{path.name}: 完了 needs at least one test file")
    return [test for test in tests if (root / test).is_file()]


def check_condition_ids(path: Path, feature: str, state: str, conditions: list[str], problems: list[str]) -> None:
    for condition in conditions:
        if not condition.startswith(f"{feature}-"):
            problems.append(f"{path.name}: {condition} belongs to another feature")
    for condition in sorted({c for c in conditions if conditions.count(c) > 1}):
        problems.append(f"{path.name}: {condition} is defined twice")
    if state == "完了" and not conditions:
        problems.append(f"{path.name}: 完了 needs at least one acceptance condition")


def check_traceability(requirements: Requirements, features: Features, problems: list[str]) -> None:
    for req, targets in requirements.items():
        for feature in sorted(targets or ()):
            if feature not in features:
                problems.append(f"requirements.md: {req} points to {feature}, which has no specification")
            elif req not in features[feature]["reqs"]:
                problems.append(f"{feature}: {req} is missing from 対応する要求")
    for feature, spec in features.items():
        for req in sorted(spec["reqs"]):
            if req not in requirements:
                problems.append(f"{feature}: {req} is not defined in requirements.md")
            elif requirements[req] is None:
                problems.append(f"{feature}: {req} has been withdrawn")
            elif feature not in cast(set[str], requirements[req]):  # None has been handled above
                problems.append(f"requirements.md: {req} does not list {feature}")


def check_conditions(root: Path, features: Features, problems: list[str]) -> None:
    """Check that conditions and requirements belong together, and that the tests of finished features name each condition."""
    defined = {condition for spec in features.values() for condition in spec["conditions"]}
    for feature, spec in features.items():
        check_condition_requirements(feature, spec, problems)
        check_named_conditions(root, feature, spec, defined, problems)


def check_condition_requirements(feature: str, spec: Feature, problems: list[str]) -> None:
    for condition, reqs in spec["conditions"].items():
        if not reqs:
            problems.append(f"{feature}: {condition} names no requirement")
        for req in sorted(reqs - spec["reqs"]):
            problems.append(f"{feature}: {condition} names {req}, which is missing from 対応する要求")
    if spec["conditions"]:
        for req in sorted(spec["reqs"].difference(*spec["conditions"].values())):
            problems.append(f"{feature}: no acceptance condition is for {req}")


def check_named_conditions(root: Path, feature: str, spec: Feature, defined: set[str], problems: list[str]) -> None:
    """Check the conditions that the tests of a feature name. defined: those of all features."""
    named = set()
    for test in spec["tests"]:
        found = CONDITION_IN_TEST.findall((root / test).read_text(encoding="utf-8"))
        in_test = {f"F{number}-{condition}" for number, condition in found}
        for condition in sorted(in_test - defined):
            problems.append(f"{test}: {condition} is not defined in any specification")
        named |= in_test
    if spec["state"] == "完了":
        for condition in spec["conditions"]:
            if condition not in named:
                problems.append(f"{feature}: no test of this feature names {condition}")


def check_status(root: Path, features: Features, problems: list[str]) -> None:
    """Check the feature table in STATUS.md against the specifications."""
    listed = {}
    for row in table_rows((root / "docs/STATUS.md").read_text(encoding="utf-8")):
        match = re.match(r"\[(F\d{2})\]", row[0])
        if match:
            listed[match.group(1)] = row[-1]
    for feature in sorted(features.keys() | listed.keys()):
        if feature not in listed:
            problems.append(f"STATUS.md: {feature} is not listed")
        elif feature not in features:
            problems.append(f"STATUS.md: {feature} has no specification")
        elif listed[feature] != features[feature]["state"]:
            problems.append(
                f"STATUS.md: {feature} is '{listed[feature]}', but its specification says "
                f"'{features[feature]['state']}'"
            )


def check_plan(root: Path, requirements: Requirements, features: Features, problems: list[str]) -> None:
    """Check that the plan of the end-to-end tests says for each requirement that must be met how it is tested."""
    rows = table_rows((root / "docs/e2e.md").read_text(encoding="utf-8"))
    planned = [row[0] for row in rows if PLANNED_ID.fullmatch(row[0])]
    for item in sorted({item for item in planned if planned.count(item) > 1}):
        problems.append(f"e2e.md: {item} is defined twice")
    cells = " ".join(cell for row in rows for cell in row)
    named = set(REQ_ID.findall(cells))
    for req in sorted(named):
        if requirements.get(req) is None:
            problems.append(f"e2e.md: {req} is not a valid requirement")
    for row in table_rows((root / "docs/requirements.md").read_text(encoding="utf-8")):
        if REQ_ID.fullmatch(row[0]) and MUST in row[3:4] and row[0] not in named:
            problems.append(f"e2e.md: {row[0]} is missing. Say how it is tested before a release, or why it is not")
    defined = {condition for spec in features.values() for condition in spec["conditions"]}
    for condition in sorted(set(CONDITION_ID.findall(cells)) - defined):
        problems.append(f"e2e.md: {condition} is not defined in any specification")


def check_architecture(root: Path, problems: list[str]) -> None:
    """Check that the overall specification names every source file, so that its diagrams stay complete."""
    text = (root / "docs/architecture.md").read_text(encoding="utf-8")
    for path in sorted([*root.glob("host/zri/*.py"), *root.glob("target/src/*.c")]):
        if path.name != "__init__.py" and not re.search(rf"(?<!\w){re.escape(path.name)}\b", text):
            problems.append(f"architecture.md: {path.relative_to(root).as_posix()} is not in the diagrams")


def documents(root: Path) -> list[Path]:
    """Return every Markdown file of the repository."""
    return [path for path in sorted(root.rglob("*.md")) if not IGNORED_DIRS & set(path.relative_to(root).parts)]


def check_tables(root: Path, problems: list[str]) -> None:
    for path in documents(root):
        for number, problem in table_problems(path.read_text(encoding="utf-8")):
            problems.append(f"{path.relative_to(root).as_posix()}:{number}: {problem}")


def heading_names(text: str) -> list[str]:
    """Return the headings as a reader sees them, without the marks of links and code."""
    headings = re.findall(r"^#{1,6} +(.+?) *$", FENCED.sub("", text), re.MULTILINE)
    return [re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading) for heading in headings]


def anchors(text: str) -> set[str]:
    """Return the anchors that GitHub makes from the headings."""
    seen: dict[str, int] = {}
    found = set()
    for heading in heading_names(text):
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        number = seen.get(slug, 0)
        seen[slug] = number + 1
        found.add(f"{slug}-{number}" if number else slug)
    return found


def is_broken(path: Path, link: str) -> bool:
    """Tell whether a link of a document points to no file, or to no heading of a Markdown file."""
    if re.match(r"[a-z]+:", link):
        return False
    name, _, anchor = link.partition("#")
    target = path.parent / name if name else path
    if not target.exists():
        return True
    return bool(anchor) and target.suffix == ".md" and anchor not in anchors(target.read_text(encoding="utf-8"))


def shape(text: str) -> dict[str, int]:
    """Count what a translation has to have too. It does not compare what the sentences mean."""
    prose = FENCED.sub("", text)
    counts = {name: len(rule.findall(prose)) for name, rule in SHAPE.items()}
    code = [line for block in FENCED.findall(text) for line in block.splitlines()]
    counts["lines of code"] = sum(not line.lstrip().startswith("#") for line in code)  # comments may be translated
    return counts


def check_translations(root: Path, problems: list[str]) -> None:
    """Check that each Japanese translation has the shape of its English document, and that all release notes have one."""
    folder = root / "docs/ja"
    pairs = [(root / "docs" / path.relative_to(folder), path) for path in sorted(folder.rglob("*.md"))]
    problems.extend(
        f"{path.relative_to(root).as_posix()}: the Japanese notes are missing in docs/ja/releases"
        for path in sorted((root / "docs/releases").glob("v*.md"))
        if not (folder / "releases" / path.name).exists()
    )
    if (root / "README.ja.md").exists():
        pairs.append((root / "README.md", root / "README.ja.md"))
    for english, japanese in pairs:
        name = japanese.relative_to(root).as_posix()
        if not english.exists():
            problems.append(f"{name}: the English document is missing")
            continue
        translated = shape(japanese.read_text(encoding="utf-8"))
        for part, count in shape(english.read_text(encoding="utf-8")).items():
            if translated[part] != count:
                problems.append(f"{name}: {translated[part]} {part}, but {count} in English")


def check_named_sections(root: Path, problems: list[str]) -> None:
    """Check the sections of docs/rules.md that AGENTS.md names in words, because these are not links."""
    agents, rules = root / "AGENTS.md", root / "docs/rules.md"
    if not agents.exists() or not rules.exists():
        return
    headings = {re.sub(r"^\d+\. ", "", name) for name in heading_names(rules.read_text(encoding="utf-8"))}
    for quoted, code in NAMED_SECTION.findall(agents.read_text(encoding="utf-8")):
        if (quoted or code) not in headings:
            problems.append(f"AGENTS.md: docs/rules.md has no section {quoted or code}")


def check_links(root: Path, problems: list[str]) -> None:
    """Check that relative links point to existing files and headings."""
    for path in documents(root):
        for target in LINK.findall(CODE.sub("", path.read_text(encoding="utf-8"))):
            if is_broken(path, target):
                problems.append(f"{path.relative_to(root).as_posix()}: broken link {target}")


def check(root: Path) -> list[str]:
    """Return a list of problems. An empty list means everything agrees."""
    problems: list[str] = []
    requirements = read_requirements(root, problems)
    features = read_features(root, problems)
    check_traceability(requirements, features, problems)
    check_conditions(root, features, problems)
    check_status(root, features, problems)
    check_plan(root, requirements, features, problems)
    check_architecture(root, problems)
    check_links(root, problems)
    check_translations(root, problems)
    check_named_sections(root, problems)
    check_tables(root, problems)
    return problems


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    problems = check(root)
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s) found" if problems else "OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
