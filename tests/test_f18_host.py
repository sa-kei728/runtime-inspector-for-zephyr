"""F18 on the Host side, without Zephyr: the usage command, its result files, the comparison, its verdict, and its API."""

import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from host_cli import HOST_DIR, Backend, FakeTargetTest, finish, run_compare, run_host
from test_f02_host import BUILD, HELLO, elf, line
from test_f03_host import SAVED as SAVED_BOOT
from test_f03_host import SAVED_BEFORE
from test_f04_host import sample, thread
from test_f07_host import OBJECT, heap, look, metric

sys.path.insert(0, str(HOST_DIR))

from zri.result_file import ResultFileError, from_json, usage_to_json  # noqa: E402
from zri.usage import HeapsUse, HeapUse, ThreadsUse, ThreadUse, Usage  # noqa: E402

UNNAMED = 0x20000999
# What usage --save writes for messages().
SAVED = {
    "format": 2,
    "time": "2026-12-25T10:00:00+00:00",
    "fw": "0.1.0",
    "board": "qemu_cortex_m3",
    "zephyr": "4.5.1",
    "start_ms": 5000,
    "end_ms": 15000,
    "threads": {
        "cycles": 10000,
        "lost": 0,
        "items": [
            {"name": "idle", "cycles": 8000, "stack": 320, "used": 152},
            {"name": "work", "cycles": 1500, "stack": 1000, "used": 400},
            {"name": "helper", "cycles": 500, "stack": 1000, "used": None},
        ],
    },
    "heaps": {"full": False, "items": [{"name": "demo_heap", "most_used": 1000, "size": 4000}]},
}


def beat(uptime_ms):
    return line({"type": "beat", "seq": 1, "uptime_ms": uptime_ms})


def reports(cycles, idle, work, helper, used=400, most_used=1000):
    """Return the threads and the metrics that follow a beat."""
    threads = sample(
        cycles,
        thread("idle", idle, id=1, stack=320, used=152),
        thread("work", work, id=2, used=used),
        thread(None, helper, id=UNNAMED, used=None),
    )
    return threads + look(heap(0x1000, free=3900, allocated=100, max=most_used), metric("slab", 0x2000, free=1))


def messages():
    """Return what a Target sends that has been up for 3 s. It uses more CPU before and after the measurement."""
    return b"".join(
        [
            HELLO, reports(0, 0, 0, 0),
            beat(3000), reports(1000, 0, 1000, 0),
            beat(5000), reports(20000, 9000, 11000, 0),
            beat(14900), reports(25000, 12000, 12000, 500, used=300),
            beat(15000), reports(30000, 17000, 12500, 500),
            beat(16000), reports(90000, 17000, 72500, 500, used=900, most_used=4000),
        ]
    )  # fmt: skip


class ResultTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)


