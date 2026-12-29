"""F10 on the Host side, without Zephyr: what zri serve keeps in its file, and how its API gives it back."""

import contextlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest import mock
from urllib.parse import urlencode

from fake_zephyr import make_tree
from host_cli import HOST_DIR, Backend, FakeTargetTest, run_host
from test_f02_host import BUILD, HELLO, line
from test_f04_host import sample, thread
from test_f07_host import heap, look, metric
from test_f08_host import HELLO_WITH_TRACE, TRACE, TRACE_MESSAGE, ServeTest, beat

sys.path.insert(0, str(HOST_DIR))

from zri.history import History, HistoryError, Name, Origin, _uri, default_file, reading  # noqa: E402
from zri.protocol import Hello  # noqa: E402

SAVED_BEFORE = Path(__file__).resolve().parent / "saved"  # by the released versions in their names

HEAP = {"source": "heap", "id": "0x1000", "name": "0x1000", "field": "used"}
READS = {"source": "stats", "id": "0x3000", "name": "sensor", "field": "reads"}
NET_THREAD = {"source": "threads", "id": "0x20000430", "name": "net", "field": "cpu_percent"}

# Each process is for one Target. They wait, so that they open the file at the same time.
OPEN_AND_SAVE = """
import os, sys, time
from datetime import datetime, timezone
from pathlib import Path
from zri.history import History, Name, Origin
from zri.protocol import Hello

time.sleep(max(0, float(sys.argv[2]) - time.time()))
history = History(Path(sys.argv[1]), 10**9)
history.connected(Origin(str(os.getpid()), Hello("0.1.0", "board", "4.5.1", None, None)))
now = datetime.now(timezone.utc)
history.add("metrics", now, {Name("stats", "0x1", "s", "v"): 1})
history.save(now, 1000, None)
"""

# It ends while it writes more than its cache holds, so that the -journal file is needed to undo it.
STOP_WHILE_WRITING = """
import os, sqlite3, sys

db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("PRAGMA cache_size = 1")
db.execute("BEGIN IMMEDIATE")
db.execute("INSERT INTO notes VALUES (zeroblob(2000000))")
os._exit(0)
"""


def report(uptime_ms, used=100, reads=0):
    """What a Target sends until its next beat."""
    return look(heap(allocated=used), metric("stats", 0x3000, "sensor", reads=reads)) + beat(uptime_ms)


