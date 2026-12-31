"""Builds and runs the Target for the tests.

Needs Linux and a Zephyr workspace: ZEPHYR_WORKSPACE, or ~/zephyrproject.
"""

import contextlib
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

WORKSPACE = Path(os.environ.get("ZEPHYR_WORKSPACE", "~/zephyrproject")).expanduser()

# Too many compilers at a time use up the memory, and then Linux kills programs.
# .claude/skills/firmware-build/SKILL.md has the measurements behind these numbers.
JOBS_OF_A_BUILD = 3
BUILDS_AT_A_TIME = max(2, (os.cpu_count() or 1) // 2)


def needs_zephyr(test_class):
    has_workspace = unittest.skipUnless(
        (WORKSPACE / "zephyr").is_dir(), f"no Zephyr workspace at {WORKSPACE}"
    )
    on_linux = unittest.skipUnless(sys.platform == "linux", "native_sim runs only on Linux")
    return on_linux(has_workspace(test_class))


def start_west(*arguments, stdout=subprocess.PIPE, **options):
    return subprocess.Popen(
        ["west", *arguments],
        cwd=WORKSPACE,
        env={**os.environ, "PATH": f"{WORKSPACE}/.venv/bin:{os.environ['PATH']}"},
        stdin=subprocess.DEVNULL,
        stdout=stdout,
        stderr=subprocess.STDOUT,
        text=True,
        **options,
    )


def west(*arguments):
    """Run west in the workspace and return its output."""
    with start_west(*arguments) as process:
        output, _ = process.communicate()
    if process.returncode != 0:
        raise AssertionError(f"west {arguments} failed\n{output}")
    return output


@contextlib.contextmanager
def place_for_a_build(places=BUILDS_AT_A_TIME, folder=tempfile.gettempdir()):
    """Wait until fewer builds than places are going on, in all processes of this computer together."""
    import fcntl  # not on Windows, where nothing is built

    def take_one(locks):
        for lock in locks:
            with contextlib.suppress(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
        return False

    with contextlib.ExitStack() as stack:
        # Linux gives a lock back when the file is closed, also when the process is killed.
        names = [f"zri-build-{os.getuid()}-{i}.lock" for i in range(places)]
        locks = [stack.enter_context(open(Path(folder, name), "w")) for name in names]
        while not take_one(locks):
            time.sleep(0.1)
        yield


def build(board, app, directory, *options, snippets=()):
    """Build an app and return the file to run."""
    chosen = [argument for snippet in snippets for argument in ("-S", snippet)]
    with place_for_a_build():
        west("build", *chosen, "-b", board, "-d", directory, f"-o=-j{JOBS_OF_A_BUILD}", app, "--", *options)
    return directory / "zephyr" / ("zephyr.exe" if board == "native_sim" else "zephyr.elf")


def symbols(executable):
    return subprocess.run(["nm", executable], check=True, capture_output=True, text=True).stdout


def in_one_of(tries, measure, check):
    """Measure times in QEMU again until they pass the check, and let the last failure of the check through.

    A busy computer gives QEMU its time late now and then, and a measurement shows that. A mistake that
    the check looks for is in every measurement (D-058). A failure of measure() is never repeated.
    """
    for _ in range(tries - 1):
        measured = measure()
        with contextlib.suppress(AssertionError):
            return check(measured)
    return check(measure())


def run_in_qemu(directory, last_line):
    """Run a build until it prints last_line, and return the lines before that."""
    lines = []
    with start_west("build", "-d", directory, "-t", "run", start_new_session=True) as qemu:

        def stop():
            # QEMU does not exit by itself, and it is a descendant of west.
            os.killpg(qemu.pid, signal.SIGKILL)

        watchdog = threading.Timer(30, stop)
        watchdog.start()
        try:
            for line in qemu.stdout:
                if line.strip() == last_line:
                    return lines
                lines.append(line)
        finally:
            watchdog.cancel()
            stop()
    raise AssertionError(f"QEMU did not print {last_line!r}\n{''.join(lines)}")


# How long after the start of the firmware the Host connects for the first time (#332).
SECONDS_AFTER_THE_START = 0.1


def wait_for_hello(port, console, is_running, seconds=30):
    """Return once the firmware in QEMU greets the Host on the port. console is the file with its output.

    QEMU itself accepts a connection, even while the firmware has no network yet. It goes on passing that
    connection to the firmware after the Host has given it up, and the firmware talks to one Host at a time.
    On a busy computer, the next Host then waited for up to 9 seconds (#47). So connect only after the
    firmware has started, and do not give up a connection.

    Right after the start, do not connect either. QEMU's e1000 gave the firmware no packet for the first
    second after its driver had turned the receiver on. QEMU's user network asks for the address of the
    firmware before it can pass a connection on. In the slow starts, the first packet of the connection
    (SYN) never left it, and it sent the SYN again 5 s later. The answer had then taken just under 1 s.
    A guess, not checked in the source of QEMU: it drops a packet that has waited for 1 s. 0.1 s later,
    the answer takes about 0.9 s. This costs no time: the hello cannot come before that second is over.
    """
    deadline = time.monotonic() + seconds
    started = False
    while is_running() and (left := deadline - time.monotonic()) > 0:
        if started:
            # The firmware refuses the connection until the agent listens.
            with contextlib.suppress(OSError):
                with socket.create_connection(("127.0.0.1", port), timeout=left) as connection:
                    if connection.recv(1):
                        return
        started = b"*** Booting Zephyr OS" in console.read_bytes()
        time.sleep(SECONDS_AFTER_THE_START)
    raise AssertionError(f"no hello from QEMU\n{console.read_text(errors='replace')}")


def start_in_qemu(test_class, directory, port, wait=True):
    """Run a build until the tests of the class end. Return once it greets the Host on the port.

    Call what it returns to stop it earlier. Do not wait while a Host is connecting to the same port:
    the firmware talks to one at a time, and greets nobody else.
    """
    console = directory / "console.txt"
    with console.open("wb") as output:
        qemu = start_west("build", "-d", directory, "-t", "run", stdout=output, start_new_session=True)

    def stop():
        with contextlib.suppress(ProcessLookupError):  # when it has failed by itself
            os.killpg(qemu.pid, signal.SIGKILL)
        qemu.wait()

    test_class.addClassCleanup(stop)
    if wait:
        wait_for_hello(port, console, lambda: qemu.poll() is None)
    return stop


def reserve_port(add_cleanup):
    """Return a port for a Target. Nobody else gets it until the cleanup, such as cls.addClassCleanup.

    A firmware has its port built in, and listens long after the build. A port that is free until then
    can go to a fake Target of a test: the firmware then cannot listen, and the Host hears nothing.
    """
    reserved = socket.socket()
    add_cleanup(reserved.close)
    # It does not listen, so that a server that also sets this option can: the agent and QEMU do.
    reserved.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    reserved.bind(("", 0))
    return reserved.getsockname()[1]


def listen_on(address, port):
    """Return a server on a reserved port. On Windows, socket.create_server() does not set the option that this needs."""
    server = socket.socket()
    try:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((address, port))
        server.listen()
    except OSError:
        server.close()
        raise
    return server


def connect(test, port):
    connection = socket.create_connection(("127.0.0.1", port), timeout=5)
    test.addCleanup(connection.close)
    return connection


def start_target(test, executable, port, **options):
    """Run a Target until the test ends. Return its process once it accepts the Host."""
    target = subprocess.Popen(
        [executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options
    )
    test.addCleanup(target.wait)
    test.addCleanup(target.kill)
    deadline = time.monotonic() + 10
    while True:
        try:
            connect(test, port).close()
            return target
        except ConnectionRefusedError:
            if target.poll() is not None or time.monotonic() > deadline:
                raise
            time.sleep(0.02)
