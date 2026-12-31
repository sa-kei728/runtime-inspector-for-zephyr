"""F18-2 to F18-4 with real firmware: usage_app in QEMU, once as it is, and once with more use of everything."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import finish, run_compare, start_host
from zephyr_target import build, in_one_of, needs_zephyr, reserve_port, start_in_qemu

APP = Path(__file__).resolve().parent / "usage_app"
MODULE = Path(__file__).resolve().parent.parent / "target"
TRIES = 3
# The Host refuses to measure when the first value that it receives is later than --from (F18-8). On a busy
# computer, that was 7.0 s after the boot (#330), so --from leaves 10 s for it. More would only add time.
PERIOD = "--from", "10", "--seconds", "4"
# The Host now runs up to 14 s by design, and may wait 10 s more for a silent Target before it says so.
HOST_TIMEOUT_S = 30

# What usage_app does more with CONFIG_USAGE_MORE.
MORE_STACK, MORE_HEAP = 800, 1000
# An interrupt that switches threads where work_thread is deep adds to its most used stack, in either
# firmware alone. At most 123 bytes in QEMU (D-163).
STACK_NOISE = 128


@needs_zephyr
class UsageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.directory = Path(tmp.name)
        apps = {"plain": (), "more": ("-DCONFIG_USAGE_MORE=y",)}
        with ThreadPoolExecutor() as pool:
            cls.ports = {name: reserve_port(cls.addClassCleanup) for name in apps}
            builds = {
                name: pool.submit(
                    build, "qemu_x86", APP, cls.directory / name, f"-DEXTRA_ZEPHYR_MODULES={MODULE}",
                    f'-DCONFIG_NET_QEMU_USER_EXTRA_ARGS="hostfwd=tcp:127.0.0.1:{cls.ports[name]}-:4243"',
                    *options, snippets=("zri",),
                )
                for name, options in apps.items()
            }  # fmt: skip
            cls.elfs = {name: found.result() for name, found in builds.items()}
            more = pool.submit(cls.measure, "more")
            cls.plain = [cls.measure("plain") for _ in range(2)]
            cls.more = more.result()

    @classmethod
    def measure(cls, name):
        """Start the firmware, and return the file with its usage."""
        file = cls.directory / f"{name}{len(list(cls.directory.glob('*.json')))}.json"
        stop = start_in_qemu(cls, cls.elfs[name].parent.parent, cls.ports[name])
        host = start_host(cls.ports[name], "usage", *PERIOD, "--elf", cls.elfs[name], "--save", file)
        code, out, err = finish(host, HOST_TIMEOUT_S)
        stop()
        if (code, err) != (0, ""):
            raise AssertionError(f"{name}: {out}{err}")
        return file

    def test_f18_4_the_same_firmware_twice(self):
        def check(files):
            code, out, err = run_compare(*files)
            self.assertEqual((code, err), (0, ""), out)

        pairs = [self.plain]
        in_one_of(TRIES, lambda: pairs.pop() if pairs else [self.measure("plain") for _ in range(2)], check)

    def test_f18_2_and_f18_3_firmware_that_uses_more(self):
        old, new = self.plain[0], self.more
        code, out, err = run_compare(old, new)
        self.assertEqual((code, err), (3, ""), out)
        verdict = out.rstrip().rpartition("\n")[2]
        self.assertTrue(verdict.startswith("USES MORE"), out)
        for what in ("CPU of work_thread", "CPU of (all but idle)", "stack of work_thread", "work_heap"):
            self.assertIn(what, verdict)

        def use(file):
            usage = json.loads(file.read_text(encoding="utf-8"))
            [thread] = [each for each in usage["threads"]["items"] if each["name"] == "work_thread"]
            [heap] = [each for each in usage["heaps"]["items"] if each["name"] == "work_heap"]
            return thread["used"], heap["most_used"], thread["cycles"] / usage["threads"]["cycles"]

        (old_stack, old_heap, old_cpu), (new_stack, new_heap, new_cpu) = use(old), use(new)
        self.assertAlmostEqual(new_stack - old_stack, MORE_STACK, delta=STACK_NOISE)
        self.assertAlmostEqual(new_heap - old_heap, MORE_HEAP, delta=16)
        self.assertGreater(new_cpu, 1.5 * old_cpu)


if __name__ == "__main__":
    unittest.main()
