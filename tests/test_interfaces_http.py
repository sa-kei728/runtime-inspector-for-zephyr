"""docs/interfaces/http-api.md and its translation describe the HTTP API of zri serve.

The types of the answers are compared with web/src/api.ts, which tests/test_api_types.py compares with the real
answers. The requests, their parameters, and the refusals are compared with zri serve, which runs here in this
process with a stand-in for the backend, so that every state can be set.
"""

import ast
import json
import re
import sys
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from host_cli import HOST_DIR, Backend
from test_api_types import ANSWERS, API_TS, NOT_SENT, saved_usage
from test_f08_host import result
from ts_types import Field, Types, parse

sys.path.insert(0, str(HOST_DIR))

from zri import api, server  # noqa: E402
from zri.backend import CannotRecord, Recording, Reports, Snapshot  # noqa: E402
from zri.history import HistoryError  # noqa: E402
from zri.reason import KINDS, Reason  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = ("docs/interfaces/http-api.md", "docs/ja/interfaces/http-api.md")
NEEDED = {"docs/interfaces/http-api.md": ("yes", "no"), "docs/ja/interfaces/http-api.md": ("はい", "いいえ")}
SOURCES = (Path(api.__file__), Path(server.__file__))
POSTS = [f"POST {path}" for path in server.POST]
EVERY = [f"GET {path}" for path in [*server.GET, *server.HISTORY, server.TRACE_FILE]] + POSTS
REPORTED = ("GET /api/boot", "GET /api/threads", "GET /api/metrics")
HISTORIES = tuple(f"GET {path}" for path in server.HISTORY)
JSON = {"Content-Type": "application/json"}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def tables(document):
    """Return {heading: [the rows of each table under it, without its head]}."""
    found, heading, rows = {}, "", None
    for line in read(document).splitlines():
        if line.startswith("#"):
            heading = line.lstrip("# ")
        if not line.startswith("|"):
            rows = None
        elif rows is None:
            rows = []
            found.setdefault(heading, []).append(rows)
        elif not line.startswith("|---"):
            rows.append([cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line)[1:-1]])
    return found


def names(cell):
    return re.findall(r"`([^`]+)`", cell)


def table_with(document, first):
    """Return the table whose head begins with this cell."""
    lines = read(document).split(f"\n| {first} |", 1)[1].split("\n\n")[0].splitlines()[2:]
    return [[cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]] for line in lines]


def parameters(document):
    """Return {request: {name: (type, needed, default, range)}}."""
    return {
        heading.strip("`"): {names(row[0])[0]: (names(row[1])[0], row[2], row[3].strip("`"), row[4]) for row in rows}
        for heading, [rows] in ((h, t) for h, t in tables(document).items() if re.match(r"`(GET|POST) ", h))
    }


class Documented:
    """The types of the answers in a document. It reads them as ts_types reads those of a TypeScript file."""

    def __init__(self, document):
        self.tables = {}
        for heading, found in tables(document).items():
            if match := re.fullmatch(r"`(\w+)(?:<(\w+)>)?`", heading):
                self.tables[match[1]] = match[2], found[0]
        self.used = set()

    def named(self, name, argument=None):
        self.used.add(name)
        parameter, rows = self.tables[name]
        arguments = {parameter: argument} if parameter else {}
        fields = {}
        for row in rows:
            field = names(row[0])[0]
            found = parse(self, names(row[1])[0], arguments)
            fields[field.removesuffix("?")] = Field(found, field.endswith("?"), None)
        return ("object", fields)


def shape(type_, path, sent_always):
    """Return the type without the names of its parts. sent_always: fields that are not left out."""
    kind = type_[0]
    if kind == "union":
        return ("union", sorted((shape(member, path, sent_always) for member in type_[1]), key=repr))
    if kind == "object" and len(type_) > 1:
        fields = {}
        for name, field in type_[1].items():
            is_optional = field.is_optional and f"{path}.{name} is left out" not in sent_always
            fields[name] = shape(field.type, f"{path}.{name}", sent_always), is_optional
        return ("object", fields)
    if kind in ("array", "record"):
        return (kind, shape(type_[1], path, sent_always))
    return type_


