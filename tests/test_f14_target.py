"""F14-1, F14-2, and F14-5 with the demos of target/samples, built as docs/demos.md says, in QEMU."""

import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

from host_cli import Backend, run_host, shown_metrics, shown_threads, start_host
from zephyr_target import build, needs_zephyr, reserved_port, start_in_qemu

MODULE = Path(__file__).resolve().parent.parent / "target"
SAMPLES = MODULE / "samples"

LIGHT, NORMAL, HEAVY = 0, 1, 2
ONE_ROUND = 50  # looks, one in a second. The demo needs 45 s for its three phases.
LEAK_LOOKS = 45
# As in the demo, but it is over sooner.
SMALL = "-DCONFIG_LEAK_HEAP_SIZE=3072", "-DCONFIG_LEAK_SECONDS_PER_LEVEL=1"


@needs_zephyr
class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        demos = {
            "pipeline": ("pipeline",),
            "leak": ("leak", *SMALL),
            "fixed": ("leak", *SMALL, "-DCONFIG_LEAK_FIXED=y"),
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

            def look(name):
                """Watch from the start of the firmware, all demos at the same time."""
                start_in_qemu(cls, elfs[name].parent.parent, cls.ports[name])
                count = ONE_ROUND if name == "pipeline" else LEAK_LOOKS
                watching = start_host(cls.ports[name], "metrics", "--count", str(count), "--elf", elfs[name])
                out, err = watching.communicate(timeout=count * 2)
                if watching.returncode != 0:
                    raise AssertionError(f"{name}: {err}")
                return shown_metrics(out)

            cls.looks = dict(zip(demos, pool.map(look, demos)))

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
            ("CPU", lambda look: look.cpu["0"], 1.4),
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
        looks = self.looks["fixed"]
        self.assertEqual({look.heap["messages_heap"].used for look in looks}, {0})
        self.assertEqual(looks[-1].stats["messages: no_memory"].value, 0)
        self.assertGreater(looks[-1].stats["messages: too_deep"].change, 0)
        self.assertFalse(self.threads("fixed")["reader_thread"].stack_low)

    def test_f14_5_dashboard_knows_that_it_is_a_simulator(self):
        for name in ("pipeline", "leak"):
            with self.subTest(name):
                backend = Backend(self, self.ports[name])
                target = backend.wait_for("target", lambda target: target["uptime_ms"] is not None)
                self.assertEqual(target["firmware"]["board"], "qemu_x86")
                backend.process.kill()  # The firmware talks to one Host at a time.


if __name__ == "__main__":
    unittest.main()