class UsageCommandTest(FakeTargetTest, ResultTest):
    def setUp(self):
        FakeTargetTest.setUp(self)
        ResultTest.setUp(self)
        self.elf = self.directory / "zephyr.elf"
        self.elf.write_bytes(elf(("demo_heap", 0x1000, OBJECT, 1), ("helper", UNNAMED, OBJECT, 1)))
        self.result = self.directory / "usage.json"

    def usage(self, data, *options, leave=False):
        host, client = self.serve(data, "usage", *options)
        if leave:
            client.close()
        return finish(host)

    def save(self, data, *options, **more):
        return self.usage(data, "--elf", self.elf, "--save", self.result, *options, **more)

    def test_f18_1_file_has_what_was_used_in_the_time(self):
        code, _, err = self.save(messages(), "--from", "5", "--seconds", "10")
        self.assertEqual((code, err), (0, ""))
        saved = json.loads(self.result.read_text(encoding="utf-8"))
        self.assertEqual(saved, {**SAVED, "time": saved["time"]})

    def test_output(self):
        code, out, err = self.usage(messages(), "--from", "5", "--elf", self.elf)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            out,
            """\
firmware 0.1.0 on qemu_cortex_m3
measuring for 10 s, from 5 s after the boot
Measured for 10.0 s, from 5.0 s after the boot

    CPU   STACK MOST USED  STACK SIZE  THREAD
  80.0%       152 (47.5%)         320  idle
  15.0%       400 (40.0%)        1000  work
   5.0%    not measurable        1000  helper
  20.0%                                (all but idle)

  HEAP MOST USED            SIZE  NAME
    1000 (25.0%)            4000  demo_heap
""",
        )

    def test_without_from_it_begins_at_once(self):
        code, out, err = self.usage(messages(), "--seconds", "2")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Measured for 2.0 s, from 3.0 s after the boot\n", out)
        self.assertIn("0x20000999", out)  # no name without --elf

    def test_f18_8_from_a_time_that_is_over(self):
        result = self.save(messages(), "--from", "2.9")
        self.assert_reports_error(result)
        self.assertIn("up for 3.0 s", result[2])
        self.assertFalse(self.result.exists())

    def test_f18_8_from_the_first_look(self):
        code, out, _ = self.usage(messages(), "--from", "3", "--seconds", "2")
        self.assertEqual(code, 0)
        self.assertIn("Measured for 2.0 s, from 3.0 s after the boot\n", out)

    def test_a_kind_that_the_firmware_does_not_report(self):
        threads, heaps = sample(1000, thread("idle", 500)), look(heap())
        for name, report, missing, setting in (
            ("no metrics", threads, "heap", "CONFIG_ZRI_METRICS=y"),
            ("no heaps", threads + look(sources=["cpu"]), "heap", "CONFIG_SYS_HEAP_RUNTIME_STATS=y"),
            ("no threads", heaps, "threads", "CONFIG_ZRI_THREADS=y"),
        ):
            with self.subTest(name):
                code, out, err = self.usage(HELLO + report + beat(1000) + report + beat(2000) + report, "--seconds", "1")
                self.assertEqual((code, err), (0, ""))
                self.assertRegex(out, rf"\nNot collected: {missing}\. .*{setting}")

    def test_a_firmware_that_reports_neither(self):
        for name, report in {"nothing": b"", "other metrics": look(sources=["stats"])}.items():
            with self.subTest(name):
                result = self.save(HELLO + report + beat(1000) + report)
                self.assert_reports_error(result)
                self.assertIn("CONFIG_ZRI_THREADS=y", result[2])
                self.assertFalse(self.result.exists())

    def test_notes_about_what_was_not_recorded(self):
        report = sample(1000, thread("work", 500), lost=3) + look(heap(), heaps_full=True)
        code, out, _ = self.usage(HELLO + report + beat(1000) + report + beat(2000) + report, "--seconds", "1")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"\n +-  +\(all but idle\)\n")  # the idle thread may be one of the three
        self.assertIn("3 more threads", out)
        self.assertIn("CONFIG_SYS_HEAP_ARRAY_SIZE", out)

    def test_failure_leaves_no_file(self):
        restart = messages()[: messages().index(beat(15000))]
        self.assert_reports_error(self.save(restart, "--from", "5", leave=True))
        self.assertFalse(self.result.exists())

    def test_existing_file_stays_as_it_is(self):
        self.result.write_bytes(b"precious")
        self.server.close()  # found before there is a connection
        result = run_host(self.port, "usage", "--elf", self.elf, "--save", self.result)
        self.assert_reports_error(result)
        self.assertIn("usage.json already exists", result[2])
        self.assertEqual(self.result.read_bytes(), b"precious")

    def test_elf_file_of_another_build_is_not_saved(self):
        other = messages().replace(BUILD.encode(), b"0" * 40)
        self.assert_reports_error(self.save(other, "--from", "5"))
        self.assertFalse(self.result.exists())

    def test_wrong_usage(self):
        self.server.close()
        for options in (("--save", self.result), ("--seconds", "0"), ("--from", "-1"), ("--seconds", "nan")):
            with self.subTest(options):
                self.assertEqual(run_host(self.port, "usage", *options)[0], 2)


