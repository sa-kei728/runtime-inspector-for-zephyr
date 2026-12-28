"""docs/interfaces/protocol.md and its translation describe what host/zri/ and target/src/ send and accept.

The Host is asked: messages that are made from the documents are given to its parser. The Target is read: the keys and
the printf formats of the JSON in its string literals.
"""

import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))

from zri import connection, protocol  # noqa: E402

DOCUMENTS = ("docs/interfaces/protocol.md", "docs/ja/interfaces/protocol.md")
# The type in the documents, and a value of each JSON type to try.
SAMPLES = {"integer": 1, "string": "x", "boolean": True, "string[]": [], "object": {}, "float": 1.5}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def tables(text):
    """Return the rows of each table, without its head, under the nearest heading above it."""
    found, heading, rows = [], "", None
    for line in text.splitlines():
        if line.startswith("#"):
            heading = line.lstrip("# ")
        if not line.startswith("|"):
            rows = None
        elif rows is None:
            rows = []
            found.append((heading, rows))
        elif not line.startswith("|---"):
            rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return found


def names(cell):
    return re.findall(r"`([^`]+)`", cell)


def fields(text):
    """Return {message: {field: (type, range)}} of the sections that are named after a message."""
    return {
        heading: {row[0].strip("`"): (row[1].strip("`"), row[2].strip("`")) for row in rows}
        for heading, rows in tables(text)
        if heading in protocol.PARSERS and len(rows[0]) == 4
    }


def table_with(text, columns, first):
    """Return the table with this many columns whose first cell has this name."""
    [rows] = [rows for _, rows in tables(text) if len(rows[0]) == columns and first in names(rows[0][0])]
    return rows


def examples(text):
    found = {}
    for line in re.findall(r'(?m)^\{"type": .*\}$', text):
        found.setdefault(json.loads(line)["type"], []).append(json.loads(line))
    return found


def sources(text):
    return {names(row[0])[0]: set(names(row[2])) for row in table_with(text, 3, "heap")}


def levels(text):
    [line] = [line for line in text.splitlines() if "`EARLY`" in line and "`SMP`" in line]
    return tuple(names(line))


def number(text):
    """Read a bound, such as -2^31, 2^32-1, or 7."""
    match = re.fullmatch(r"(-?)(?:2\^(\d+))?(-1)?|(\d+)", text)
    sign, power, less, plain = match.groups()
    return int(plain) if plain else (-1 if sign else 1) * 2 ** int(power) - (1 if less else 0)


def parse(message):
    return protocol.parse(json.dumps(message).encode() + b"\n", message["type"])


def is_accepted(message):
    try:
        parse(message)
    except protocol.ProtocolError:
        return False
    return True