class HistoryTest(ServeTest):
    def setUp(self):
        super().setUp()
        self.file = self.folder / "new" / "history.sqlite"

    def start(self, data, *options):
        return super().start(data, "--history", self.file, *options)

    def runs(self, backend, count=1):
        return backend.wait_for("history", lambda history: len(history["runs"]) == count)["runs"]

    def send_later(self, client, data):
        """The clock of Windows has steps of 16 ms. Looks in the same step would become one point."""
        time.sleep(0.05)
        client.sendall(data)

    def points(self, backend, run, value, **changes):
        query = {"run": run, "from_ms": 0, "to_ms": 2**62, "points": 5000, **value, **changes}
        status, answer = backend.get(f"history/points?{urlencode(query)}")
        self.assertEqual(status, 200, answer)
        return answer["points"]

    def wait_for_values(self, backend, run, value, expected, **changes):
        """The range of time is only as long as the run, so that each look has its own point."""
        for _ in range(100):
            _, details = backend.get(f"history/run?run={run}")
            start, end = (round(datetime.fromisoformat(details[of]).timestamp() * 1000) for of in ("start", "end"))
            points = self.points(backend, run, value, from_ms=start, to_ms=end, **changes)
            if [p["low"] for p in points] == expected:
                return points
            time.sleep(0.05)
        self.fail(f"{points} instead of {expected}")

    def test_values_over_time(self):
        backend, client = self.start(
            HELLO + sample(1000, thread("net", 100)) + report(1000, reads=5)
        )
        self.send_later(
            client, sample(2000, thread("idle", 900, id=1), thread("net", 200)) + report(2000, used=300, reads=9)
        )
        history = backend.wait_for("history", lambda history: history["runs"])
        self.assertEqual((history["file"], history["limit_bytes"], history["error"]), (str(self.file), 10**9, None))
        self.assertGreater(history["size_bytes"], 0)
        [run] = history["runs"]
        self.assertEqual((run["fw"], run["board"], run["zephyr"], run["address"], run["goes_on"]),
                         ("0.1.0", "qemu_cortex_m3", "4.5.1", f"127.0.0.1:{self.port}", True))  # fmt: skip

        points = self.wait_for_values(backend, run["run"], HEAP, [100, 300])
        self.assertEqual([(p["high"], p["starts_segment"]) for p in points], [(100, True), (300, False)])
        self.wait_for_values(backend, run["run"], READS, [5, 9])
        self.wait_for_values(backend, run["run"], READS, [4], show="change")
        # The first look at the threads cannot tell their load.
        self.wait_for_values(backend, run["run"], NET_THREAD, [10])
        self.wait_for_values(backend, run["run"], {**NET_THREAD, "field": "stack_used"}, [250, 250])

        _, details = backend.get(f"history/run?run={run['run']}")
        self.assertEqual(details["gaps"], [])
        self.assertGreaterEqual(details["interval_ms"], 0)
        for value in (HEAP, READS, NET_THREAD, {**HEAP, "field": "free"}, {**NET_THREAD, "name": "idle", "id": "0x1"}):
            self.assertIn(value, details["values"])

    def test_f10_1_and_f10_4_after_the_host_was_killed(self):
        backend, client = self.start(HELLO + report(1000, used=100))
        self.send_later(client, report(2000, used=200))
        [run] = self.runs(backend)
        self.wait_for_values(backend, run["run"], HEAP, [100, 200])
        backend.process.kill()
        backend.process.wait()

        later = Backend(self, self.port, "--history", self.file)  # its Target does not answer
        [found] = later.get("history")[1]["runs"]
        self.assertEqual(found["start"], run["start"])
        self.assertEqual((found["fw"], found["board"], found["goes_on"]), ("0.1.0", "qemu_cortex_m3", False))
        self.wait_for_values(later, found["run"], HEAP, [100, 200])

    @unittest.skipUnless(sys.platform == "win32", "UNC paths are of Windows")
    def test_f10_1_on_a_unc_path(self):
        """Through the share of the drive on this computer, which administrators have.

        GitHub Actions has these rights, so there the test fails without the share, and is not skipped unnoticed.
        """
        folder = self.folder.resolve()
        share = Path(rf"\\localhost\{folder.drive[0]}$")
        unc = share / folder.relative_to(folder.anchor)
        if not unc.is_dir():
            reason = f"cannot use the share {share}: this takes the rights of an administrator"
            if os.environ.get("GITHUB_ACTIONS"):
                self.fail(reason)
            self.skipTest(reason)
        self.file = unc / "history.sqlite"
        backend, client = self.start(HELLO + report(1000, used=100))
        self.send_later(client, report(2000, used=200))
        [run] = self.runs(backend)
        self.wait_for_values(backend, run["run"], HEAP, [100, 200])
        backend.process.kill()
        backend.process.wait()

        later = Backend(self, self.port, "--history", self.file)  # checks the file that is there
        [found] = later.get("history")[1]["runs"]
        self.wait_for_values(later, found["run"], HEAP, [100, 200])

    def test_f10_7_history_of_an_older_version(self):
        files = sorted(SAVED_BEFORE.glob("history-*.sql"))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file.name):
                self.file = self.folder / file.stem / "history.sqlite"
                self.file.parent.mkdir()
                with contextlib.closing(sqlite3.connect(self.file)) as db:
                    db.execute("PRAGMA auto_vacuum = INCREMENTAL")
                    db.executescript(file.read_text())
                # Its target does not answer, so that every value is from the file.
                backend = Backend(self, self.port, "--history", self.file)
                [run] = backend.get("history")[1]["runs"]
                self.assertEqual((run["fw"], run["board"], run["zephyr"]), ("0.1.0", "qemu_cortex_m3", "4.5.1"))
                self.wait_for_values(backend, run["run"], HEAP, [100, 300])
                self.wait_for_values(backend, run["run"], READS, [5, 9])
                self.wait_for_values(backend, run["run"], NET_THREAD, [10])

    def test_target_that_ran_on_while_the_host_was_stopped(self):
        backend, _ = self.start(HELLO + report(500_000))
        self.runs(backend)
        backend.process.kill()
        backend.process.wait()
        later, _ = self.start(HELLO + report(501_000, used=200))
        [run] = later.wait_for("history", lambda history: history["runs"][0]["goes_on"])["runs"]
        points = self.wait_for_values(later, run["run"], HEAP, [100, 200])
        self.assertTrue(points[1]["starts_segment"])
        _, details = later.get(f"history/run?run={run['run']}")  # run may be from before the second look was saved
        [gap] = details["gaps"]
        self.assertEqual((gap["reason"], gap["start"], gap["end"]), ("stopped", details["start"], details["end"]))

    def test_f10_2_target_that_started_again(self):
        backend, client = self.start(HELLO + report(500_000))
        self.runs(backend)
        client.close()
        client = self.accept(HELLO + report(900))
        self.assertEqual([run["goes_on"] for run in self.runs(backend, 2)], [True, False])
        client.close()
        self.accept(HELLO.replace(b"0.1.0", b"0.2.0") + report(800))
        runs = self.runs(backend, 3)
        self.assertEqual([run["fw"] for run in runs], ["0.2.0", "0.1.0", "0.1.0"])
        for run in runs:
            self.assertEqual(backend.get(f"history/run?run={run['run']}")[1]["gaps"], [])

    def test_f10_5_connection_lost_while_the_target_runs_on(self):
        backend, client = self.start(HELLO + report(500_000, reads=5))
        run = self.runs(backend)[0]["run"]
        client.close()
        client = self.accept(HELLO + report(501_000, reads=50))
        backend.wait_for("target", lambda target: target["uptime_ms"] == 501_000)
        self.send_later(client, report(502_000, reads=52))
        points = self.wait_for_values(backend, run, READS, [5, 50, 52])
        self.assertEqual([p["starts_segment"] for p in points], [True, True, False])
        self.wait_for_values(backend, run, READS, [2], show="change")  # not across the gap
        [gap] = backend.get(f"history/run?run={run}")[1]["gaps"]
        self.assertEqual(gap["reason"], "disconnected")
        length = datetime.fromisoformat(gap["end"]) - datetime.fromisoformat(gap["start"])
        self.assertGreater(length, timedelta(seconds=0.5))  # it waits before it connects again

    def test_recording_leaves_a_gap(self):
        tree = make_tree(self.folder / "zephyr")
        backend, client = self.start(HELLO_WITH_TRACE + report(1000), "--zephyr", tree)
        backend.wait_for("history", lambda history: history["runs"])
        backend.post("trace", {"ms": 100})
        client.sendall(beat(2000))
        client.recv(100)
        client.sendall(line(TRACE_MESSAGE) + TRACE + beat(3000) + report(4000))
        details = backend.wait_for("history/run?run=1", lambda details: details["gaps"])
        self.assertEqual([gap["reason"] for gap in details["gaps"]], ["recording"])
        # The converter is a child process that the end of zri serve does not stop. Windows cannot remove
        # the files of the Zephyr tree while it runs.
        backend.wait_for("trace", lambda trace: trace["state"] == "ready")

    def test_two_hosts_share_one_file(self):
        backend, _ = self.start(HELLO + report(1000))
        with contextlib.closing(OtherTarget()) as other:
            other.setUp()
            later = Backend(self, other.port, "--history", self.file)
            other_client, _ = other.server.accept()
            self.addCleanup(other_client.close)
            other_client.sendall(HELLO + report(1000))
            for host in (backend, later):
                self.assertEqual(sorted(run["goes_on"] for run in self.runs(host, 2)), [False, True])

    def test_history_that_cannot_be_saved_does_not_stop_the_rest(self):
        backend, client = self.start(HELLO + report(1000))
        backend.wait_for("history", lambda history: history["runs"])
        with contextlib.closing(sqlite3.connect(self.file, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            client.sendall(report(2000))
            history = backend.wait_for("history", lambda history: history["error"])
            self.assertIn("locked", history["error"])
            self.assertEqual(backend.get("target")[1]["uptime_ms"], 2000)
            other.execute("ROLLBACK")
        client.sendall(report(3000))
        self.assertIsNone(backend.wait_for("history", lambda history: not history["error"])["error"])
        [gap] = backend.wait_for("history/run?run=1", lambda details: details["gaps"])["gaps"]
        self.assertEqual(gap["reason"], "not_saved")

    def test_wrong_requests(self):
        backend, _ = self.start(HELLO + report(1000))
        backend.wait_for("history", lambda history: history["runs"])
        good = {"run": 1, "from_ms": 0, "to_ms": 1, **HEAP}
        self.assertEqual(backend.get(f"history/points?{urlencode(good)}")[0], 200)
        for name, changes in {
            "no source": {"source": None},
            "text as a number": {"run": "one"},
            "negative": {"from_ms": -1},
            "too large": {"to_ms": 2**63},
            "turned around": {"from_ms": 2},
            "no points": {"points": 0},
            "too many points": {"points": 10**6},
            "unknown show": {"show": "speed"},
        }.items():
            with self.subTest(name):
                query = {key: value for key, value in {**good, **changes}.items() if value is not None}
                status, answer = backend.get(f"history/points?{urlencode(query)}")
                self.assertEqual(status, 400)
                self.assertTrue(answer["error"])
        self.assertEqual(backend.get("history/run?run=99")[0], 404)
        self.assertEqual(backend.get("history/run")[0], 400)

    def test_a_run_that_there_is_not_is_not_a_run_without_values(self):
        backend, _ = self.start(HELLO + report(1000))
        backend.wait_for("history", lambda history: history["runs"])
        good = {"run": 1, "from_ms": 0, "to_ms": 2**62, **HEAP}
        for name, changes in {"no such value": {"id": "0x9999"}, "no value at this time": {"to_ms": 1}}.items():
            with self.subTest(name):
                status, answer = backend.get(f"history/points?{urlencode({**good, **changes})}")
                self.assertEqual((status, answer["points"]), (200, []))
        status, missing = backend.get(f"history/points?{urlencode({**good, 'run': 99})}")
        self.assertEqual((status, missing["error_reason"]["kind"]), (404, "no_such_run"))
        for other in ("run", "falls"):
            self.assertEqual(backend.get(f"history/{other}?run=99"), (404, missing))
        # A wrong parameter is told first, as before.
        self.assertEqual(backend.get(f"history/points?{urlencode({**good, 'run': 99, 'points': 0})}")[0], 400)

    def test_without_history(self):
        backend = Backend(self, self.port)
        self.accept(HELLO + report(1000))
        for name in ("history", "history/run?run=1", "history/points"):
            status, answer = backend.get(name)
            self.assertEqual(status, 404)
            self.assertIn("--no-history", answer["error"])

    def refused(self, file, *options):
        """zri serve ends with an error, and leaves every byte of the file as it was."""
        before = file.read_bytes() if file.is_file() else None
        code, out, err = run_host(self.port, "serve", "--http-port", "0", "--history", file, *options)
        self.assertEqual((code, out), (1, ""))
        self.assertRegex(err, r"^error: cannot keep the history in .*\n$")
        if before is not None:
            self.assertEqual(file.read_bytes(), before)
        return err

    def database(self, name, script):
        file = self.folder / name
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.executescript(script)
        return file

    def journal_mode(self, file):
        with contextlib.closing(sqlite3.connect(file)) as db:
            return db.execute("PRAGMA journal_mode").fetchone()[0]

    def test_file_of_another_program(self):
        text = self.folder / "notes.txt"
        text.write_text("This is not a database. " * 100)
        database = self.database("other.sqlite", "CREATE TABLE notes (text)")
        numbered = self.database("numbered.sqlite", "CREATE TABLE notes (text); PRAGMA user_version = 2")
        for file in (text, database, numbered, self.folder):
            with self.subTest(file.name):
                self.refused(file)
        for file in (database, numbered):
            self.assertEqual(self.journal_mode(file), "delete")
            self.assertEqual(list(self.folder.glob(f"{file.name}-*")), [])

    def test_file_of_another_program_with_the_same_number(self):
        other = "CREATE TABLE notes (text); PRAGMA user_version = 1;"
        scripts = {
            "no tables of zri": other,
            "no tables at all": "PRAGMA user_version = 1",
            "other columns": "CREATE TABLE runs (id); CREATE TABLE layouts (id); CREATE TABLE looks (id);"
            "PRAGMA user_version = 1",
            "over the limit": f"{other} INSERT INTO notes VALUES (zeroblob(2000000))",
        }
        for name, script in scripts.items():
            with self.subTest(name):
                file = self.database(f"{name}.sqlite", script)
                err = self.refused(file, "--history-limit", "1")
                self.assertIn("from another program", err)
                self.assertEqual(self.journal_mode(file), "delete")

    def test_database_of_another_program_that_has_not_finished_writing(self):
        """What it wrote is still in the -wal file. Closing a connection that can write would move it."""
        file = self.folder / "other.sqlite"
        with contextlib.closing(sqlite3.connect(self.folder / "open.sqlite", isolation_level=None)) as other:
            other.execute("PRAGMA journal_mode = WAL")
            other.execute("CREATE TABLE notes (text)")
            for suffix in ("", "-wal"):  # as if the program had been killed
                shutil.copy(self.folder / f"open.sqlite{suffix}", f"{file}{suffix}")
        wal = Path(f"{file}-wal").read_bytes()
        self.refused(file)
        self.assertEqual(Path(f"{file}-wal").read_bytes(), wal)

    def test_database_of_another_program_that_was_stopped_while_writing(self):
        """Only a connection that can write can undo what is half written."""
        file = self.database("other.sqlite", "CREATE TABLE notes (text)")
        subprocess.run([sys.executable, "-c", STOP_WHILE_WRITING, str(file)], check=True, timeout=30)
        journal = Path(f"{file}-journal")
        left = journal.read_bytes()
        err = self.refused(file)
        self.assertIn("stopped while it was writing to the file, and left other.sqlite-journal.", err)
        self.assertIn("with the program that made it, or give another file to --history", err)
        self.assertEqual(journal.read_bytes(), left)

    def test_history_with_an_empty_journal(self):
        backend, _ = self.start(HELLO + report(1000))
        self.runs(backend)
        backend.process.kill()
        backend.process.wait()
        Path(f"{self.file}-journal").touch()
        later = Backend(self, self.port, "--history", self.file)  # its Target does not answer
        self.assertEqual(len(later.get("history")[1]["runs"]), 1)

    def test_empty_file(self):
        self.file = self.folder / "empty.sqlite"
        self.file.touch()
        backend, _ = self.start(HELLO + report(1000))
        self.runs(backend)

    def test_two_hosts_open_one_new_file_at_once(self):
        for attempt in range(20):
            with self.subTest(attempt):
                file = self.folder / f"new{attempt}.sqlite"
                command = [sys.executable, "-c", OPEN_AND_SAVE, str(file), str(time.time() + 0.2)]
                hosts = [
                    subprocess.Popen(command, cwd=HOST_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    for _ in range(2)
                ]
                for host in hosts:
                    out, err = host.communicate(timeout=30)
                    self.assertEqual((host.returncode, out, err), (0, "", ""), err)
                with reading(file) as reader:
                    self.assertEqual(len(reader.runs()), 2)

    def test_file_that_another_host_switches_to_wal(self):
        """SQLite can say that the file is locked at any of the first statements, without waiting itself."""
        locked = {
            "PRAGMA user_version",
            "PRAGMA auto_vacuum = INCREMENTAL",
            "PRAGMA journal_mode = WAL",
            "PRAGMA synchronous = NORMAL",
        }

        class Connection(sqlite3.Connection):
            def execute(self, sql, *values):
                if sql in locked:
                    locked.remove(sql)
                    error = sqlite3.OperationalError("database is locked")
                    error.sqlite_errorcode = sqlite3.SQLITE_BUSY_RECOVERY
                    raise error
                return super().execute(sql, *values)

        file = self.folder / "new.sqlite"
        file.touch()  # the other Host has made it, and has not written yet
        with mock.patch("sqlite3.connect", partial(sqlite3.connect, factory=Connection)):
            history = History(file, 10**9)
        history._db.close()
        self.assertEqual(locked, set())
        self.assertEqual(self.journal_mode(file), "wal")


class OtherTarget(FakeTargetTest):
    """Another address for a second Host."""

    def runTest(self):
        pass

    def close(self):
        self.doCleanups()


START = datetime(2026, 1, 1, tzinfo=timezone.utc)
ORIGIN = Origin("192.0.2.1:4243", Hello("0.1.0", "board", "4.5.1", None, BUILD))


class FileTest(unittest.TestCase):
    """Long times, without waiting for them."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name, "history [with] space #1.sqlite")

    def open(self, limit=10**9):
        history = History(self.file, limit)
        self.addCleanup(history._db.close)
        history.connected(ORIGIN)
        return history

    def save(self, history, seconds, values, kind="metrics"):
        time = START + timedelta(seconds=seconds)
        history.add(kind, time, values)
        history.save(time, seconds * 1000, None if seconds == 0 else False)
        self.assertIsNone(history.error)

    def points(self, name, first, last, most, shows_change=False):
        start = round(START.timestamp() * 1000)
        with reading(self.file) as reader:
            [run] = reader.runs()
            points = reader.points(run.id, name, shows_change, start + first * 1000, start + last * 1000, most)
        return [((p.time_ms - start) // 1000, p.low, p.high, p.starts_segment) for p in points]

    def test_short_peak_stays_visible(self):
        history = self.open()
        load = Name("cpu", "0", "0", "percent")
        for second in range(1000):
            self.save(history, second, {load: 99 if second == 567 else second % 3})
        self.assertEqual(
            self.points(load, 0, 999, 4),
            [(0, 0, 2, True), (250, 0, 2, False), (500, 0, 99, False), (750, 0, 2, False)],
        )
        start = round(START.timestamp() * 1000)
        with reading(self.file) as reader:
            [point] = reader.points(history.run, load, False, start + 566_000, start + 568_000, 1)
        self.assertEqual((point.average, point.low, point.high), (34, 1, 99))
        self.assertEqual(self.points(load, 566, 568, 3), [(566, 2, 2, True), (567, 99, 99, False), (568, 1, 1, False)])

    def test_value_that_is_missing_for_a_while(self):
        history = self.open()
        one, two = Name("threads", "0x1", "one", "cpu_percent"), Name("threads", "0x2", "two", "cpu_percent")
        for second, values in enumerate(({one: 1}, {one: 2, two: 7}, {two: 8}, {one: None}, {one: 5}, {one: 6})):
            self.save(history, second, values, "threads")
        self.assertEqual(self.points(one, 0, 5, 6), [(0, 1, 1, True), (1, 2, 2, False), (4, 5, 5, True), (5, 6, 6, False)])
        self.assertEqual(self.points(two, 0, 5, 6), [(1, 7, 7, True), (2, 8, 8, False)])
        self.assertEqual(self.points(one, 0, 5, 6, shows_change=True), [(1, 1, 1, True), (5, 1, 1, True)])

    def test_reading_while_the_run_is_deleted(self):
        history = self.open()
        name = Name("stats", "0x1", "s", "v")
        self.save(history, 0, {name: 1})
        with reading(self.file) as reader:
            [run] = reader.runs()
            history._db.executescript("DELETE FROM looks; DELETE FROM layouts; DELETE FROM runs")
            self.assertEqual(reader.details(run.id).names, [name])
        with reading(self.file) as reader:
            self.assertIsNone(reader.details(run.id))

    def test_new_run_goes_on_as_soon_as_it_can_be_read(self):
        """The API reads the file while the history is saved, also right after the commit."""
        history = self.open()
        self.save(history, 0, {Name("stats", "0x1", "s", "v"): 1})
        transaction, seen = history._transaction, []

        @contextlib.contextmanager
        def read_after_commit():
            with transaction():
                yield
            with reading(self.file) as reader:
                seen.append(([run.id for run in reader.runs()], history.run))

        history.connected(ORIGIN)
        later = START + timedelta(seconds=10)
        history.add("metrics", later, {Name("stats", "0x1", "s", "v"): 2})
        with mock.patch.object(history, "_transaction", read_after_commit):
            history.save(later, 0, True)
        self.assertIsNone(history.error)
        self.assertEqual(seen, [([2, 1], 2)])

    def test_run_that_was_not_saved_does_not_go_on(self):
        """Another zri serve may give its number to a run of its own."""
        history = self.open()
        transaction = history._transaction

        @contextlib.contextmanager
        def fail_to_commit():
            with transaction():
                yield
                raise sqlite3.OperationalError("disk is full")

        history.add("metrics", START, {Name("stats", "0x1", "s", "v"): 1})
        with mock.patch.object(history, "_transaction", fail_to_commit):
            history.save(START, 0, None)
        self.assertEqual((history.error, history.run), ("disk is full", None))

    def test_large_values(self):
        history = self.open()
        name = Name("stats", "0x1", "s", "v")
        self.save(history, 0, {name: 2**64 - 1})
        history.add("metrics", START, {name: 0})
        history.save(START, 2**64 - 1, False)
        self.assertIsNone(history.error)
        self.assertEqual(self.points(name, 0, 1, 1), [(0, 0, float(2**64 - 1), True)])

    def test_order_of_the_threads_does_not_matter(self):
        """It changes with their load. Each new order would take as much space as many looks."""
        history = self.open()
        one, two = Name("threads", "0x1", "one", "cpu_percent"), Name("threads", "0x2", "two", "cpu_percent")
        self.save(history, 0, {one: 1, two: 2}, "threads")
        self.save(history, 1, {two: 4, one: 3}, "threads")
        self.assertEqual(self.points(one, 0, 1, 2), [(0, 1, 1, True), (1, 3, 3, False)])
        with reading(self.file) as reader:
            self.assertEqual(reader._db.execute("SELECT count(*) FROM layouts").fetchone(), (1,))

    def test_f10_3_limit(self):
        limit = 10**6
        names = [Name("stats", "0x1", "s", f"value{i}") for i in range(100)]
        history = self.open(limit)
        largest = 0
        for second in range(4000):
            self.save(history, second, {name: second * 1000 + i for i, name in enumerate(names)})
            largest = max(largest, self.file.stat().st_size)
        self.assertLess(largest, limit * 1.05)
        points = self.points(names[0], 0, 4000, 4001)
        self.assertEqual(points[-1][0], 3999)
        self.assertGreater(len(points), 700)
        self.assertEqual([second for second, *_ in points], list(range(points[0][0], 4000)))

        # What comes later deletes the old run as a whole.
        history.connected(ORIGIN)
        history.add("metrics", START + timedelta(days=1), {names[0]: 1})
        history.save(START + timedelta(days=1), 0, True)
        first = history.run
        with reading(self.file) as reader:
            self.assertEqual(len(reader.runs()), 2)
        for second in range(4000):
            history.add("metrics", START + timedelta(days=1, seconds=second), dict.fromkeys(names, second * 1000))
            history.save(START + timedelta(days=1, seconds=second), second, False)
        with reading(self.file) as reader:
            self.assertEqual([run.id for run in reader.runs()], [first])
            self.assertEqual(reader._db.execute("SELECT count(*) FROM layouts").fetchone(), (1,))

    def test_lower_limit_makes_the_file_smaller(self):
        history = self.open(10**9)
        names = [Name("stats", "0x1", "s", f"value{i}") for i in range(100)]
        for second in range(4000):
            self.save(history, second, dict.fromkeys(names, second * 1000))
        history._db.close()
        self.assertGreater(self.file.stat().st_size, 2 * 10**6)
        history = self.open(10**6)
        self.assertGreaterEqual(history.size, self.file.stat().st_size)
        history._db.close()
        self.assertLess(self.file.stat().st_size, 1.05 * 10**6)

    def test_waits_while_another_host_switches_a_new_file(self):
        """SQLite does not wait by itself before it switches to WAL."""
        with contextlib.closing(sqlite3.connect(self.file, isolation_level=None, check_same_thread=False)) as other:
            other.execute("PRAGMA user_version = 0")  # an empty database that is not empty as a file
            other.execute("BEGIN IMMEDIATE")
            end = threading.Timer(0.2, other.execute, ["ROLLBACK"])
            end.start()
            try:
                self.open()
            finally:
                end.join()  # before the connection that it uses is closed

    def test_file_from_a_later_version(self):
        history = self.open()
        history._db.execute("PRAGMA user_version = 99")
        history._db.close()
        with self.assertRaisesRegex(HistoryError, "another version"):
            self.open()
        # Nobody has it open any more: SQLite deletes this file at the last close.
        self.assertFalse(self.file.with_name(f"{self.file.name}-wal").exists())

    def test_uri_of_a_file(self):
        for path, uri in (
            (PurePosixPath("/home/me/a b?#%.sqlite"), "file:///home/me/a%20b%3F%23%25.sqlite"),
            (PureWindowsPath(r"C:\Users\me\history.sqlite"), "file:///C:/Users/me/history.sqlite"),
            (PureWindowsPath(r"C:\a b\?#%.sqlite"), "file:///C:/a%20b/%3F%23%25.sqlite"),
            # With the server as the host of the URI, SQLite says "invalid uri authority".
            (PureWindowsPath(r"\\server\share\history.sqlite"), "file:////server/share/history.sqlite"),
            (PureWindowsPath(r"\\server\my share\?#%.sqlite"), "file:////server/my%20share/%3F%23%25.sqlite"),
        ):
            with self.subTest(str(path)):
                self.assertEqual(_uri(path), uri)

    def test_uri_that_the_reader_opens(self):
        for path, uri in (
            (PureWindowsPath(r"C:\a b\history.sqlite"), "file:///C:/a%20b/history.sqlite"),
            (PureWindowsPath(r"\\server\share\history.sqlite"), "file:////server/share/history.sqlite"),
        ):
            with self.subTest(str(path)), mock.patch("zri.history.sqlite3.connect") as connect:
                with reading(path):
                    pass
                self.assertEqual(connect.call_args.args[0], f"{uri}?mode=ro")

    def test_default_file(self):
        self.assertTrue(default_file().is_absolute())
        self.assertEqual(default_file().parts[-2:], ("zri", "history.sqlite"))


if __name__ == "__main__":
    unittest.main()
