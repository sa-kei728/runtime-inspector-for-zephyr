"""F19-1 to F19-3 with the demos of target/samples in QEMU, built as docs/demos.md says."""

import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from host_cli import Backend
from zephyr_target import build, needs_zephyr, reserved_port, start_in_qemu

MODULE = Path(__file__).resolve().parent.parent / "target"
DEMOS = {
    "leak": ("leak",),
    "leak_fixed": ("leak", "-DCONFIG_LEAK_FIXED=y"),
    "pipeline": ("pipeline",),
    "late": ("late",),
}
NAME = "messages_heap"
SECONDS = 210  # The demo leak uses up its heap in about 185 s, and the first warning takes 100 s.
USED_UP = 100  # bytes that are free. No message fits in there.


@needs_zephyr
class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with ThreadPoolExecutor() as pool:
            with ExitStack() as reserved:
                ports = {name: reserved.enter_context(reserved_port()) for name in DEMOS}
                builds = {
                    name: pool.submit(
                        build, "qemu_x86", MODULE / "samples" / sample, Path(tmp.name, name),
                        f"-DEXTRA_ZEPHYR_MODULES={MODULE}",
                        f'-DCONFIG_NET_QEMU_USER_EXTRA_ARGS="hostfwd=tcp:127.0.0.1:{ports[name]}-:4243"',
                        *options, snippets=("zri",),
                    )
                    for name, (sample, *options) in DEMOS.items()
                }  # fmt: skip
                elfs = {name: found.result() for name, found in builds.items()}

            cleanups = SimpleNamespace(addCleanup=cls.addClassCleanup)

            def watch(name):
                """Return the heaps and slabs of each second from the start of the firmware, by their names."""
                start_in_qemu(cls, elfs[name].parent.parent, ports[name])
                backend = Backend(cleanups, ports[name], "--elf", elfs[name])
                backend.wait_for("metrics", lambda metrics: metrics["sources"]["heap"]["items"])
                looks = {}
                end = time.monotonic() + SECONDS
                while time.monotonic() < end:
                    status, metrics = backend.get("metrics")
                    if status != 200:
                        raise AssertionError(f"{name}: {metrics}")
                    items = [item for source in ("heap", "slab") for item in metrics["sources"][source]["items"]]
                    looks[datetime.fromisoformat(metrics["updated"])] = {item["name"]: item for item in items}
                    time.sleep(0.5)
                backend.process.kill()
                return looks

            # All demos at the same time.
            watched = {name: pool.submit(watch, name) for name in DEMOS}
            cls.looks = {name: found.result() for name, found in watched.items()}

    def leak(self):
        """Return the time of the first warning, its values, and the time when the heap is used up."""
        looks = self.looks["leak"]
        warned = next((moment for moment, look in looks.items() if look[NAME]["falling"]), None)
        used_up = next((moment for moment, look in looks.items() if look[NAME]["free"] < USED_UP), None)
        self.assertIsNotNone(warned, "no warning")
        self.assertIsNotNone(used_up, "the heap is not used up")
        return warned, looks[warned][NAME], used_up

    def test_f19_1_leak_is_named_before_the_heap_is_used_up(self):
        warned, first, used_up = self.leak()
        self.assertLess(warned, used_up)
        self.assertLess(datetime.fromisoformat(first["falling"]["since"]), warned)
        after = [look[NAME]["falling"] for moment, look in self.looks["leak"].items() if moment >= warned]
        self.assertTrue(all(after), "the warning went away")

    def test_f19_2_time_that_is_left(self):
        warned, first, used_up = self.leak()
        left = (used_up - warned).total_seconds()
        self.assertGreater(left, 30)
        self.assertAlmostEqual(first["falling"]["left_ms"] / 1000 / left, 1, delta=0.35)

    def test_f19_3_nothing_else_is_named(self):
        for demo, looks in self.looks.items():
            with self.subTest(demo):
                self.assertGreater(len(looks), SECONDS / 2)
                memories = set().union(*looks.values())
                self.assertGreater(len(memories), 3)
                named = {name for look in looks.values() for name, item in look.items() if item["falling"]}
                self.assertEqual(named, {NAME} if demo == "leak" else set())


if __name__ == "__main__":
    unittest.main()