class OlderUsageTest(ResultTest):
    def test_f18_10_result_of_an_older_version(self):
        file = SAVED_BEFORE / "usage-v0.6.0.json"  # written by zri usage --save of v0.6.0
        before = file.read_bytes()
        expected = Usage(
            time=datetime(2026, 12, 31, 2, 23, 13, tzinfo=timezone.utc),
            fw="0.1.0",
            board="qemu_cortex_m3",
            zephyr="4.5.1",
            start_ms=5000,
            end_ms=15000,
            threads=ThreadsUse(
                cycles=10000,
                lost=0,
                items=(
                    ThreadUse("idle", cycles=8000, stack=320, used=152),
                    ThreadUse("work", cycles=1500, stack=1000, used=400),
                    ThreadUse("helper", cycles=500, stack=1000, used=None),
                ),
            ),
            heaps=HeapsUse(full=False, items=(HeapUse("demo_heap", most_used=1000, size=4000),)),
        )
        self.assertEqual(from_json(before), expected)
        now = self.directory / "now.json"
        now.write_text(json.dumps(SAVED), encoding="utf-8")  # what usage --save writes now
        code, out, err = run_compare(file, now)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nothing uses more", out)
        self.assertEqual(file.read_bytes(), before)


class UsageFormatTest(unittest.TestCase):
    def test_f18_1_reading_gives_the_same_usage(self):
        for changes in ({}, {"threads": None}, {"heaps": None}):
            with self.subTest(changes):
                saved = {**SAVED, **changes}
                usage = from_json(json.dumps(saved).encode())
                self.assertEqual(json.loads(usage_to_json(usage)), saved)
                self.assertEqual(from_json(usage_to_json(usage).encode()), usage)

    def assert_rejected(self, saved):
        with self.assertRaises(ResultFileError):
            from_json(json.dumps(saved).encode())

    def test_wrong_values(self):
        for changes in (
            {"format": 3}, {"format": 1}, {"time": "today"}, {"fw": None}, {"start_ms": -1}, {"end_ms": 4999},
            {"threads": []}, {"heaps": 1}, {"threads": {}}, {"heaps": {}},
        ):  # fmt: skip
            with self.subTest(changes):
                self.assert_rejected({**SAVED, **changes})
        for kind, wrong in (
            ("threads", {"name": None}), ("threads", {"cycles": -1}), ("threads", {"stack": 0}),
            ("threads", {"used": 321}), ("heaps", {"name": 1}), ("heaps", {"most_used": 1.5}), ("heaps", {"size": "1"}),
        ):  # fmt: skip
            with self.subTest(kind, wrong=wrong):
                item = {**SAVED[kind]["items"][0], **wrong}
                self.assert_rejected({**SAVED, kind: {**SAVED[kind], "items": [item]}})

    def test_missing_keys(self):
        for key in SAVED:
            with self.subTest(key):
                self.assert_rejected({k: v for k, v in SAVED.items() if k != key})


def threads(cycles=10000, lost=0, **uses):
    """Return the threads of a result. Each use is (cycles, most used bytes of 1000)."""
    items = [{"name": name, "cycles": ran, "stack": 1000, "used": used} for name, (ran, used) in uses.items()]
    return {"cycles": cycles, "lost": lost, "items": items}


def heaps(full=False, **most_used):
    items = [{"name": name, "most_used": used, "size": 4000} for name, used in most_used.items()]
    return {"full": full, "items": items}


ROW = re.compile(r"^ *(\S+|not measurable)  +(\S+|not measurable)  +([+-][\d.]+)?  +(\S.*?)(  MORE|  cannot be compared)?$")


