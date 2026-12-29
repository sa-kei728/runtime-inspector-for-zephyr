"""F08-1 to F08-3 with real firmware: the demo app on native_sim, and in QEMU, where threads can be shown."""

import contextlib
import json
import re
import socket
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from host_cli import Backend, run_host, shown_metrics, shown_steps, shown_threads
from zephyr_target import WORKSPACE, build, needs_zephyr, reserve_port, start_in_qemu, start_target

APP = Path(__file__).resolve().parent.parent / "target" / "app"
BEAT_INTERVAL_MS = 200
# Zephyr finds the deepest use of a stack as the first byte that no longer holds the 0xAA it was filled
# with. The thread may write 0xAA there later, such as the low byte of a time, and then seems to have
# used a few bytes less than it did a moment before (D-141).
STACK_USED_SLACK = 4


@needs_zephyr
class BackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        interval = f"-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS={BEAT_INTERVAL_MS}"
        cls.port = reserve_port(cls.addClassCleanup)
        cls.qemu_port = reserve_port(cls.addClassCleanup)
        with ThreadPoolExecutor() as pool:
            native = pool.submit(
                build, "native_sim", APP, cls.folder / "native", interval,
                f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}",
            )  # fmt: skip
            forward = f'"hostfwd=tcp:127.0.0.1:{cls.qemu_port}-:4243"'
            qemu = pool.submit(
                build, "qemu_x86", APP, cls.folder / "qemu", interval,
                f"-DCONFIG_NET_QEMU_USER_EXTRA_ARGS={forward}",
            )  # fmt: skip
            cls.executable, cls.qemu_executable = native.result(), qemu.result()
        start_in_qemu(cls, cls.folder / "qemu", cls.qemu_port)

    def setUp(self):
        self.target = start_target(self, self.executable, self.port)

    def cli(self, port, command, *options):
        try:
            code, out, err = run_host(port, command, *options)
            self.assertEqual((code, err), (0, ""), out)
        except AssertionError as error:
            # Once, the CLI did not end in time, and nothing was left to find out why (issue #47).
            console = self.folder / "qemu" / "console.txt" if port == self.qemu_port else None
            raise AssertionError(f"{error}\n{state_at_a_failure(port, console)}") from None
        return out

    def start_backend(self):
        backend = Backend(self, self.port, "--elf", self.executable, "--zephyr", WORKSPACE / "zephyr")
        backend.wait_for("target", lambda target: target["uptime_ms"] is not None)
        return backend

    def test_f08_1_values_are_those_of_the_cli(self):
        # The CLI goes first, because the Target answers one Host at a time.
        saved = self.folder / "boot.json"
        steps = shown_steps(self.cli(self.port, "boot", "--elf", self.executable, "--save", saved))
        [look] = shown_metrics(self.cli(self.port, "metrics", "--count", "1", "--elf", self.executable))
        backend = self.start_backend()

        _, boot = backend.get("boot")
        self.assertGreater(len(steps), 5)
        self.assertEqual(
            [(s["level"], s["ms"], s["function"], s["device"], s["result"]) for s in boot["steps"]],
            [(s.level, s.ms, s.function, s.device, s.failed or 0) for s in steps],
        )
        self.assertEqual({**boot["result"], "time": None}, {**json.loads(saved.read_text()), "time": None})

        status, answer = backend.get("threads")
        self.assertEqual(status, 404)
        self.assertIn("CONFIG_ZRI_THREADS=y", answer["error"])

        # After the second look, the changes are known.
        sources = backend.wait_for(
            "metrics", lambda metrics: metrics["sources"]["stats"]["items"][0]["values"][0]["change"] is not None
        )["sources"]
        self.assertEqual({name for name, s in sources.items() if not s["collected"]},
                         set(re.findall(r"Not collected: (\w+)", look.notes)))  # fmt: skip
        for source, shown in ("heap", look.heap), ("slab", look.slab):
            self.assertTrue(shown)
            self.assertEqual(
                {m["name"]: (m["used"], m["free"], m["most_used"]) for m in sources[source]["items"]},
                {name: (memory.used, memory.free, memory.most_used) for name, memory in shown.items()},
            )
        for source, shown in ("stats", look.stats), ("net", look.net):
            values = {f"{i['name']}: {v['name']}": v["value"] for i in sources[source]["items"] for v in i["values"]}
            self.assertLessEqual(set(shown), set(values))
            self.assertGreater(len(values), 0)
        self.assertGreater(values_of(sources, "demo")["wakeups"], look.stats["demo: wakeups"].value)

    def test_f08_1_threads_are_those_of_the_cli(self):
        [shown] = shown_threads(self.cli(self.qemu_port, "threads", "--count", "1"))
        backend = Backend(self, self.qemu_port, "--elf", self.qemu_executable)
        threads = backend.wait_for(
            "threads", lambda answer: answer["threads"][0]["cpu_percent"] is not None
        )["threads"]  # fmt: skip
        self.assertGreater(len(shown), 2)
        self.assertEqual(
            {(t["name"], t["priority"], t["stack_size"]) for t in threads},
            {(t.name, t.priority, t.stack) for t in shown},
        )
        used = {t.name: t.used for t in shown}
        for thread in threads:
            # The backend looks after the CLI, so a thread may have gone deeper in between.
            lowest = used[thread["name"]] - STACK_USED_SLACK
            self.assertIn(thread["stack_used"], range(lowest, thread["stack_size"] + 1), thread["name"])
        self.assertAlmostEqual(sum(t["cpu_percent"] for t in threads), 100, delta=5)
        # The second metrics come after the second threads, so the load may not be known yet.
        metrics = backend.wait_for(
            "metrics", lambda metrics: metrics["sources"]["cpu"]["items"][0]["percent"] is not None
        )
        [cpu] = metrics["sources"]["cpu"]["items"]
        self.assertIn(cpu["percent"] // 1, range(101))

    def test_f08_2_many_clients_share_one_connection(self):
        backend = self.start_backend()
        uptime = backend.get("target")[1]["uptime_ms"] + 5 * BEAT_INTERVAL_MS

        def use():
            while (target := backend.get("target")[1])["uptime_ms"] < uptime:
                self.assertEqual([backend.get(name)[0] for name in ("boot", "metrics")], [200, 200])
            return target

        with ThreadPoolExecutor() as pool:
            clients = [pool.submit(use) for _ in range(2)]
            # Only the ends of the Target, which has the port as its own.
            connections = subprocess.run(
                ["ss", "-Htn", "state", "established", f"sport = :{self.port}"],
                check=True, capture_output=True, text=True,
            ).stdout.splitlines()  # fmt: skip
            for client in clients:
                self.assertEqual(client.result()["gaps"], [])
        self.assertEqual(len(connections), 1, connections)

    def test_f08_3_target_that_starts_again(self):
        backend = self.start_backend()
        backend.wait_for("target", lambda target: target["uptime_ms"] >= 1000)
        self.target.kill()
        self.target.wait()
        lost = backend.wait_for("target", lambda target: target["state"] == "disconnected")
        self.assertIsNone(lost["gaps"][-1]["end"])

        # start_target() would take the only place at the Target for a moment.
        again = subprocess.Popen([self.executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(again.wait)
        self.addCleanup(again.kill)
        target = backend.wait_for("target", lambda target: target["gaps"][-1]["restarted"] is not None)
        self.assertEqual(target["state"], "connected")
        [gap] = target["gaps"]
        self.assertTrue(gap["restarted"])
        self.assertGreater(datetime.fromisoformat(gap["end"]), datetime.fromisoformat(gap["start"]))
        self.assertEqual(backend.get("boot")[0], 200)

    def test_connection_lost_while_the_target_runs_on(self):
        """Nothing of the Target arrives for longer than the backend waits, and then it does again."""
        relay = Relay(self, self.port)
        backend = Backend(self, relay.port, "--timeout", "1")
        backend.wait_for("target", lambda target: (target["uptime_ms"] or 0) >= 3000)
        relay.passes.clear()
        backend.wait_for("target", lambda target: target["state"] == "disconnected")
        relay.passes.set()
        target = backend.wait_for("target", lambda target: target["gaps"][-1]["restarted"] is not None)
        self.assertIs(target["gaps"][-1]["restarted"], False)

    def test_recording(self):
        backend = self.start_backend()
        self.assertEqual(backend.post("trace", {"ms": 500})[0], 200)
        trace = backend.wait_for("trace", lambda trace: trace["state"] in ("ready", "failed"), timeout=30)
        self.assertEqual(trace["state"], "ready", trace["error"])
        self.assertGreater(trace["events"], 10)
        _, _, data = backend.request("GET", "/api/trace/file")
        self.assertIn("traceEvents", json.loads(data))
        target = backend.get("target")[1]
        self.assertEqual((target["state"], target["gaps"]), ("connected", []))


class Relay:
    """Stands between the backend and the Target, and passes on what the Target sends while `passes` is set.

    Stopping the Target itself would also stop its clock. When a busy computer let it go on late, its
    uptime was so far behind that the backend took it for a new start (issue #252).
    """

    def __init__(self, test, target_port):
        self.target_port = target_port
        self.passes = threading.Event()
        self.passes.set()
        self.server = socket.create_server(("127.0.0.1", 0))
        test.addCleanup(self.server.close)
        test.addCleanup(self.server.shutdown, socket.SHUT_RDWR)  # ends the wait in accept()
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        with contextlib.suppress(OSError):  # when the test closes the server
            while True:
                backend, _ = self.server.accept()
                with backend, contextlib.suppress(OSError):  # when an end closes its connection
                    self.pass_on(backend)

    def pass_on(self, backend):
        self.passes.wait()
        with socket.create_connection(("127.0.0.1", self.target_port), timeout=10) as target:
            while data := target.recv(4096):
                if not self.passes.is_set():
                    backend.recv(1)  # stays silent until the backend gives up
                    return
                backend.sendall(data)


def state_at_a_failure(port, console):
    """Tell how busy the computer is, what the connections to the port are, and what the firmware printed."""
    connections = subprocess.run(
        ["ss", "-tanop", f"( sport = :{port} or dport = :{port} )"], capture_output=True, text=True
    )
    memory = [line for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable")]
    parts = [
        f"load average: {Path('/proc/loadavg').read_text().strip()}",
        *memory,
        connections.stdout + connections.stderr,
    ]
    if console:
        parts.append(f"console of QEMU:\n{console.read_text(errors='replace')}")
    return "\n".join(parts)


def values_of(sources, name):
    [item] = [item for item in sources["stats"]["items"] if item["name"] == name]
    return {value["name"]: value["value"] for value in item["values"]}


if __name__ == "__main__":
    unittest.main()
