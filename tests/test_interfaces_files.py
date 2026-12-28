"""docs/interfaces/files.md and its translation describe what the Host saves and reads back.

The Host is asked: it writes files, and reads files that are made from the documents.
"""

import contextlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path, PurePosixPath
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))

from zri import history, metrics, protocol, result_file, threads, zephyr_tree  # noqa: E402
from zri.__main__ import make_parser  # noqa: E402

DOCUMENTS = ("docs/interfaces/files.md", "docs/ja/interfaces/files.md")
SAVED_BEFORE = ROOT / "tests/saved"
# The type in the documents, and a value of each JSON type to try.
SAMPLES = {"integer": 1, "string": "x", "boolean": True, "array": [], "object": {}, "float": 1.5}
# Where the object of each table is in an example.
PATHS = {
    "boot": (),
    "steps[]": ("steps", 0),
    "usage": (),
    "threads": ("threads",),
    "threads.items[]": ("threads", "items", 0),
    "heaps": ("heaps",),
    "heaps.items[]": ("heaps", "items", 0),
}
TABLES_OF = {
    "boot": ("boot", "steps[]"),
    "usage": ("usage", "threads", "threads.items[]", "heaps", "heaps.items[]"),
}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def tables(text):
    """Return the heading, the head, and the rows of each table."""
    found, heading, rows = [], "", None
    for line in text.splitlines():
        if line.startswith("#"):
            heading = line.lstrip("# ")
        if not line.startswith("|"):
            rows = None
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if rows is None:
            rows = []
            found.append((heading, cells, rows))
        elif not line.startswith("|---"):
            rows.append(cells)
    return found


def names(cell):
    return re.findall(r"`([^`]+)`", cell)


def table_under(text, heading):
    [rows] = [rows for under, _, rows in tables(text) if under == heading]
    return rows


def table_of(text, first):
    """Return the table whose head begins with this cell."""
    [rows] = [rows for _, head, rows in tables(text) if head[0] == first]
    return rows


def fields(text, name):
    """Return {field: (type, range)} of the table of an object."""
    return {names(row[0])[0]: (names(row[1])[0], row[2].strip("`")) for row in table_under(text, f"`{name}`")}


def examples(text):
    found = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", text, re.DOTALL)]
    return {"boot": found[0], "usage": found[1]}


def at(document, path):
    for key in path:
        document = document[key]
    return document


def changed(example, path, change):
    """Return a copy of the example, with the object at the path changed."""
    copy = json.loads(json.dumps(example))
    change(at(copy, path))
    return copy


def is_accepted(result):
    try:
        result_file.from_json(json.dumps(result).encode())
    except result_file.ResultFileError:
        return False
    return True


def written_again(result):
    """Return what the Host writes for what it has read."""
    found = result_file.from_json(json.dumps(result).encode())
    write = result_file.to_json if result["format"] == result_file.BOOT_FORMAT else result_file.usage_to_json
    return json.loads(write(found))


def number(text):
    """Read a bound, such as -2^31, 2^32-1, or 7."""
    sign, power, less, plain = re.fullmatch(r"(-?)(?:2\^(\d+))?(-1)?|(\d+)", text).groups()
    return int(plain) if plain else (-1 if sign else 1) * 2 ** int(power) - (1 if less else 0)