class CompareUsageTest(ResultTest):
    def compare(self, old, new, *options):
        """Compare two results, given as changes of SAVED. Return the exit code, the rows, stdout, and stderr."""
        paths = [self.directory / "old.json", self.directory / "new.json"]
        for path, changes in zip(paths, (old, new)):
            path.write_text(json.dumps({**SAVED, **changes}), encoding="utf-8")
        code, out, err = run_compare(*paths, *options)
        self.assertNotIn("Traceback", err)
        tables = re.split(r"^ +OLD +NEW +DIFFERENCE  (\w+).*\n", out, flags=re.MULTILINE)
        rows = {}
        for title, table in zip(tables[1::2], tables[2::2]):
            for row in table.partition("\n\n")[0].splitlines():
                if found := ROW.match(row):
                    before, after, difference, name, note = found.groups()
                    rows[title, name] = before, after, difference, (note or "").strip()
        return code, rows, out, err

    def test_f18_2_what_grew_comes_first(self):
        old = {"threads": threads(idle=(8000, 100), a=(1000, 400), b=(1000, 400)), "heaps": heaps(x=1000, y=1000)}
        new = {"threads": threads(idle=(6000, 100), a=(1200, 450), b=(2800, 700)), "heaps": heaps(x=900, y=3000)}
        code, rows, out, err = self.compare(old, new)
        self.assertEqual((code, err), (3, ""))
        self.assertEqual(
            list(rows.items()),
            [
                (("CPU", "(all but idle)"), ("20.0%", "40.0%", "+20.0", "MORE")),
                (("CPU", "b"), ("10.0%", "28.0%", "+18.0", "MORE")),
                (("CPU", "a"), ("10.0%", "12.0%", "+2.0", "MORE")),
                (("CPU", "idle"), ("80.0%", "60.0%", "-20.0", "")),
                (("STACK", "b"), ("400", "700", "+300", "MORE")),
                (("STACK", "a"), ("400", "450", "+50", "")),
                (("HEAP", "y"), ("1000", "3000", "+2000", "MORE")),
                (("HEAP", "x"), ("1000", "900", "-100", "")),
            ],
        )
        self.assertRegex(out, r"\nUSES MORE than allowed .*: CPU of \(all but idle\), CPU of b, CPU of a, stack of b, y\n$")

    def test_f18_3_each_limit(self):
        def result(cpu=1000, stack=2000, heap=2000):
            return {
                "threads": threads(100000, idle=(90000, 100), work=(cpu, 500), other=(10000 - cpu, 500))
                | {"items": [
                    {"name": "idle", "cycles": 90000, "stack": 1000, "used": 100},
                    {"name": "work", "cycles": cpu, "stack": 8000, "used": stack},
                    {"name": "other", "cycles": 10000 - cpu, "stack": 1000, "used": 100},
                ]},
                "heaps": heaps(x=heap),
            }  # fmt: skip

        for name, new, options, expected in (
            ("the same", {}, (), 0),
            ("CPU at the limit", {"cpu": 2000}, (), 0),
            ("CPU over the limit", {"cpu": 2001}, (), 3),
            ("CPU with a higher limit", {"cpu": 2001}, ("--limit-cpu", "1.5"), 0),
            ("stack at the percentage", {"stack": 2200}, (), 0),
            ("stack over both limits", {"stack": 2201}, (), 3),
            ("stack over the percentage only", {"stack": 2201}, ("--limit-bytes", "201"), 0),
            ("stack over the bytes only", {"stack": 2201}, ("--limit-percent", "11"), 0),
            ("heap at the percentage", {"heap": 2200}, (), 0),
            ("heap over both limits", {"heap": 2201}, (), 3),
            ("less of everything", {"cpu": 100, "stack": 100, "heap": 100}, ("--limit-cpu", "100"), 0),
        ):
            with self.subTest(name):
                code, _, out, _ = self.compare(result(), result(**new), *options)
                self.assertEqual(code, expected, out)
                self.assertIn("Nothing uses more" if expected == 0 else "USES MORE", out)

    def test_f18_3_small_growth_from_little_is_allowed(self):
        old, new = ({"heaps": heaps(x=used)} for used in (0, 128))
        self.assertEqual(self.compare(old, new)[0], 0)
        self.assertEqual(self.compare(old, {"heaps": heaps(x=129)})[0], 3)

    def test_idle_time_is_not_worse(self):
        old = {"threads": threads(idle=(2000, 100), work=(8000, 100))}
        new = {"threads": threads(idle=(8000, 100), work=(2000, 100))}
        self.assertEqual(self.compare(old, new)[0], 0)

    def test_a_new_thread_counts_only_through_the_load(self):
        old = {"threads": threads(idle=(9000, 100), work=(1000, 100))}
        for name, idle, expected in (("small", 8950, 0), ("large", 5000, 3)):
            with self.subTest(name):
                new = {"threads": threads(idle=(idle, 100), extra=(9000 - idle, 900), work=(1000, 100))}
                code, _, out, _ = self.compare(old, new)
                self.assertEqual(code, expected)
                self.assertIn("\nAdded:\n  thread extra\n", out)
                self.assertIn("\nRemoved:\n  thread extra\n", self.compare(new, old)[2])

    def test_threads_with_the_same_name_keep_their_order(self):
        def twins(first, second):
            both = threads(idle=(5000, 100))
            for used in (first, second):
                both["items"].append({"name": "twin", "cycles": 0, "stack": 1000, "used": used})
            return {"threads": both}

        self.assertEqual(self.compare(twins(100, 800), twins(100, 800))[0], 0)
        self.assertEqual(self.compare(twins(100, 400), twins(100, 800))[0], 3)

    def test_what_is_not_measurable_is_not_judged(self):
        old = {"threads": threads(idle=(5000, 100), work=(1000, None)), "heaps": heaps(x=None)}
        new = {"threads": threads(idle=(5000, 100), work=(1000, 900)), "heaps": heaps(x=3000)}
        code, rows, _, _ = self.compare(old, new)
        self.assertEqual(code, 0)
        self.assertEqual(rows["STACK", "work"], ("not measurable", "900", None, "cannot be compared"))
        self.assertEqual(rows["HEAP", "x"], ("not measurable", "3000", None, "cannot be compared"))

    def test_another_size_of_a_stack_is_shown(self):
        new = json.loads(json.dumps(SAVED))
        new["threads"]["items"][1]["stack"] = 600
        new["heaps"]["items"][0]["size"] = 3900  # allocations need room of their own
        code, _, out, _ = self.compare({}, new)
        self.assertEqual(code, 0)
        self.assertIn("\nStack size changed:\n  work: 1000 -> 600\n\nNothing", out)

    def test_f18_5_other_conditions_give_a_warning(self):
        for name, new, expected in (
            ("board", {"board": "frdm_mcxn947"}, "qemu_cortex_m3 and frdm_mcxn947"),
            ("time", {"end_ms": 25000}, "10.0 s, from 5.0 s after the boot, but NEW for 20.0 s"),
            ("start", {"start_ms": 7000, "end_ms": 17000}, "but NEW for 10.0 s, from 7.0 s after the boot"),
            ("lost threads", {"threads": {**SAVED["threads"], "lost": 2}}, "NEW lacks threads: 2"),
            ("more heaps", {"heaps": {**SAVED["heaps"], "full": True}}, "NEW may lack heaps"),
        ):
            with self.subTest(name):
                code, _, _, err = self.compare({}, new)
                self.assertEqual(code, 0)
                self.assertRegex(err, rf"^warning: .*{re.escape(expected)}.*\n$")

    def test_f18_5_a_beat_later_is_no_other_condition(self):
        for changes in ({"start_ms": 6000, "end_ms": 16000}, {"end_ms": 16000}):
            with self.subTest(changes):
                self.assertEqual(self.compare({}, changes)[3], "")

    def test_f18_6_a_kind_that_is_gone_is_an_error(self):
        for kind in ("threads", "heaps"):
            with self.subTest(kind):
                code, _, out, err = self.compare({}, {kind: None})
                self.assertEqual(code, 1)
                self.assertIn(f"has no {kind}", err)
                self.assertNotIn("Nothing uses more", out)
                self.assertEqual(self.compare({kind: None}, {})[0], 0)  # there was nothing to watch

    def test_f18_7_results_of_two_kinds(self):
        boot, usage = self.directory / "boot.json", self.directory / "usage.json"
        boot.write_text(json.dumps(SAVED_BOOT), encoding="utf-8")
        usage.write_text(json.dumps(SAVED), encoding="utf-8")
        self.assertEqual(run_compare(boot, boot)[0], 0)
        self.assertEqual(run_compare(usage, usage)[0], 0)
        for old, new in ((boot, usage), (usage, boot)):
            with self.subTest(old.name):
                code, out, err = run_compare(old, new)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("boot --save", err)
                self.assertIn("usage --save", err)


