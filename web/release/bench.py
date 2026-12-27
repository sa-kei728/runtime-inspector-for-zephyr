"""Runs firmware in QEMU and the Host of an unpacked release, for the browser tests of web/release.

Usage: python3 bench.py ARCHIVE

Reads one request per line, such as ["start", "pipeline"], and answers each with a line of JSON.
Everything ends when its input ends. Needs Linux and a Zephyr workspace, as tests/zephyr_target.py says.
"""

import contextlib
import json
import os
import platform
import signal
import socket
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))


class Bench:
    def __init__(self, stack, folder, archive):
        self.addCleanup = self.addClassCleanup = stack.callback  # what the helpers of the tests ask for
        self.stack = stack
        self.folder = folder
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(folder / "host")
        [host] = (folder / "host").iterdir()
        os.environ["ZRI_HOST_DIR"] = str(host)

        # Not before, because host_cli reads the variable at once.
        import host_cli
        import zephyr_target

        self.cli, self.zephyr = host_cli, zephyr_target
        self.firmware = {}
        self.running = {}
        self.backend = None

    def about(self):
        described = subprocess.run(
            ["git", "describe", "--tags"], cwd=self.zephyr.WORKSPACE / "zephyr", capture_output=True, text=True
        )
        return {
            "system": f"{platform.freedesktop_os_release()['PRETTY_NAME']}, Python {platform.python_version()}",
            "zephyr": described.stdout.strip(),
        }

    def build(self, name, app, *options):
        """Build an app as docs/board.md says, only with a port of its own."""
        apps = ROOT / "target/samples", self.zephyr.WORKSPACE / "zephyr/samples"
        [source] = [folder / app for folder in apps if (folder / app).is_dir()]
        with self.zephyr.reserved_port() as port:
            forward = f'-DCONFIG_NET_QEMU_USER_EXTRA_ARGS="hostfwd=tcp:127.0.0.1:{port}-:4243"'
            module = f"-DEXTRA_ZEPHYR_MODULES={ROOT / 'target'}"
            elf = self.zephyr.build("qemu_x86", source, self.folder / name, module, forward, *options, snippets=("zri",))
        self.firmware[name] = {"elf": str(elf), "port": port}
        return self.firmware[name]

    def start(self, name):
        # A backend may be waiting for this firmware, and would take its only connection.
        wait = self.backend is None
        self.running[name] = self.zephyr.start_in_qemu(self, self.folder / name, self.firmware[name]["port"], wait)

    def stop(self, name):
        self.running.pop(name)()

    def serve(self, *arguments):
        if self.backend:
            raise ValueError("serve runs already")
        self.backend = self.cli.Backend(self, 4243, *arguments, target=None)
        return f"http://127.0.0.1:{self.backend.port}/"

    def end_serve(self):
        """End it as a person does, with Ctrl+C."""
        if self.backend:
            process, self.backend = self.backend.process, None
            process.send_signal(signal.SIGINT)
            process.wait(10)

    def zri(self, *arguments):
        # Longer than a measurement with zri usage takes.
        code, out, err = self.cli.finish(self.cli.start_zri(*arguments), timeout=60)
        return {"code": code, "out": out, "err": err}

    def path(self, name):
        return str(self.folder / name)

    def read(self, name):
        return (self.folder / name).read_text(encoding="utf-8")

    def workspace(self):
        return str(self.zephyr.WORKSPACE / "zephyr")

    def closed_port(self):
        """Return a port where nobody listens. It stays reserved."""
        reserved = self.stack.enter_context(socket.socket())
        reserved.bind(("127.0.0.1", 0))
        return reserved.getsockname()[1]


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    with tempfile.TemporaryDirectory(prefix="zri-bench-") as folder, contextlib.ExitStack() as stack:
        bench = Bench(stack, Path(folder), sys.argv[1])
        for line in sys.stdin:
            request, *arguments = json.loads(line)
            try:
                answer = {"value": getattr(bench, request)(*arguments)}
            except Exception as error:  # the test shows it
                answer = {"error": f"{type(error).__name__}: {error}"}
            print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