class HostTest(unittest.TestCase):
    def test_the_messages_are_those_of_the_host(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                self.assertEqual(set(fields(text)), set(protocol.PARSERS))
                listed = {names(row[0])[0] for row in table_with(text, 5, "hello")}
                self.assertEqual(listed, {*protocol.PARSERS, "trace"})

    def test_every_field_is_needed_and_has_its_type(self):
        for document in DOCUMENTS:
            text = read(document)
            for kind, listed in fields(text).items():
                for example in examples(text)[kind]:
                    with self.subTest(document, type=kind):
                        self.assertEqual(set(example), {"type", *listed})
                        self.assertTrue(is_accepted(example), example)
                        self.check_fields(example, listed)

    def check_fields(self, example, listed):
        for key, (written, _) in listed.items():
            without = {name: value for name, value in example.items() if name != key}
            self.assertFalse(is_accepted(without), f"the Host does not need {key}")
            expected, can_be_null = written.removesuffix("?"), written.endswith("?")
            self.assertIn(expected, SAMPLES)
            # start and end of init are null together.
            together = {"start", "end"} if key in ("start", "end") else {key}
            self.assertEqual(is_accepted(example | dict.fromkeys(together)), can_be_null, f"{key}: null")
            for other, value in SAMPLES.items():
                if other != expected:
                    self.assertFalse(is_accepted(example | {key: value}), f"{key} may be {other}")

    def test_integers_have_their_ranges(self):
        for document in DOCUMENTS:
            text = read(document)
            for kind, listed in fields(text).items():
                example = examples(text)[kind][0]
                for key, (written, bounds) in listed.items():
                    if written.startswith("integer") and bounds != "-" and key != "proto":
                        with self.subTest(document, type=kind, field=key):
                            self.check_range(example | dict.fromkeys(("start", "end") if kind == "init" else (), 1), key, bounds)

    def check_range(self, example, key, bounds):
        low, high = bounds.split("–")
        if key == "stack":
            example = example | {"used": None}  # it may not be above the stack
        low = number(low)
        high = example["stack"] if high == "stack" else number(high)
        for value, is_inside in ((low, True), (high, True), (low - 1, False), (high + 1, False)):
            self.assertEqual(is_accepted(example | {key: value}), is_inside, f"{key} = {value}")

    def test_the_version_is_that_of_the_host(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                self.assertEqual(fields(text)["hello"]["proto"][1], str(protocol.PROTO))
                self.assertEqual(examples(text)["hello"][0]["proto"], protocol.PROTO)
                self.assertEqual(set(re.findall(r"\*\*(\d+)\*\*", text)), {str(protocol.PROTO)})

    def test_the_order_is_that_of_the_host(self):
        kinds = {cls: cls.__name__.lower() for cls in protocol.Message.__args__}
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                order = {names(row[0])[0]: tuple(names(row[1])) for row in table_with(text, 2, "hello")}
                self.assertEqual(order, {kinds[cls]: following for cls, following in protocol.NEXT.items()})
                followed = {
                    names(row[0])[0]: next(name for name in names(row[3]) if name != "records")
                    for row in table_with(text, 5, "hello")
                    if "records" in names(row[3])
                }
                self.assertEqual(followed, {kinds[cls]: record for cls, record in protocol.RECORDS.items()})

    def test_the_sources_and_levels_are_those_of_the_host(self):
        read_by_host = set(re.findall(r'(?:values\.get\(|(?:new|old)\[)"(\w+)"', read("host/zri/metrics.py")))
        self.assertTrue(read_by_host)
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                self.assertEqual(tuple(sources(text)), protocol.SOURCES)
                self.assertEqual(levels(text), protocol.INIT_LEVELS)
                self.assertLessEqual(read_by_host, set().union(*sources(text).values()))

    def test_the_limits_and_the_request_are_those_of_the_host(self):
        sent = mock.Mock()
        connection.request_trace(sent, 1000, 10)
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                values = [int(row[1]) for row in tables(text)[-1][1]]
                self.assertEqual(values[:2], [connection.DEFAULT_PORT, protocol.MAX_LINE])
                [request] = re.findall(r"```text\n(.*?\n)```", text, re.DOTALL)
                sent.sendall.assert_called_once_with(request.encode())


def literals(source):
    """Join the string literals of a C file, with the integer formats of inttypes.h written as %u."""
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.DOTALL)
    code = re.sub(r'%"\s*PRI\w+(\s*"|)', lambda match: "%u" if match.group(1) else '%u"', code)
    return "".join(json.loads(f'"{text}"') for text in re.findall(r'"((?:[^"\\\n]|\\.)*)"', code))


def types_of(value):
    """Return the types that the documents may give a value that the C code writes in this way."""
    if re.match(r"%(u|d|zu)", value):
        return {"integer"}
    if value.startswith(("%s%s%s", "%s%.48s%s")):
        return {"string?"}
    if value.startswith("%s"):
        return {"integer?", "boolean"}
    if value.startswith('"'):
        return {"string"}
    if value.startswith("["):
        return {"string[]"}
    if value.startswith("{"):
        return {"object"}
    if value == ", ":  # not in the literals: the macro TRACE_BUFFER, or the name that put_name() writes
        return {"integer?", "string?"}
    if re.match(r"\d+,", value):
        return {"integer"}
    raise ValueError(f"the test does not know how the Target writes this value: {value[:20]!r}")


def target_messages():
    """Return {message: {field: what follows its name}} of the JSON in the C files."""
    found = {}
    for path in (ROOT / "target/src").glob("*.c"):
        for kind, body in re.findall(r'\{"type": "(\w+)"(.*?)\}\n', literals(path.read_text(encoding="utf-8")), re.DOTALL):
            assert kind not in found, f"{kind} is written in two places"
            parts = re.split(r'"(\w+)": ', body)
            found[kind] = dict(zip(parts[1::2], parts[2::2]))
    return found


class TargetTest(unittest.TestCase):
    def test_the_messages_and_fields_are_those_of_the_target(self):
        sent = target_messages()
        for document in DOCUMENTS:
            listed = fields(read(document))
            with self.subTest(document):
                self.assertEqual(set(sent), set(listed))
            for kind in set(sent) & set(listed):
                with self.subTest(document, type=kind):
                    self.assertEqual(list(sent[kind]), list(listed[kind]))
                    for key, value in sent[kind].items():
                        self.assertIn(listed[kind][key][0], types_of(value), key)

    def test_the_version_is_that_of_the_target(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                self.assertEqual(target_messages()["hello"]["proto"].rstrip(", "), fields(read(document))["hello"]["proto"][1])

    def test_the_sources_levels_and_value_names_are_those_of_the_target(self):
        metrics, boot = read("target/src/metrics.c"), read("target/src/boot.c")
        sent_sources = re.findall(r'SOURCE\(CONFIG_\w+, "(\w+)"\)', metrics)
        sent_levels = re.findall(r'\[INIT_LEVEL_ORD\(\w+\)\] = "(\w+)"', boot)
        sent_values = set(re.findall(r'put_(?:value|key)\("(\w+)"', metrics))
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                self.assertEqual(list(sources(text)), sent_sources)
                self.assertEqual(list(levels(text)), sent_levels)
                self.assertEqual(set().union(*sources(text).values()), sent_values)

    def test_the_limits_are_those_of_the_target(self):
        agent = read("target/src/agent.c")
        [longest] = re.findall(r"#define LONGEST_TRACE_MS (\d+)", agent)
        [request] = re.findall(r"char data\[(\d+)\]", agent)
        port = re.search(r"config ZRI_AGENT_TCP_PORT\n(?:\t.*\n)*?\tdefault (\d+)", read("target/Kconfig")).group(1)
        self.assertIn('"trace "', agent)
        for document in DOCUMENTS:
            with self.subTest(document):
                values = [row[1] for row in tables(read(document))[-1][1]]
                self.assertEqual([values[0], values[2], values[3]], [port, request, longest])


if __name__ == "__main__":
    unittest.main()
