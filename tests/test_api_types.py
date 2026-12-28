"""The answers of the real zri serve have the fields and the types that web/src/api.ts declares.

zri serve runs here in this process, so that the test can set what only time or a failure would bring. The answers
come over HTTP from a stand-in for the Target. Every answer must fit its type, and every part of each type must be
in at least one answer: a field with each kind of its values, so that neither side can be changed alone.
"""

import re
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from fake_zephyr import make_tree
from host_cli import HOST_DIR, Backend, FakeTargetTest
from test_f02_host import BEAT, FUNC, HELLO, INITS, OTHER_BUILD, boot_messages, elf, line
from test_f04_host import sample, thread
from test_f07_host import OBJECT, heap, look, metric
from test_f08_host import HELLO_WITH_TRACE, TRACE, TRACE_MESSAGE, beat, result
from ts_types import Types, check, expected

sys.path.insert(0, str(HOST_DIR))

from zri import falling, server  # noqa: E402
from zri.backend import Backend as HostBackend, Settings  # noqa: E402
from zri.history import History  # noqa: E402
from zri.zephyr_tree import ZephyrTree  # noqa: E402

API_TS = Path(__file__).resolve().parent.parent / "web/src/api.ts"

# The type of each answer. The dashboard names the same ones where it asks.
ANSWERS = {
    ("GET", "target"): "Target",
    ("GET", "boot"): "Boot",
    ("GET", "threads"): "Threads",
    ("GET", "metrics"): "Metrics",
    ("GET", "trace"): "Trace",
    ("GET", "history"): "Kept",
    ("GET", "history/run"): "PastRunDetails",
    ("GET", "history/falls"): "PastFalls",
    ("GET", "history/points"): "PastPoints",
    ("POST", "target"): "Target",
    ("POST", "trace"): "Trace",
    ("POST", "compare"): "Comparison",
    ("POST", "compare-usage"): "UsageComparison",
}
# What a type allows, but zri serve does not send. The page is made for it all the same.
NOT_SENT = {
    "Kept.error_reason = object",  # an error of SQLite has no kind
    "Comparison.warning_reasons is left out",  # they are there also when empty, and each warning has a kind
    "Comparison.warning_reasons[] = null",
    "UsageComparison.warning_reasons is left out",
    "UsageComparison.warning_reasons[] = null",
}


def saved_usage(**changes):
    """Return a result of usage with one thread and one heap."""
    threads = {"cycles": 1000, "lost": 0, "items": [{"name": "work", "cycles": 100, "stack": 1000, "used": 400}]}
    heaps = {"full": False, "items": [{"name": "demo_heap", "most_used": 1000, "size": 4000}]}
    return {"format": 2, "time": "2026-12-26T00:00:00+00:00", "fw": "1.0.0", "board": "demo", "zephyr": "4.5.1",
            "start_ms": 5000, "end_ms": 15000, "threads": threads, "heaps": heaps, **changes}  # fmt: skip


