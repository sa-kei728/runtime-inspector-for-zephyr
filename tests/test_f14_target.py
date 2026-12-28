"""F14-1 to F14-5 with the demos of target/samples, built as docs/demos.md says, in QEMU."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

from host_cli import (
    Backend,
    finish,
    run_compare,
    run_host,
    shown_changes,
    shown_intervals,
    shown_metrics,
    shown_threads,
    start_host,
    start_zri,
)
from zephyr_target import WORKSPACE, build, in_one_of, needs_zephyr, reserved_port, start_in_qemu

MODULE = Path(__file__).resolve().parent.parent / "target"
SAMPLES = MODULE / "samples"

LIGHT, NORMAL, HEAVY = 0, 1, 2
ONE_ROUND = 50  # looks, one in a second. The demo needs 45 s for its three phases.
LEAK_LOOKS = 45
LATE_LOOKS = 5
TRACE_MS = 300  # In this time, save_thread has work three times. A second does not fit into the buffer.
TRIES = 10  # measurements, until one shows the times without a delay from the computer
BOOTS = 8  # With 3, a step that only varies, such as net_init, came out as slower each time (D-142).
# As in the demo, but it is over sooner.
SMALL = "-DCONFIG_LEAK_HEAP_SIZE=3072", "-DCONFIG_LEAK_SECONDS_PER_LEVEL=1"


def watch(port, elf, count):
    """Return the metrics of a running firmware, looked at once a second, count times."""
    watching = start_host(port, "metrics", "--count", str(count), "--elf", elf)
    out, err = watching.communicate(timeout=count * 2 + 10)
    if watching.returncode != 0:
        raise AssertionError(f"{elf}: {err}")
    return shown_metrics(out)


def missed(looks):
    """Return how many periods of control_thread were missed in each second, and in a usual one."""
    changes = [look.stats["motor: missed"].change for look in looks[1:]]
    return changes, sorted(changes)[len(changes) // 2]


@needs_zephyr
class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        demos = {
            "pipeline": ("pipeline",),
            "leak": ("leak", *SMALL),
            "leak_fixed": ("leak", *SMALL, "-DCONFIG_LEAK_FIXED=y"),
            "late": ("late",),
            "late_fixed": ("late", "-DCONFIG_LATE_FIXED=y"),
            "slow_boot": ("slow_boot",),
            "slow_boot_all": ("slow_boot", "-DCONFIG_SLOW_BOOT_CHECK_ALL=y"),
        }
        counts = {
            "pipeline": ONE_ROUND,
            "leak": LEAK_LOOKS,
            "leak_fixed": LEAK_LOOKS,
            "late": LATE_LOOKS,
            "late_fixed": LATE_LOOKS,
        }
        with ThreadPoolExecutor() as pool:
            with ExitStack() as reserved:
                cls.ports = {name: reserved.enter_context(reserved_port()) for name in demos}

                def start_build(name, sample, *options):
                    return pool.submit(
                        build, "qemu_x86", SAMPLES / sample, Path(tmp.name, name), f"-DEXTRA_ZEPHYR_MODULES={MODULE}",
                        f'-DCONFIG_NET_QEMU_USER_EXTRA_ARGS="hostfwd=tcp:127.0.0.1:{cls.ports[name]}-:4243"',
                        *options, snippets=("zri",),
                    )  # fmt: skip

                builds = {name: start_build(name, *demo) for name, demo in demos.items()}
                elfs = {name: found.result() for name, found in builds.items()}
            cls.elfs = elfs

            def look(name):
                """Watch from the start of the firmware."""
                start_in_qemu(cls, elfs[name].parent.parent, cls.ports[name])
                return watch(cls.ports[name], elfs[name], counts[name])

            def save_boots(name):
                """Start the firmware several times, and return the saved boots. The last one goes on."""
                files = [Path(tmp.name, f"{name}_{i}.json") for i in range(BOOTS)]
                stop = None
                for file in files:
                    if stop:
                        stop()
                    stop = start_in_qemu(cls, elfs[name].parent.parent, cls.ports[name])
                    code, _, err = run_host(cls.ports[name], "boot", "--elf", elfs[name], "--save", file)
                    if code != 0:
                        raise AssertionError(f"{name}: {err}")
                return files

            # All demos at the same time.
            looks = {name: pool.submit(look, name) for name in counts}
            boots = {name: pool.submit(save_boots, name) for name in demos.keys() - counts.keys()}
            cls.looks = {name: found.result() for name, found in looks.items()}
            cls.boots = {name: found.result() for name, found in boots.items()}

    def threads(self, name):
        code, out, err = run_host(self.ports[name], "threads", "--count", "1")
        self.assertEqual((code, err), (0, ""))
        return {row.name: row for row in shown_threads(out)[0]}

    def test_f14_1_pipeline_changes_within_a_minute(self):
        looks = self.looks["pipeline"]
        phases = [look.stats["pipeline: phase"].value for look in looks]
        order = [phase for before, phase in zip([None, *phases], phases) if phase != before]
        self.assertIn(order, ([LIGHT, NORMAL, HEAVY], [LIGHT, NORMAL, HEAVY, LIGHT]))

        found = {}
        for before, look, after in zip(looks, looks[1:], looks[2:]):  # not while the phase changes
            numbers = {each.stats["pipeline: phase"].value for each in (before, look, after)}
            if len(numbers) == 1:
                found.setdefault(numbers.pop(), []).append(look)
        self.assertEqual(set(found), {LIGHT, NORMAL, HEAVY})

        def middle(phase, value):
            values = sorted(value(look) for look in found[phase])
            return values[len(values) // 2]

        for name, value, factor in (
            ("CPU", lambda look: look.cpu["0"], 1),  # on a busy computer, the steps get smaller (D-057)
            ("heap", lambda look: look.heap["results_heap"].used, 2),
            ("slab", lambda look: look.slab["samples_slab"].used, 2),
            ("counter", lambda look: look.stats["pipeline: sent_bytes"].change, 2),
        ):
            with self.subTest(name):
                light, normal, heavy = (middle(phase, value) for phase in (LIGHT, NORMAL, HEAVY))
                self.assertGreater(normal, light * factor)
                self.assertGreater(heavy, normal * factor)

    def test_f14_2_leak_uses_up_its_memory_and_goes_on(self):
        looks = self.looks["leak"]
        used = [look.heap["messages_heap"].percent for look in looks]
        self.assertEqual(used, sorted(used))
        self.assertLess(used[0], 50)
        self.assertGreater(used[-1], 95)
        for look in looks[-3:]:
            self.assertGreater(look.stats["messages: no_memory"].change, 0)

        self.assertTrue(self.threads("leak")["reader_thread"].stack_low)

    def test_f14_2_leak_without_the_mistakes(self):
        looks = self.looks["leak_fixed"]
        self.assertEqual({look.heap["messages_heap"].used for look in looks}, {0})
        self.assertEqual(looks[-1].stats["messages: no_memory"].value, 0)
        self.assertGreater(looks[-1].stats["messages: too_deep"].change, 0)
        self.assertFalse(self.threads("leak_fixed")["reader_thread"].stack_low)

    def intervals(self, name):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, "trace")
            zephyr = "--zephyr", WORKSPACE / "zephyr"
            code, _, err = run_host(self.ports[name], "trace", "--save", folder, "--ms", str(TRACE_MS), *zephyr)
            self.assertEqual((code, err), (0, ""))
            code, out, err = finish(start_zri("intervals", folder, "control_thread", *zephyr))
            self.assertEqual((code, err), (0, ""))
            return shown_intervals(out)

    def test_f14_3_late_and_what_it_waited_for(self):
        changes, usual = missed(self.looks["late"])
        self.assertGreaterEqual(usual, 8, changes)  # 10, unless the computer is busy

        def check(shown):
            self.assertGreater(shown.longest, 24, shown)
            self.assertGreater(shown.waited, 14, shown)
            self.assertGreater(shown.ran.get("save_thread", 0), 14, shown)

        in_one_of(TRIES, lambda: self.intervals("late"), check)

    def test_f14_3_late_without_the_mistake(self):
        looks = [self.looks["late_fixed"]]  # the first one, then new ones

        def watch_again():
            return looks.pop() if looks else watch(self.ports["late_fixed"], self.elfs["late_fixed"], LATE_LOOKS)

        def check_missed(looks):
            changes, usual = missed(looks)
            self.assertEqual(usual, 0, changes)

        # With the mistake, periods are missed in every second. A busy computer misses some now and then.
        in_one_of(TRIES, watch_again, check_missed)

        def check(shown):
            self.assertAlmostEqual(shown.average, 10, delta=1, msg=str(shown))
            # Not the longest interval: a busy computer gives QEMU its time late, but not the thread its CPU.
            self.assertLess(shown.waited, 1, shown)

        in_one_of(TRIES, lambda: self.intervals("late_fixed"), check)

    def test_f14_4_slow_boot_names_the_slower_step(self):
        slower = []
        for old, new in zip(self.boots["slow_boot"], self.boots["slow_boot_all"]):
            code, out, err = run_compare(old, new)
            self.assertEqual((code, err), (3, ""))
            slower.append({change.name for change in shown_changes(out) if change.slower} - {"main()"})
        # On a busy computer, any step can be slow once, but not each time.
        self.assertEqual(set.intersection(*slower), {"check_storage"}, slower)

    def test_f14_5_dashboard_knows_that_it_is_a_simulator(self):
        for name in ("pipeline", "leak", "late", "slow_boot"):
            with self.subTest(name):
                backend = Backend(self, self.ports[name])
                target = backend.wait_for("target", lambda target: target["uptime_ms"] is not None)
                self.assertEqual(target["firmware"]["board"], "qemu_x86")
                backend.process.kill()  # The firmware talks to one Host at a time.


if __name__ == "__main__":
    unittest.main()