class CompareUsageApiTest(CompareUsageTest):
    """Asks zri serve what the class above asks zri compare."""

    def setUp(self):
        super().setUp()
        self.backend = Backend(self, 1, target=None)

    def compare(self, old, new, *options):
        """Ask both, and check that the backend says the same. Return the answer of zri compare."""
        code, rows, out, err = super().compare(old, new, *options)
        limits = {name[2:].replace("-", "_"): float(value) for name, value in zip(options[::2], options[1::2])}
        request = {"old": {**SAVED, **old}, "new": {**SAVED, **new}, **limits}
        status, answer = self.backend.post("compare-usage", request)
        self.assertEqual(status, 200, answer)
        self.assertEqual(1 if answer["lacking"] else 3 if answer["worse"] else 0, code)
        titles = {"CPU": answer["cpu"], "STACK": answer["stacks"], "HEAP": answer["heaps"]}
        worse = {(title, change["name"]) for title, changes in titles.items() for change in changes if change["worse"]}
        self.assertEqual(worse, {key for key, row in rows.items() if row[3] == "MORE"})
        self.assertEqual(answer["warnings"], [line.removeprefix("warning: ") for line in err.splitlines()
                                              if line.startswith("warning: ")])  # fmt: skip
        return code, rows, out, err

    def test_f18_9_answer(self):
        new = {
            "fw": "0.2.0",
            "end_ms": 15500,
            "threads": threads(idle=(8000, 152), work=(2000, 700)),
            "heaps": heaps(demo_heap=1100),
        }
        status, answer = self.backend.post("compare-usage", {"old": SAVED, "new": {**SAVED, **new}})
        self.assertEqual(status, 200)
        self.assertEqual((answer["old"]["fw"], answer["new"]["fw"]), ("0.1.0", "0.2.0"))
        self.assertEqual((answer["new"]["start_ms"], answer["new"]["end_ms"]), (5000, 15500))
        self.assertEqual(
            [answer[key] for key in ("cpu", "stacks", "heaps", "stack_sizes", "added", "removed", "worse", "lacking")],
            [
                [
                    {"name": "work", "old": 15, "new": 20, "increase": 5, "worse": True},
                    {"name": "(all but idle)", "old": 20, "new": 20, "increase": 0, "worse": False},
                    {"name": "idle", "old": 80, "new": 80, "increase": 0, "worse": False},
                ],
                [
                    {"name": "work", "old": 400, "new": 700, "increase": 300, "worse": True},
                    {"name": "idle", "old": 152, "new": 152, "increase": 0, "worse": False},
                ],
                [{"name": "demo_heap", "old": 1000, "new": 1100, "increase": 100, "worse": False}],
                [{"name": "idle", "old": 320, "new": 1000, "increase": 680, "worse": False}],
                [],
                ["thread helper"],
                True,
                [],
            ],
        )

    def test_wrong_requests(self):
        for name, path, request, reason in (
            ("one result", "compare-usage", {"old": SAVED}, "new: "),
            ("a boot", "compare-usage", {"old": SAVED, "new": SAVED_BOOT}, "new: this is not a result of zri usage"),
            ("usage as a boot", "compare", {"old": SAVED, "new": SAVED}, "old: this is not a result of zri boot"),
            ("negative limit", "compare-usage", {"old": SAVED, "new": SAVED, "limit_bytes": -1}, "limit_bytes"),
            ("text as limit", "compare-usage", {"old": SAVED, "new": SAVED, "limit_cpu": "1"}, "limit_cpu"),
        ):
            with self.subTest(name):
                status, answer = self.backend.post(path, request)
                self.assertEqual(status, 400)
                self.assertTrue(answer["error"].startswith(reason), answer["error"])


if __name__ == "__main__":
    unittest.main()