class ApiTypesTest(FakeTargetTest):
    def setUp(self):
        super().setUp()
        source = API_TS.read_text(encoding="utf-8")
        self.types = Types(source)
        [self.format] = re.findall(r"^const FORMAT = (\d+);", source, re.MULTILINE)
        self.seen = set()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        # So that a fall shows after some looks instead of after minutes. A look then ends a period.
        for name, value in ("PERIOD_S", 0), ("PERIOD_LOOKS", 1):
            patch = mock.patch.object(falling, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        quiet = mock.patch.object(HostBackend, "_say")
        quiet.start()
        self.addCleanup(quiet.stop)

    # zri serve, and its client

    def serve_api(self, zephyr=None, history=None, target=True, elf_file=None):
        backend = HostBackend(Settings(10, elf_file, zephyr, history), lambda: None)
        http = server.Server(0, backend, {})
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        client = Backend.__new__(Backend)  # only its requests. It would start another process
        client.port = http.server_port
        # A port of its own, so that the zri serve of another scenario does not take the connection.
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        self.server.settimeout(10)
        self.addCleanup(lambda: backend._link and backend._link.leave())  # first, so that it does not come back
        if target:
            backend.choose("127.0.0.1", self.server.getsockname()[1])
        return client

    def accept(self, data):
        connection, _ = self.server.accept()
        self.addCleanup(connection.close)
        connection.settimeout(10)
        connection.sendall(data)
        return connection

    def ask(self, method, name, request=None):
        """Ask, compare the answer with its type, and return the status and the answer."""
        status, answer = self.client.get(name) if method == "GET" else self.client.post(name, request)
        self.assertEqual(answer.pop("format"), int(self.format), f"{method} {name}: the number of the format")
        kind = ANSWERS[method, name.partition("?")[0]] if status == 200 else "Refusal"
        self.assertEqual(check(answer, self.types.named(kind), kind, self.seen), [], f"{method} {name}")
        return status, answer

    def checked(self, method, name, request=None, status=200):
        """Ask for an answer with this status."""
        found, answer = self.ask(method, name, request)
        self.assertEqual(found, status, f"{method} {name}: {answer}")
        return answer

    def until(self, name, is_expected):
        """Ask until the answer is as expected. Every answer on the way is compared with its type."""
        deadline = time.monotonic() + 10
        while True:
            status, answer = self.ask("GET", name)
            if status == 200 and is_expected(answer):
                return answer
            self.assertLess(time.monotonic(), deadline, f"{name} stays {status} {answer}")
            time.sleep(0.02)

    # What brings each answer

    def without_target(self):
        self.client = self.serve_api(target=False)
        for name, status in ("target", 200), ("boot", 503), ("threads", 503), ("metrics", 503), ("trace", 200):
            self.checked("GET", name, status=status)
        self.checked("GET", "history", status=404)

    def comparisons(self):
        old = result(("a", 2), ("b", 4), ("gone", 1), ("uncounted", 1))
        new = result(("a", 2), ("b", 7), ("added", 1), ("uncounted", 1), ready=None)
        for step in (old["steps"][3], new["steps"][3]):
            step["start"] = step["end"] = None  # not measurable
        new["steps"][0]["result"] = -5
        for step in (old["steps"][2], new["steps"][2]):
            step["device"] = "uart@40"
        new["board"], new["main"], new["lost"] = "other", None, 3
        self.checked("POST", "compare", {"old": old, "new": new})
        self.checked("POST", "compare", {"old": new, "new": old})
        self.checked("POST", "compare", {"old": old, "new": old})
        self.checked("POST", "compare", {}, status=400)

        threads = saved_usage()["threads"]
        threads["items"].append({"name": "new", "cycles": 10, "stack": 500, "used": None})
        threads["items"][0].update(stack=2000, used=900)
        heaps = {"full": True, "items": [{"name": "other_heap", "most_used": None, "size": 4000}]}
        changed = saved_usage(board="other", threads=threads, heaps=heaps)
        self.checked("POST", "compare-usage", {"old": saved_usage(), "new": changed})
        self.checked("POST", "compare-usage", {"old": changed, "new": saved_usage()})
        unmeasured = saved_usage()
        unmeasured["threads"]["items"][0]["used"] = None
        unmeasured["heaps"]["items"][0]["most_used"] = None
        self.checked("POST", "compare-usage", {"old": unmeasured, "new": saved_usage()})
        self.checked("POST", "compare-usage", {"old": saved_usage(), "new": unmeasured})
        for absent in "threads", "heaps":
            self.checked("POST", "compare-usage", {"old": saved_usage(), "new": saved_usage(**{absent: None})})

    def boot_and_values(self):
        """A Target with all that it can report, and one with little, and a zri serve with names, and one without."""
        path = self.folder / "zephyr.elf"
        path.write_bytes(elf(("demo_heap", 0x1000, OBJECT, 1), ("spi_init", 8961, FUNC, 1)))
        self.client = self.serve_api(elf_file=path)
        first = self.accept(HELLO)
        self.until_connected()
        self.checked("GET", "boot", status=503)  # not sent yet
        first.sendall(
            boot_messages(hello=b"")
            + sample(1000, thread("net", 100), thread(None, 0, used=None, id=5))
            + look(
                heap(),
                metric("heap", 0x1001, free=None, allocated=None, max=None),
                metric("slab", 0x2000, free=None, allocated=None, max=None),
                metric("cpu", 0, total=1000, busy=100),
                metric("stats", 0x3000, "sensor", reads=40, level=None),
                metric("net", 1, "eth0", bytes_sent=1, errors=None),
                sources=["heap", "slab", "cpu", "stats", "net"],
            )
            + BEAT
        )
        self.until("target", lambda target: target["uptime_ms"] is not None)
        for name in "boot", "threads", "metrics":
            self.checked("GET", name)
        first.sendall(
            sample(2000, thread("net", 350), thread(None, 0, used=None, id=5))
            + look(
                metric("cpu", 0, total=2000, busy=200),
                metric("stats", 0x3000, "sensor", reads=42, level=None),
                metric("net", 1, "eth0", bytes_sent=3),
                sources=["cpu", "stats", "net"],
            )
            + BEAT
        )
        self.until("threads", lambda threads: threads["threads"][0]["cpu_percent"] == 25)
        self.until("metrics", lambda metrics: not metrics["sources"]["heap"]["collected"])
        path.write_bytes(elf(build=OTHER_BUILD))
        first.close()
        self.until("target", lambda target: target["state"] == "disconnected")
        self.accept(boot_messages(INITS[:2], main=None, ready=None) + BEAT)  # no step has a trusted time
        self.until("target", lambda target: target["elf_error"] and target["state"] == "connected")
        self.checked("GET", "boot")  # without names
        self.checked("POST", "target", {"host": "127.0.0.1", "port": 1})
        self.checked("POST", "target", {"host": "not a host"}, status=400)

    def until_connected(self):
        self.until("target", lambda target: target["firmware"])

    def traces(self):
        tree = make_tree(self.folder / "tree")
        self.client = self.serve_api(zephyr=ZephyrTree(tree))
        target = self.accept(HELLO_WITH_TRACE + BEAT)
        self.until_connected()
        self.checked("GET", "trace")  # none
        self.checked("POST", "trace", {"ms": 0}, status=400)  # a refusal without a kind
        self.checked("POST", "trace", {"ms": 1})
        self.checked("POST", "trace", {"ms": 1}, status=409)
        target.sendall(BEAT)
        target.recv(100)
        self.until("trace", lambda trace: trace["state"] == "recording")
        self.checked("GET", "target")

        go_on = threading.Event()
        convert = ZephyrTree.convert
        with mock.patch.object(ZephyrTree, "convert", lambda *args: (go_on.wait(10), convert(*args))[1]):
            target.sendall(line(TRACE_MESSAGE) + TRACE + BEAT)
            self.until("trace", lambda trace: trace["state"] == "converting")
            go_on.set()
            self.until("trace", lambda trace: trace["state"] == "ready")
        self.checked("POST", "trace", {"ms": 1})
        target.close()
        self.until("trace", lambda trace: trace["state"] == "failed")
        self.checked("POST", "trace", {"ms": 1}, status=409)

    def histories(self):
        """A run with a memory that falls, then stays low, and a connection that is lost in between."""
        history = History(self.folder / "history.sqlite", 10**9)

        def close():  # before the folder is removed, which Windows refuses while the file is open
            with history.lock:
                history._db.close()

        self.addCleanup(close)
        self.client = self.serve_api(history=history)
        target = self.accept(HELLO)
        self.until_connected()
        self.checked("GET", "history")  # no run yet

        def send(number, free):
            target.sendall(
                sample(1000 * number, thread("net", 100 * number))
                + look(
                    heap(free=free, allocated=1000 - free),
                    metric("slab", 0x2000, free=free, allocated=1000 - free, max=1000),
                    metric("cpu", 0, total=1000 * number, busy=10 * number),
                    metric("stats", 0x3000, "sensor", reads=number),
                    metric("net", 1, "eth0", bytes_sent=number),
                    sources=["heap", "slab", "cpu", "stats", "net"],
                )
                + beat(1000 * number)
            )
            self.until("target", lambda now: now["uptime_ms"] == 1000 * number)

        send(1, 1000)
        # The history is saved right after the report of a beat, so wait for what is asked of it.
        self.until("history", lambda kept: kept["runs"])
        self.checked("GET", "history/run?run=1")  # one look has no interval
        for number in range(2, 13):
            send(number, 1000 - 80 * number)
        self.assertIsNotNone(self.checked("GET", "metrics")["sources"]["heap"]["items"][0]["falling"])
        for number in range(13, 60):
            time.sleep(0.002)
            send(number, 40)
            falls = self.checked("GET", "metrics")["sources"]["heap"]["items"][0]["falling"]
            if falls and falls["left_ms"] is None:
                break
        self.checked("GET", "history/falls?run=1")

        target.close()
        self.until("target", lambda now: now["state"] == "disconnected")
        target = self.accept(HELLO)
        self.until_connected()
        send(number + 1, 40)
        details = self.until("history/run?run=1", lambda details: details["gaps"])
        for value in details["values"]:
            query = "&".join(f"{key}={value[key]}" for key in ("source", "id", "name", "field"))
            self.checked("GET", f"history/points?run=1&{query}&from_ms=0&to_ms={2**62}")
        self.checked("GET", "history/falls?run=1")
        self.checked("GET", "history/run?run=99", status=404)
        disk_is_full = mock.patch.object(History, "_save", side_effect=sqlite3.OperationalError("disk is full"))
        with disk_is_full, mock.patch("zri.history.print", create=True):
            send(number + 2, 40)
            self.until("history", lambda kept: kept["error"])

    def test_answers_have_the_types_of_the_dashboard(self):
        for scenario in self.without_target, self.comparisons, self.boot_and_values, self.traces, self.histories:
            with self.subTest(scenario.__name__):
                scenario()
        every = set()
        for kind in {*ANSWERS.values(), "Refusal"}:
            every |= expected(self.types.named(kind), kind)
        self.maxDiff = None
        self.assertEqual(sorted(every - self.seen - NOT_SENT), [], "no answer had these. Is the type still right?")
        self.assertEqual(sorted(NOT_SENT & self.seen), [], "these are sent now. Take them out of NOT_SENT.")

    def test_every_path_of_the_api_has_its_type(self):
        served = {("GET", path.removeprefix("/api/")) for path in [*server.GET, *server.HISTORY]}
        served |= {("POST", path.removeprefix("/api/")) for path in server.POST}
        self.assertEqual(served, set(ANSWERS))

    def test_the_dashboard_asks_for_the_same_types(self):
        asked = set()
        for path in API_TS.parent.glob("*.ts*"):
            if ".test." not in path.name:
                source = path.read_text(encoding="utf-8")
                asked |= set(re.findall(r"\b(get|post|useAnswer|useLoaded)<(\w+)>\(\s*[\"`]([\w/-]+)", source))
        self.assertTrue(asked)
        for function, kind, name in asked:
            with self.subTest(name):
                self.assertEqual(ANSWERS.get(("POST" if function == "post" else "GET", name)), kind)


if __name__ == "__main__":
    unittest.main()
