"""Runs the real Host command for the tests, and stands in for its Target."""

import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from typing import NamedTuple
from unittest import mock

# ZRI_HOST_DIR names an unpacked release, to test that instead.
HOST_DIR = Path(os.environ.get("ZRI_HOST_DIR") or Path(__file__).resolve().parent.parent / "host").resolve()


def start_zri(*arguments, stdout=subprocess.PIPE, stderr=subprocess.PIPE):
    if arguments[0] == "serve" and "--history" not in arguments:
        arguments = (*arguments, "--no-history")  # leave the file of the person who runs the tests alone
    return subprocess.Popen(
        [sys.executable, "-m", "zri", *arguments],
        cwd=HOST_DIR,
        stdout=stdout,
        stderr=stderr,
        text=True,
    )


def start_host(port, command, *options, **streams):
    return start_zri(command, "127.0.0.1", "--port", str(port), *options, **streams)


def finish(host, timeout=20):
    """Wait for the Host to exit by itself. Return its exit code, stdout, and stderr."""
    with host:
        try:
            # Longer than the Host itself waits for a silent Target, so that it can say what is missing.
            out, err = host.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            host.kill()
            out, err = host.communicate()
            raise AssertionError(f"the Host did not end. Until then, it wrote:\n{out}{err}") from error
    return host.returncode, out, err


def run_host(port, command, *options):
    return finish(start_host(port, command, *options))


def run_compare(old, new, *options):
    return finish(start_zri("compare", old, new, *options))