class ResultFileTest(unittest.TestCase):
    def objects(self):
        """Give each table of an object, with the example that has it."""
        for document in DOCUMENTS:
            text = read(document)
            for kind, listed in TABLES_OF.items():
                for name in listed:
                    with self.subTest(document, object=name):
                        yield examples(text)[kind], PATHS[name], fields(text, name)

    def check_shape(self, result, path, listed):
        found = at(result, path)
        self.assertEqual(list(found), list(listed))
        for key, value in found.items():
            written = listed[key][0]
            kinds = {bool: "boolean", int: "integer", str: "string", list: "array", dict: "object"}
            if value is None:
                self.assertTrue(written.endswith("?"), f"{key} is null")
            else:
                self.assertEqual(kinds.get(type(value)), written.removesuffix("?"), key)

    def test_the_host_writes_the_fields_of_the_documents(self):
        for example, path, listed in self.objects():
            self.check_shape(written_again(example), path, listed)

    def test_the_examples_are_read_and_written_as_they_are(self):
        for document in DOCUMENTS:
            for kind, example in examples(read(document)).items():
                with self.subTest(document, kind=kind):
                    self.assertEqual(written_again(example), example)

    def test_every_field_is_needed_and_has_its_type(self):
        for example, path, listed in self.objects():
            self.assertTrue(is_accepted(example))
            for key, (written, _) in listed.items():
                self.check_field(example, path, key, written)

    def check_field(self, example, path, key, written):
        expected = written.removesuffix("?")
        self.assertIn(expected, SAMPLES)
        self.assertFalse(is_accepted(changed(example, path, lambda found: found.pop(key))), f"no need of {key}")
        together = ("start", "end") if key in ("start", "end") else (key,)
        null = changed(example, path, lambda found: found.update(dict.fromkeys(together)))
        self.assertEqual(is_accepted(null), written.endswith("?"), f"{key}: null")
        for other, value in SAMPLES.items():
            if other != expected:
                self.assertFalse(
                    is_accepted(changed(example, path, lambda found: found.update({key: value}))),
                    f"{key} may be {other}",
                )

    def test_integers_have_their_ranges(self):
        for example, path, listed in self.objects():
            for key, (written, bounds) in listed.items():
                if written.startswith("integer") and key != "format":
                    self.check_range(example, path, key, bounds)

    def check_range(self, example, path, key, bounds):
        low, high = bounds.split("–")
        others = {"stack": {"used": None}, "start_ms": {"end_ms": 2**64 - 1}}.get(key, {})
        example = changed(example, path, lambda found: found.update(others))
        low = at(example, path)[low] if low in at(example, path) else number(low)
        high = at(example, path)[high] if high in at(example, path) else number(high)
        for value, is_inside in ((low, True), (high, True), (low - 1, False), (high + 1, False)):
            tried = changed(example, path, lambda found: found.update({key: value}))
            self.assertEqual(is_accepted(tried), is_inside, f"{key} = {value}")

    def test_the_levels_are_those_of_the_host(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                [row] = [row for row in table_under(read(document), "`steps[]`") if row[0] == "`level`"]
                self.assertEqual(tuple(names(row[3])), protocol.INIT_LEVELS)

    def test_the_format_numbers_are_those_of_the_host(self):
        numbers = {"boot": result_file.BOOT_FORMAT, "usage": result_file.USAGE_FORMAT}
        self.assertEqual(set(result_file.READERS), set(numbers.values()))
        for document in DOCUMENTS:
            text = read(document)
            with self.subTest(document):
                for kind, format in numbers.items():
                    self.assertEqual(fields(text, kind)["format"][1], str(format))
                    self.assertEqual(examples(text)[kind]["format"], format)
                listed = [int(n) for n in re.findall(r"`format` \*\*(\d+)\*\*", text)]
                self.assertEqual(listed, list(numbers.values()))
                supported = " and ".join(map(str, numbers.values()))
                self.assertIn(f"this Host supports only {supported}", text)

    def test_the_saved_files_of_releases_fit_the_documents(self):
        files = sorted(SAVED_BEFORE.glob("*.json"))
        self.assertTrue(files)
        for file in files:
            saved = json.loads(file.read_bytes())
            kind = {result_file.BOOT_FORMAT: "boot", result_file.USAGE_FORMAT: "usage"}[saved["format"]]
            self.assertTrue(is_accepted(saved))
            for document in DOCUMENTS:
                for name in TABLES_OF[kind]:
                    with self.subTest(file.name, document=document, object=name):
                        self.check_saved(saved, PATHS[name], fields(read(document), name))

    def check_saved(self, saved, path, listed):
        if not path or path[0] == "steps":
            paths = [path] if not path else [("steps", i) for i in range(len(saved["steps"]))]
        elif saved[path[0]] is None:
            return
        elif len(path) < 3:
            paths = [path]
        else:
            paths = [(*path[:2], i) for i in range(len(saved[path[0]]["items"]))]
        for found in paths:
            self.check_shape(saved, found, listed)


class NameTest(unittest.TestCase):
    def test_the_files_of_a_trace(self):
        with tempfile.TemporaryDirectory() as parent:
            root, folder = Path(parent, "zephyr"), Path(parent, "trace")
            (root / zephyr_tree.METADATA).parent.mkdir(parents=True)
            (root / zephyr_tree.METADATA).write_text("")
            (root / "VERSION").write_text("VERSION_MAJOR = 4\nVERSION_MINOR = 5\nPATCHLEVEL = 1\n")
            zephyr_tree.ZephyrTree(root).save(folder, b"", 20)
            written = {file.name for file in folder.iterdir()} | {zephyr_tree.SAVED_FOR_PERFETTO}
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                listed = [names(row[0])[0] for row in table_of(text, "Name" if "/ja/" not in document else "名前")]
                self.assertEqual(set(listed), written)
                for path in (zephyr_tree.METADATA, zephyr_tree.CONVERTER):
                    self.assertIn(f"`{path}`", text)

    def test_the_names_that_the_dashboard_saves_under(self):
        self.assertIn("link.download = `boot-${boot.fw}-${boot.time}.json`", read("web/src/boot.tsx"))
        self.assertIn(f'download="{zephyr_tree.SAVED_FOR_PERFETTO}"', read("web/src/trace.tsx"))
        for document in DOCUMENTS:
            with self.subTest(document):
                self.assertIn("`boot-<fw>-<time>.json`", read(document))

    def test_the_default_place_of_the_history(self):
        home = PurePosixPath("/home/user")
        for document in DOCUMENTS:
            rows = table_of(read(document), "System" if "/ja/" not in document else "OS")
            self.assertEqual(len(rows), 2)
            for platform, row in zip(("win32", "linux"), rows):
                variable, with_it, without = (names(cell)[0] for cell in row[1:])
                for environment, written in (({variable: "/data"}, with_it), ({}, without)):
                    with self.subTest(document, platform=platform, environment=environment):
                        with (
                            mock.patch.object(history.sys, "platform", platform),
                            mock.patch.dict(os.environ, environment, clear=True),
                            mock.patch.object(history.Path, "home", return_value=Path(home)),
                        ):
                            found = history.default_file().as_posix()
                        expected = written.replace("\\", "/").replace(f"%{variable}%", "/data")
                        expected = expected.replace(f"${variable}", "/data").replace("~", str(home))
                        self.assertEqual(found, expected)

    def test_the_limit_of_the_history(self):
        default = make_parser().parse_args(["serve"]).history_limit
        for document in DOCUMENTS:
            with self.subTest(document):
                self.assertIn(f"{default} MB", read(document))


class HistoryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def columns(self, db):
        """Return {table: {column: type}} of a database."""
        found = {}
        for [table] in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
            found[table] = {
                name: kind if not_null or is_key else f"{kind}?"
                for _, name, kind, not_null, _, is_key in db.execute(f"PRAGMA table_info({table})")
            }
        return found

    def check_database(self, db):
        [version] = db.execute("PRAGMA user_version").fetchone()
        columns = self.columns(db)
        for document in DOCUMENTS:
            text = read(document)
            with self.subTest(document):
                self.assertEqual(re.findall(r"`user_version`[^|\n]*?\*\*(\d+)\*\*", text), [str(version)] * 2)
                self.assertEqual(set(columns), {"runs", "layouts", "looks"})
                for table, found in columns.items():
                    listed = {names(row[0])[0]: names(row[1])[0] for row in table_under(text, f"`{table}`")}
                    self.assertEqual(list(found.items()), list(listed.items()), table)

    def test_the_tables_and_the_number_are_those_of_the_host(self):
        kept = history.History(self.folder / "history.sqlite", 10**9)
        with contextlib.closing(kept._db):
            self.check_database(kept._db)
            suffixes = {file.name.removeprefix("history.sqlite") for file in self.folder.iterdir()} - {""}
        for document in DOCUMENTS:
            with self.subTest(document):
                listed = [names(row[0])[0] for row in table_of(read(document), "Suffix" if "/ja/" not in document else "足す名前")]
                self.assertEqual(set(listed), suffixes)

    def test_the_names_of_values_are_those_of_the_host(self):
        thread = protocol.Thread(id=1, name="t", prio=0, cycles=0, stack=8, used=4)
        report = metrics.Report(
            {
                "cpu": [metrics.Load(0, Fraction(1))],
                "heap": [metrics.Memory(1, "h", 1, 1, 1)],
                "slab": [metrics.Memory(2, "s", 1, 1, 1)],
                "stats": [metrics.Group(3, "g", [metrics.Counter("reads", 1, None)])],
                "net": [metrics.Group(4, "n", [metrics.Counter("sent", 1, None)])],
            },
            0,
            False,
        )
        values = history.thread_values([threads.Row(thread, Fraction(1))]) | history.metric_values(report)
        found = {}
        for name in values:
            found.setdefault((name.source, name.kind), []).append(name.field)
        self.assertEqual({source for source, _ in found}, {"threads", *protocol.SOURCES})
        for document in DOCUMENTS:
            text = read(document)
            with self.subTest(document):
                rows = {(names(row[0])[0], names(row[1])[0]): names(row[4]) for row in table_of(text, "`source`")}
                self.assertEqual(set(rows), set(found))
                for key, listed in rows.items():
                    if key[0] not in ("stats", "net"):  # their fields are the names that the Target sends
                        self.assertEqual(listed, found[key], key)
                [row] = [row for row in table_under(text, "`layouts`") if row[0] == "`names`"]
                self.assertEqual(tuple(names(row[2])), history.Name._fields)

    def test_the_reasons_are_those_of_the_host(self):
        sources = read("host/zri/history.py") + read("host/zri/backend.py")
        calls = re.findall(r"(?:\.interrupted\(|dict\.fromkeys\(\(\"threads\", \"metrics\"\), )(.+)\)", sources)
        written = {word for call in calls for word in re.findall(r'"(\w+)"', call)}
        self.assertTrue(written)
        for document in DOCUMENTS:
            with self.subTest(document):
                listed = [names(row[0])[0] for row in table_of(read(document), "`missing_because`")]
                self.assertEqual(set(listed), written)

    def test_the_saved_histories_of_releases_fit_the_documents(self):
        files = sorted(SAVED_BEFORE.glob("history-*.sql"))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file.name), contextlib.closing(sqlite3.connect(":memory:")) as db:
                db.executescript(file.read_text(encoding="utf-8"))
                self.check_database(db)
                self.check_looks(db)

    def check_looks(self, db):
        rows = table_of(read(DOCUMENTS[0]), "`source`")
        listed = {names(row[0])[0]: (names(row[1])[0], names(row[4])) for row in rows}
        looks = db.execute("SELECT kind, names, data FROM looks JOIN layouts ON layouts.id = layout").fetchall()
        self.assertTrue(looks)
        for kind, layout, data in looks:
            layout, data = json.loads(layout), json.loads(data)
            self.assertEqual(len(layout), len(data))
            self.assertTrue(all(value is None or type(value) in (int, float) for value in data), data)
            for source, id, name, field in layout:
                self.assertEqual(listed[source][0], kind)
                self.assertTrue(source in ("stats", "net") or field in listed[source][1], (source, field))


if __name__ == "__main__":
    unittest.main()
