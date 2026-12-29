"""F13-1 to F13-4: samples of Zephyr, built as they are, with nothing but options of the build command."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import Backend, run_host, shown_metrics, shown_steps, shown_threads
from zephyr_target import (
    WORKSPACE,
    build,
    needs_zephyr,
    reserve_port,
    start_in_qemu,
    start_target,
    symbols,
)

ZEPHYR = WORKSPACE / "zephyr"
MODULE = Path(__file__).resolve().parent.parent / "target"
SAMPLES = {  # and a thread that shows that it is this sample
    "hello_world": "zri_agent",
    "philosophers": "Philosopher 5",
    "net/sockets/echo_server": "tcp4_thread_id",  # with network settings of its own
}


@needs_zephyr
class SnippetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        module = f"-DEXTRA_ZEPHYR_MODULES={MODULE}"

        def start_build(pool, name, board, sample, *options, snippets=("zri",)):
            return pool.submit(
                build, board, ZEPHYR / "samples" / sample, cls.folder / name, module, *options, snippets=snippets
            )

        cls.port = reserve_port(cls.addClassCleanup)
        cls.ports = {sample: reserve_port(cls.addClassCleanup) for sample in SAMPLES}
        cls.user_port = reserve_port(cls.addClassCleanup)
        def forward(port):
            return f'-DCONFIG_NET_QEMU_USER_EXTRA_ARGS="hostfwd=tcp:127.0.0.1:{port}-:4243"'

        with ThreadPoolExecutor() as pool:
            qemu = {
                sample: start_build(pool, Path(sample).name, "qemu_x86", sample, forward(port))
                for sample, port in cls.ports.items()
            }  # fmt: skip
            native = start_build(
                pool, "native", "native_sim", "philosophers", f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}"
            )
            # An application can leave something out, and the snippet does not turn it on again.
            less = cls.folder / "less.conf"
            less.write_text("CONFIG_ZRI_THREADS=n\nCONFIG_STATS=n\nCONFIG_SYS_HEAP_ARRAY_SIZE=3\n")
            fewer = start_build(pool, "fewer", "qemu_x86", "hello_world", f"-DCONF_FILE=prj.conf;{less}")
            without = start_build(pool, "without", "qemu_x86", "hello_world", snippets=())
            # The way of the documents to leave out the trace.
            user = start_build(
                pool, "user", "qemu_x86", "philosophers", "-DCONFIG_TRACING_USER=y", forward(cls.user_port)
            )
            cls.qemu = {sample: found.result() for sample, found in qemu.items()}
            cls.native, cls.fewer, cls.without = native.result(), fewer.result(), without.result()
            cls.user = user.result()
            firmware = [(cls.qemu[sample], cls.ports[sample]) for sample in SAMPLES]
            firmware.append((cls.user, cls.user_port))
            list(pool.map(lambda f: start_in_qemu(cls, f[0].parent.parent, f[1]), firmware))

    def cli(self, port, command, *options):
        code, out, err = run_host(port, command, *options)
        self.assertEqual((code, err), (0, ""))
        return out

    def test_f13_1_samples_report_everything(self):
        for sample, thread in SAMPLES.items():
            with self.subTest(sample):
                port, elf = self.ports[sample], self.qemu[sample]
                boot = self.cli(port, "boot", "--elf", elf)
                self.assertGreater(len(shown_steps(boot)), 5)
                [threads] = shown_threads(self.cli(port, "threads", "--count", "1"))
                self.assertIn(thread, str(threads))
                [look] = shown_metrics(self.cli(port, "metrics", "--count", "1", "--elf", elf))
                self.assertIn("_system_heap", look.heap)
                self.assertIn("tcp_conns_slab", look.slab)
                self.assertTrue(look.cpu)
                trace = self.folder / f"trace_{Path(sample).name}"
                self.cli(port, "trace", "--ms", "300", "--save", trace, "--zephyr", ZEPHYR)
                events = json.loads((trace / "trace.json").read_text())["traceEvents"]
                self.assertIn("idle", {event["args"]["name"] for event in events if event["name"] == "thread_name"})

    def test_f13_2_native_sim_leaves_out_what_it_cannot_do(self):
        start_target(self, self.native, self.port)
        self.assertGreater(len(shown_steps(self.cli(self.port, "boot", "--elf", self.native))), 5)
        [look] = shown_metrics(self.cli(self.port, "metrics", "--count", "1", "--elf", self.native))
        self.assertIn("_system_heap", look.heap)
        code, _, err = run_host(self.port, "threads", "--count", "1")
        self.assertEqual(code, 1)
        self.assertIn("does not report its threads", err)

    def test_f13_3_application_without_a_version(self):
        self.assertFalse((ZEPHYR / "samples/hello_world/VERSION").exists())
        port = self.ports["hello_world"]
        self.assertIn("firmware unversioned on qemu_x86\n", self.cli(port, "boot"))
        backend = Backend(self, port)
        target = backend.wait_for("target", lambda target: target["uptime_ms"] is not None)
        self.assertEqual(target["firmware"]["fw"], "unversioned")  # what the screens show

    def test_f13_4_nothing_of_the_agent_without_the_snippet(self):
        self.assertIn("zri_", symbols(self.qemu["hello_world"]))
        self.assertNotIn("zri_", symbols(self.without))

    def test_tracing_user_leaves_out_the_trace_and_keeps_the_boot_report(self):
        config = (self.user.parent / ".config").read_text()
        self.assertNotIn("CONFIG_ZRI_TRACE=y\n", config)
        self.assertIn("CONFIG_ZRI_BOOT=y\n", config)
        self.assertNotIn("zri_trace", symbols(self.user))
        boot = self.cli(self.user_port, "boot", "--elf", self.user)
        self.assertGreater(len(shown_steps(boot)), 5)
        threads = shown_threads(self.cli(self.user_port, "threads", "--count", "3"))[-1]
        low = {thread.name: thread.stack_low for thread in threads if thread.name in ("idle", "zri_agent")}
        self.assertEqual(low, {"idle": False, "zri_agent": False}, threads)

    def test_settings_of_the_application_win(self):
        config = (self.fewer.parent / ".config").read_text()
        self.assertIn("CONFIG_ZRI_AGENT=y\n", config)
        self.assertNotIn("CONFIG_ZRI_THREADS=y\n", config)
        self.assertNotIn("CONFIG_STATS=y\n", config)
        self.assertIn("CONFIG_SYS_HEAP_ARRAY_SIZE=3\n", config)


if __name__ == "__main__":
    unittest.main()