class Backend:
    """The serve command, and a client of its API."""

    def __init__(self, test, target_port, *options, target="127.0.0.1"):
        arguments = ("serve", *([target] if target else []), "--port", str(target_port), "--http-port", "0", *options)
        self.process = start_zri(*arguments)
        test.addCleanup(self.process.communicate)
        test.addCleanup(self.process.kill)
        greeting = self.process.stdout.readline()
        if not (found := re.fullmatch(r"serving http://127\.0\.0\.1:(\d+)/ until Ctrl\+C\n", greeting)):
            self.process.kill()
            raise AssertionError(f"{greeting}{self.process.stderr.read()}")
        self.port = int(found[1])

    def request(self, method, path, body=None, **headers):
        """Return the status, the headers, and the body of the answer."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body, headers)
            answer = connection.getresponse()
            return answer.status, answer.headers, answer.read()
        finally:
            connection.close()

    def get(self, name):
        """Return the status and the JSON of the answer."""
        status, _, body = self.request("GET", f"/api/{name}")
        return status, json.loads(body)

    def post(self, name, request):
        headers = {"Content-Type": "application/json"}
        status, _, body = self.request("POST", f"/api/{name}", json.dumps(request), **headers)
        return status, json.loads(body)

    def wait_for(self, name, is_expected, timeout=10):
        """Ask until the answer is as expected, and return its JSON."""
        deadline = time.monotonic() + timeout
        while True:
            status, answer = self.get(name)
            if status == 200 and is_expected(answer):
                return answer
            if time.monotonic() > deadline:
                raise AssertionError(f"{name} stays {status} {answer}")
            time.sleep(0.05)


class Step(NamedTuple):
    """A step in the output of the boot command."""

    number: int
    level: str
    ms: float | None  # None: not measurable
    function: str
    device: str | None
    failed: int | None


STEP = re.compile(
    r"^ *(\d+)  (\w+) +(?:not measurable|([\d.]+) ms)  (\S+)(?: \((.+?)\))?(?:  FAILED \((-?\d+)\))?$",
    re.MULTILINE,
)


def shown_steps(output):
    return [
        Step(int(number), level, float(ms) if ms else None, function, device or None,
             int(failed) if failed else None)
        for number, level, ms, function, device, failed in STEP.findall(output)
    ]  # fmt: skip


class Change(NamedTuple):
    """A time before and after in the output of the compare command."""

    old: float
    new: float
    difference: float
    percent: str
    name: str
    slower: bool


CHANGE = re.compile(
    r"^ *([\d.]+) ms +([\d.]+) ms +([+-][\d.]+) ms +(\S+)  (.+?)(  SLOWER)?$", re.MULTILINE
)


def shown_changes(output):
    """Return the times of the steps, and then those of main() and ready."""
    return [
        Change(float(old), float(new), float(difference), percent, name, bool(slower))
        for old, new, difference, percent, name, slower in CHANGE.findall(output)
    ]


class ThreadRow(NamedTuple):
    """A thread in the output of the threads command."""

    cpu: float | None  # percent. None: unknown
    priority: int
    used: int | None  # None: not measurable
    percent: float | None
    stack: int
    name: str
    stack_low: bool


THREAD_ROW = re.compile(
    r"^ *(?:-|([\d.]+)%) +(-?\d+) +(?:not measurable|(\d+) \(([\d.]+)%\)) +(\d+)  (.+?)(  STACK LOW)?$",
    re.MULTILINE,
)


def shown_threads(output):
    tables = re.split(r"^ *CPU +PRIORITY .*$", output, flags=re.MULTILINE)[1:]
    return [
        [
            ThreadRow(float(cpu) if cpu else None, int(priority), int(used) if used else None,
                      float(percent) if percent else None, int(stack), name, bool(low))
            for cpu, priority, used, percent, stack, name, low in THREAD_ROW.findall(table)
        ]
        for table in tables
    ]  # fmt: skip


class Memory(NamedTuple):
    """A heap or a slab in the output of the metrics command, in bytes."""

    used: int
    percent: float
    free: int
    most_used: int | None  # None: not measurable


class Counter(NamedTuple):
    """A value of STATS or of the network in the output of the metrics command."""

    value: int
    change: int | None  # None: unknown


class MetricsLook(NamedTuple):
    """The tables of one look, by the name of the row. None: the table is not there."""

    cpu: dict[str, float | None] | None
    heap: dict[str, Memory] | None
    slab: dict[str, Memory] | None
    stats: dict[str, Counter] | None
    net: dict[str, Counter] | None
    notes: str


METRICS_TITLES = {"CPU LOAD": "cpu", "HEAP BYTES USED": "heap", "SLAB BYTES USED": "slab",
                  "STATS": "stats", "NETWORK": "net"}  # fmt: skip
METRICS_TITLE = re.compile(rf"^ *({'|'.join(METRICS_TITLES)})  .*\n", re.MULTILINE)
CPU_ROW = re.compile(r"^ *(?:-|([\d.]+)%)  (\d+)$", re.MULTILINE)
MEMORY_ROW = re.compile(r"^ *(\d+) \(([\d.]+)%\)  +(\d+)  +(?:not measurable|(\d+))  (.+)$", re.MULTILINE)
COUNTER_ROW = re.compile(r"^ *(\d+)  +(?:-|([+-]\d+))  (.+)$", re.MULTILINE)


def shown_metrics(output):
    """Return the looks. Each has the same tables, so that the first title begins a new look."""
    titles = list(METRICS_TITLE.finditer(output))
    looks = []
    for title, following in zip(titles, [*titles[1:], None]):
        if title[1] == titles[0][1]:
            looks.append({"notes": ""})
        body, _, notes = output[title.end() : following and following.start()].partition("\n\n")
        name = METRICS_TITLES[title[1]]
        if name == "cpu":
            rows = {cpu: float(load) if load else None for load, cpu in CPU_ROW.findall(body)}
        elif name in ("heap", "slab"):
            rows = {
                name: Memory(int(used), float(percent), int(free), int(most) if most else None)
                for used, percent, free, most, name in MEMORY_ROW.findall(body)
            }
        else:
            rows = {
                name: Counter(int(value), int(change) if change else None)
                for value, change, name in COUNTER_ROW.findall(body)
            }
        looks[-1][name] = rows
        looks[-1]["notes"] += notes
    return [MetricsLook(**{**dict.fromkeys(MetricsLook._fields), **look}) for look in looks]


class Intervals(NamedTuple):
    """The output of the intervals command, in ms."""

    starts: int
    span: float
    shortest: float
    average: float
    longest: float
    ended: float
    ready: float
    waited: float
    ran: dict[str, float]


INTERVALS = re.compile(
    r".+: started (\d+) times in ([\d.]+) ms\n"
    r"Interval: shortest ([\d.]+) ms, average ([\d.]+) ms, longest ([\d.]+) ms\n"
    r"The longest ended at ([\d.]+) ms\. The thread was ready at ([\d.]+) ms, and waited ([\d.]+) ms for the CPU"
    r"(?:\.| while these ran:)\n"
    r"((?: *[\d.]+ ms  .+\n)*)"
)


def shown_intervals(output):
    starts, *times, ran = INTERVALS.fullmatch(output).groups()
    rows = re.findall(r"^ *([\d.]+) ms  (.+)$", ran, re.MULTILINE)
    return Intervals(int(starts), *map(float, times), {name: float(ms) for ms, name in rows})


def last_screen(output, columns, height=None):
    """Return the lines that a terminal shows after the output.

    With a height, include the lines that have scrolled away. The cursor cannot go back to those.
    """
    lines, row, top = [], 0, 0
    for part in re.split(r"(\x1b\[\d+F|\x1b\[J|\r\n)", output):
        if part == "\r\n":
            lines += [""] * (row + 1 - len(lines))
            row += 1
        elif part == "\x1b[J":
            del lines[row:]
        elif part.startswith("\x1b["):
            row = max(top, row - int(part[2:-1]))
        elif part:
            wrapped = [part[i : i + columns] for i in range(0, len(part), columns)]
            lines[row : row + len(wrapped)] = wrapped
            row += len(wrapped) - 1
        if height:
            top = max(top, row - height + 1)
    return lines


class FakeTargetTest(unittest.TestCase):
    """Gives the Host prepared data instead of a real Target."""

    def setUp(self):
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        self.server.settimeout(10)
        self.port = self.server.getsockname()[1]

    def serve(self, data, command, *options):
        """Start the Host and send it data. The connection stays open."""
        host = start_host(self.port, command, *options)
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(data)
        return host, client

    def on_terminal(self, size, data, command, *options):
        """Run the Host on a terminal of this many lines and columns, send it data, and return what it wrote."""
        import pty
        import termios

        terminal, stdout = pty.openpty()
        self.addCleanup(os.close, terminal)
        termios.tcsetwinsize(stdout, size)
        with mock.patch.dict(os.environ):
            for name in ("LINES", "COLUMNS"):  # they would hide the size of the terminal
                os.environ.pop(name, None)
            host = start_host(self.port, command, *options, stdout=stdout)
        os.close(stdout)
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(data)
        output = b""
        while True:
            try:
                output += os.read(terminal, 4096)
            except OSError:  # the Host has closed its end
                break
        self.assertEqual(finish(host), (0, None, ""))
        return output.decode()

    def assert_reports_error(self, result):
        code, _, err = result
        self.assertEqual(code, 1, err)
        self.assertNotEqual(err, "")
        self.assertNotIn("Traceback", err)