class TypesTest(unittest.TestCase):
    def test_the_answers_have_the_fields_and_types_of_the_dashboard(self):
        dashboard = Types(API_TS.read_text(encoding="utf-8"))
        for document in DOCUMENTS:
            documented = Documented(document)
            for kind in [*sorted(set(ANSWERS.values())), "Refusal"]:
                with self.subTest(document, type=kind):
                    self.maxDiff = None
                    self.assertEqual(
                        shape(documented.named(kind), kind, ()), shape(dashboard.named(kind), kind, NOT_SENT)
                    )
            with self.subTest(document):
                self.assertEqual(documented.used, set(documented.tables), "a table that no answer uses")

    def test_the_requests_and_their_answers(self):
        served = {("GET", path) for path in [*server.GET, *server.HISTORY, server.TRACE_FILE]}
        served |= {("POST", path) for path in server.POST}
        methods = {name.removeprefix("do_") for name in vars(server.Handler) if name.startswith("do_")}
        self.assertEqual(methods, {"GET", "POST"})
        for document in DOCUMENTS:
            with self.subTest(document):
                listed = {}
                for row in table_with(document, "Method" if "/ja/" not in document else "メソッド"):
                    listed[names(row[0])[0], names(row[1])[0]] = names(row[3])[0]
                self.assertEqual(set(listed), served)
                for (method, path), answer in listed.items():
                    expected = ANSWERS.get((method, path.removeprefix("/api/")), "file")
                    self.assertEqual(answer, expected, f"{method} {path}")
                with_parameters = {f"POST {path}" for path in server.POST} | {f"GET {p}" for p in server.HISTORY}
                self.assertEqual(set(parameters(document)), with_parameters - {"GET /api/history"})

    def test_the_numbers(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                text = read(document)
                self.assertRegex(text, rf"`format`[^|\n]*\*\*{server.FORMAT}\*\*")
                self.assertIn(f"http://{server.ADDRESS}:", text)
                self.assertIn(f"{server.MOST_BYTES} ", text)

    def test_the_kinds_of_reasons_and_their_values(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                [rows] = tables(document)["Reasons" if "/ja/" not in document else "理由"]
                listed = {names(row[0])[0]: tuple(names(row[1])) for row in rows}
                self.assertEqual(listed, KINDS)


class Recorded(dict):
    """A request that notes which of its parameters are read."""

    def __init__(self, values, read_names):
        super().__init__(values)
        self.read_names = read_names

    def __getitem__(self, key):
        self.read_names.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.read_names.add(key)
        return super().get(key, default)


class StandInBackend:
    """What api.py asks of the backend, set by the test."""

    def __init__(self):
        self.snapshot = Snapshot()
        self.history = None
        self.refusal = None
        self.chosen = None
        self.why = None

    def choose(self, host, port):
        self.chosen = host, port

    def record(self, ms):
        if self.refusal:
            raise CannotRecord(self.refusal)

    def why_not_record(self, snapshot):
        return self.why


class StandInHistory:
    """A history without runs, or one that cannot be read. It is also its own reader."""

    file = Path("history.sqlite")
    size = limit = 0
    error = run = None
    asked = None

    def runs(self):
        return []

    def details(self, run):
        return None

    def points(self, *arguments):
        self.asked = arguments
        return []


class ServeApiTest(unittest.TestCase):
    """zri serve in this process, with a stand-in for the backend."""

    def setUp(self):
        self.backend = StandInBackend()
        http = server.Server(0, self.backend, {})
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        self.client = Backend.__new__(Backend)  # only its requests. It would start another process
        self.client.port = http.server_port
        self.history = StandInHistory()
        self.unreadable = False
        patch = mock.patch.object(api, "reading", self.reading)
        patch.start()
        self.addCleanup(patch.stop)

    def reading(self, file):
        if self.unreadable:
            raise HistoryError(f"cannot read the history in {file}: damaged")
        return mock.MagicMock(__enter__=lambda _: self.history, __exit__=lambda *_: False)

    def request(self, request, body=None, query="", **headers):
        method, path = request.split(" ")
        if method == "POST":
            headers = {**JSON, **headers}
            body = json.dumps(body) if not isinstance(body, str) else body
        status, _, data = self.client.request(method, path + query, body, **headers)
        return status, json.loads(data)


def valid_requests():
    """A request of each kind with all its parameters, which gets an answer."""
    boot, usage = result(("a", 2)), saved_usage()
    return {
        "POST /api/target": {"host": "target", "port": 4243},
        "POST /api/trace": {"ms": 100},
        "POST /api/compare": {"old": boot, "new": boot, "limit_percent": 10, "limit_ms": 1},
        "POST /api/compare-usage": {
            "old": usage, "new": usage, "limit_percent": 10, "limit_bytes": 128, "limit_cpu": 1,
        },
        "GET /api/history/run": {"run": "1"},
        "GET /api/history/falls": {"run": "1"},
        "GET /api/history/points": {
            "run": "1", "source": "cpu", "id": "0", "name": "0", "field": "percent", "from_ms": "0", "to_ms": "10",
            "points": "500", "show": "value",
        },
    }  # fmt: skip


def query_of(values):
    return "?" + "&".join(f"{key}={value}" for key, value in values.items())


class ParametersTest(ServeApiTest):
    def setUp(self):
        super().setUp()
        self.backend.history = self.history
        self.history.details = self.details
        self.history.spaces = lambda run: []

    def details(self, run):
        kept = mock.MagicMock(id=run, address="a:1", fw="1", board="b", zephyr="4", start_ms=0, end_ms=0)
        return mock.MagicMock(run=kept, interval_ms=None, gaps=[], names=[])

    def status(self, request, values):
        if request.startswith("POST"):
            return self.request(request, values)[0]
        return self.request(request, query=query_of(values))[0]

    def test_the_host_reads_the_parameters_of_the_documents(self):
        for request, values in valid_requests().items():
            read_names_ = set()
            method, path = request.split(" ")
            if method == "POST":
                with mock.patch.object(api, "_object", lambda found: found):
                    server.POST[path](self.backend, Recorded(values, read_names_))
            else:
                server.HISTORY[path](self.backend, Recorded(values, read_names_))
            for document in DOCUMENTS:
                with self.subTest(document, request=request):
                    self.assertEqual(read_names_, set(parameters(document)[request]))

    def test_needed_parameters(self):
        for document in DOCUMENTS:
            yes, no = NEEDED[document]
            for request, listed in parameters(document).items():
                valid = valid_requests()[request]
                self.assertEqual(self.status(request, valid), 200, request)
                for name, (_, needed, default, _) in listed.items():
                    with self.subTest(document, request=request, name=name):
                        without = {key: value for key, value in valid.items() if key != name}
                        self.assertIn(needed, (yes, no))
                        self.assertEqual(self.status(request, without), 400 if needed == yes else 200)
                        self.assertEqual(default == "-", needed == yes)

    def test_types(self):
        samples = {"integer": 1, "number": 1.5, "string": "x", "boolean": True, "array": [], "null": None}
        for document in DOCUMENTS:
            for request, listed in parameters(document).items():
                for name, (kind, *_) in listed.items():
                    with self.subTest(document, request=request, name=name):
                        if request.startswith("POST"):
                            self.check_body_type(request, name, kind, samples)
                        else:
                            self.check_query_type(request, name, kind)

    def check_body_type(self, request, name, kind, samples):
        self.assertIn(kind, ("integer", "number", "string", "object"))
        accepted = {"integer": ["integer"], "number": ["integer", "number"], "string": ["string"], "object": []}
        for other, value in samples.items():
            status = self.status(request, {**valid_requests()[request], name: value})
            self.assertEqual(status, 200 if other in accepted[kind] else 400, f"{name} as {other}")

    def check_query_type(self, request, name, kind):
        self.assertIn(kind, ("integer", "string"))
        status = self.status(request, {**valid_requests()[request], name: "x"})
        self.assertEqual(status, 400 if kind == "integer" or name == "show" else 200, name)

    def test_ranges(self):
        for document in DOCUMENTS:
            for request, listed in parameters(document).items():
                for name, (kind, _, _, limits) in listed.items():
                    with self.subTest(document, request=request, name=name):
                        self.check_range(request, name, kind, limits)

    def check_range(self, request, name, kind, limits):
        found = re.match(r"`(\d+)–(\d*)`", limits)
        if not found:
            if names(limits):  # the values that it can have
                for value in names(limits):
                    self.assertEqual(self.status(request, {**valid_requests()[request], name: value}), 200)
            else:
                self.assertTrue(limits == "-", limits)
                self.assertNotIn(kind, ("integer", "number"))
            return
        low, high = int(found[1]), int(found[2]) if found[2] else None
        if kind == "string":
            make = "a".__mul__
        else:
            make = str if request.startswith("GET") else int
        cases = [(low, 200), (low - 1, 400)]
        cases += [(high, 200), (high + 1, 400)] if high is not None else [(2**62, 200)]
        for value, expected in cases:
            values = {**valid_requests()[request], name: make(value)}
            # from_ms must not be after to_ms.
            if name == "from_ms":
                values["to_ms"] = str(2**63 - 1)
            if name == "to_ms":
                values["from_ms"] = "0"
            self.assertEqual(self.status(request, values), expected, f"{name} = {value}")

    def test_defaults(self):
        for document in DOCUMENTS:
            for request, listed in parameters(document).items():
                for name, (_, _, default, _) in listed.items():
                    if default != "-":
                        with self.subTest(document, request=request, name=name):
                            self.check_default(request, name, default)

    def check_default(self, request, name, default):
        """What the Host does without the parameter must be what it does with the value of the document."""
        valid = valid_requests()[request]
        without = {key: value for key, value in valid.items() if key != name}
        value = default if request.startswith("GET") or not default.isdigit() else int(default)
        self.assertEqual(self.used(request, without), self.used(request, {**valid, name: value}))
        other = "change" if name == "show" else type(value)(int(default) + 1)
        self.assertNotEqual(self.used(request, without), self.used(request, {**valid, name: other}))

    def used(self, request, values):
        """Return what a request with these parameters hands on."""
        limits = []

        def noted(kind):
            return lambda *found: limits.append(found) or kind(*found)

        with mock.patch.object(api, "Limits", noted(api.Limits)):
            with mock.patch.object(api, "UsageLimits", noted(api.UsageLimits)):
                self.assertEqual(self.status(request, values), 200)
        return limits, self.backend.chosen, self.history.asked and self.history.asked[1:]


class RefusalTest(ServeApiTest):
    def setUp(self):
        super().setUp()
        self.seen = set()  # (status, kind, request, error)
        self.raised = set()  # (file, line) of each ApiError
        original = api.ApiError.__init__

        def noted(error, *arguments):
            caller = sys._getframe(1)
            self.raised.add((Path(caller.f_code.co_filename), caller.f_lineno))
            original(error, *arguments)

        patch = mock.patch.object(api.ApiError, "__init__", noted)
        patch.start()
        self.addCleanup(patch.stop)

    def refused(self, request, body=None, query="", name=None, **headers):
        status, answer = self.request(request, body, query, **headers)
        self.assertGreaterEqual(status, 400, f"{request}: {answer}")
        kind = answer.get("error_reason", {}).get("kind", "none")
        self.seen.add((status, kind, name or request, answer["error"]))

    def senders(self):
        for request in EVERY:
            self.refused(request, {}, Host="elsewhere")
            self.refused(request, {}, Origin="http://elsewhere")

    def paths_and_bodies(self):
        self.refused("GET /api/nothing", name="GET <other>")
        self.refused("POST /api/nothing", name="POST <other>")
        self.refused("GET /")
        for request in POSTS:
            self.refused(request, "{")
            self.refused(request, [])
            self.refused(request, {}, **{"Content-Type": "text/plain"})
            self.refused(request, None, **{"Content-Length": "x"})
            self.refused(request, None, **{"Content-Length": "-1"})
            self.refused(request, None, **{"Content-Length": str(server.MOST_BYTES + 1)})

    def wrong_values(self):
        self.refused("POST /api/target", {"host": "a b"})
        self.refused("POST /api/target", {"host": "a", "port": 0})
        self.refused("POST /api/trace", {"ms": 0})
        boot, usage = result(("a", 2)), saved_usage()
        for request, good, other in ("POST /api/compare", boot, usage), ("POST /api/compare-usage", usage, boot):
            self.refused(request, {"old": good, "new": good, "limit_percent": -1})
            damaged = [
                [], {"format": 9}, {"format": good["format"]}, {**good, "time": "x"},
                {**good, "time": "2026-12-26T00:00:00+09:00"}, other,
            ]  # fmt: skip
            for new in damaged:
                self.refused(request, {"old": good, "new": new})

    def nothing_reported(self):
        for request in REPORTED:
            self.refused(request)  # no target
        errors = [
            Reason("why", kind, **dict.fromkeys(KINDS[kind], "x"))
            for kind in ("connection_refused", "no_address", "no_answer", "target_silent", "target_closed",
                         "unsupported_protocol", "bad_message")
        ]  # fmt: skip
        for error in [None, Reason("an error of the system"), *errors]:
            self.backend.snapshot = Snapshot(address="a:1", error=error)
            for request in REPORTED:
                self.refused(request)
        hello = mock.MagicMock(trace_buffer=None)
        reports = Reports(hello, None, datetime.now(timezone.utc), beat=mock.MagicMock())
        self.backend.snapshot = Snapshot(address="a:1", reports=reports)
        for request in REPORTED:
            self.refused(request)
        self.refused("POST /api/trace", {"ms": 1})

    def traces(self):
        self.backend.snapshot = Snapshot(recording=Recording("failed", 1))
        self.refused("GET /api/trace/file")
        for kind in ("no_target_chosen", "not_connected", "trace_needs_zephyr", "trace_unfinished", "zephyr_version"):
            self.backend.refusal = Reason("why", kind, **dict.fromkeys(KINDS[kind], "x"))
            self.refused("POST /api/trace", {"ms": 1})

    def histories(self):
        valid = {request: values for request, values in valid_requests().items() if request.startswith("GET")}
        valid["GET /api/history"] = {}
        for request in HISTORIES:
            self.refused(request, query=query_of(valid[request]))  # no history
        self.backend.history = self.history
        for request in "GET /api/history/run", "GET /api/history/falls":
            self.refused(request, query="?run=1")
            self.refused(request, query="?run=x")
        points = valid["GET /api/history/points"]
        self.refused("GET /api/history/points", query=query_of(points))  # no such run
        for change in {"show": "x"}, {"from_ms": "11"}, {"run": "x"}:
            self.refused("GET /api/history/points", query=query_of({**points, **change}))
        self.refused("GET /api/history/points", query="?run=1")
        self.unreadable = True
        for request in HISTORIES:
            self.refused(request, query=query_of(valid[request]))

    def test_the_refusals_are_those_of_the_documents(self):
        for scenario in (
            self.senders, self.paths_and_bodies, self.wrong_values, self.nothing_reported, self.traces, self.histories
        ):  # fmt: skip
            self.backend.__init__()
            scenario()
        for document in DOCUMENTS:
            with self.subTest(document):
                self.check_refusals(document)
        self.check_every_raise()

    def check_refusals(self, document):
        documented, patterns = set(), {}
        for row in table_with(document, "Status" if "/ja/" not in document else "番号"):
            status, requests, text = int(names(row[0])[0]), names(row[2]), names(row[3])[0]
            pattern = ".+".join(map(re.escape, re.split(r"<[^>]+>", text)))
            for kind in names(row[1]):
                for request in EVERY if requests == ["*"] else requests:
                    documented.add((status, kind, request, text))
                    patterns.setdefault((status, kind, request), []).append((pattern, text))
        found = set()
        for status, kind, request, error in self.seen:
            listed = patterns.get((status, kind, request), [])
            matching = [text for pattern, text in listed if re.fullmatch(pattern, error)]
            # The most exact text, so that a row with <why> does not take what has a row of its own.
            text = max(matching, key=lambda text: len(re.sub(r"<[^>]+>", "", text)), default=f"not listed: {error}")
            found.add((status, kind, request, text))
        self.maxDiff = None
        self.assertEqual(sorted(found), sorted(documented))

    def check_every_raise(self):
        """A new refusal needs a case here, so that it is compared with the documents."""
        for source in SOURCES:
            for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "ApiError":
                    lines = range(node.lineno, node.end_lineno + 1)
                    self.assertTrue(
                        any(file == source and line in lines for file, line in self.raised),
                        f"no test reaches the ApiError in {source.name}:{node.lineno}",
                    )


if __name__ == "__main__":
    unittest.main()
