"""Decodes and converts a trace with the source tree of Zephyr, because the format changes with its version."""

import contextlib
import importlib.util
import re
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable, Iterator
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import FrameType, ModuleType
from typing import NamedTuple, cast

from .reason import Reason

METADATA = "subsys/tracing/ctf/tsdl/metadata"
DECODER = "scripts/tracing/trace_viewer.py"
CONVERTER = "scripts/tracing/ctf2perfetto.py"

# The converter looks for the metadata next to the data.
SAVED_DATA = "channel0_0"
SAVED_METADATA = "metadata"
SAVED_FOR_PERFETTO = "trace.json"


class ZephyrTreeError(Exception):
    """The folder is not the right Zephyr, or the trace does not fit it."""


class Event(NamedTuple):
    time: int  # in ns
    name: str
    fields: dict[str, int | str]


type Run = Callable[[list[str | Path]], subprocess.CompletedProcess[str]]


# The converter gets no input. On Windows, a Python that inherits a pipe does not start while another program reads it.
def _run(command: list[str | Path]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True)


class ZephyrTree:
    def __init__(self, root: Path):
        self.root = root
        self.version = _read_version(root)

    def check_version(self, expected: str) -> None:
        if self.version != expected:
            text = f"the firmware was built with Zephyr {expected}, but {self.root} is Zephyr {self.version}"
            values = {"expected": expected, "root": str(self.root), "version": self.version}
            raise ZephyrTreeError(Reason(text, "zephyr_version", **values))

    def save(self, folder: Path, data: bytes, address_size: int) -> None:
        """Write the trace into a new folder, with a description of its format."""
        metadata = (self.root / METADATA).read_text(encoding="utf-8")
        # Zephyr v4.5.1 always describes addresses of 46 bytes, but writes 20 in a build without IPv6.
        metadata = re.sub(r"(ctf_bounded_string_t\s+address)\[\d+\]", rf"\1[{address_size}]", metadata)
        folder.mkdir(parents=True)
        (folder / SAVED_DATA).write_bytes(data)
        (folder / SAVED_METADATA).write_text(metadata, encoding="utf-8", newline="\n")

    def decode(self, folder: Path) -> list[Event]:
        data = (folder / SAVED_DATA).read_bytes()
        path = self.root / DECODER
        try:
            decoder = _load(path)
            layouts = decoder.parse_metadata(folder / SAVED_METADATA)
            reader = decoder.TraceReader(layouts)
            reader.feed(data)
            events = reader.tr.events
            decoded = sum(decoder.HDR.size + layouts[event.eid].size for event in events)
        except (AttributeError, ImportError) as error:
            text = f"cannot decode a trace with {path}: {error}"
            raise ZephyrTreeError(Reason(text, "trace_not_decoded", path=str(path), detail=str(error))) from error
        if not events or decoded != len(data):
            text = f"only {decoded} of the {len(data)} bytes of the trace can be decoded"
            raise ZephyrTreeError(Reason(text, "trace_partly_decoded", decoded=decoded, size=len(data)))
        return [Event(event.ts, event.name, _printable(event.fields)) for event in events]

    def convert(self, folder: Path, run: Run = _run) -> None:
        folder = folder.resolve()  # does not look like an option
        command: list[str | Path] = [sys.executable, self.root / CONVERTER, folder / SAVED_DATA, "-o", folder / SAVED_FOR_PERFETTO]
        result = run(command)
        if result.returncode != 0:
            *_, reason = result.stderr.strip().split("\n")
            text = f"cannot convert the trace for Perfetto: {reason}"
            raise ZephyrTreeError(Reason(text, "trace_not_converted", detail=reason))


class Stopped(OSError):
    """stop() has been called, so nothing new is written."""


class Conversions:
    """The temporary folders and programs of the conversions, which stop() removes and ends from another thread."""

    def __init__(self) -> None:
        # Reentrant: a signal can call stop() while the same thread is in it.
        self._lock = threading.RLock()
        self._folders: set[tempfile.TemporaryDirectory[str]] = set()
        self._programs: set[subprocess.Popen[str]] = set()
        self._stopped = False

    def convert(self, zephyr: ZephyrTree, data: bytes, address_size: int) -> tuple[list[Event], bytes]:
        """Return the events of the trace, and the file for Perfetto. No file is left."""
        with self._lock:
            self._check()
            temporary = tempfile.TemporaryDirectory()
            self._folders.add(temporary)
        try:
            folder = Path(temporary.name, "trace")
            with self._lock:  # so that stop() does not remove the folder while it is filled
                self._check()
                zephyr.save(folder, data, address_size)
            events = zephyr.decode(folder)
            zephyr.convert(folder, self._run)
            return events, (folder / SAVED_FOR_PERFETTO).read_bytes()
        finally:
            with self._lock:
                temporary.cleanup()
                self._folders.discard(temporary)

    def stop(self) -> None:
        """End the programs, and remove the folders. Does not wait for a conversion to finish."""
        with self._lock:
            self._stopped = True
            for program in list(self._programs):
                program.kill()
                program.wait()
            for temporary in list(self._folders):
                temporary.cleanup()

    def _check(self) -> None:
        if self._stopped:
            raise Stopped("the conversion was stopped")

    def _run(self, command: list[str | Path]) -> subprocess.CompletedProcess[str]:
        with self._lock:
            self._check()
            program = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )
            self._programs.add(program)
        try:
            with program:
                out, err = program.communicate()
        finally:
            with self._lock:
                self._programs.discard(program)
        return subprocess.CompletedProcess(command, program.returncode, out, err)


@contextlib.contextmanager
def stopping(conversions: Conversions) -> Iterator[None]:
    """Stop the conversions when the block ends, and when SIGTERM or SIGHUP ends the program.

    While they are stopped, further signals and Ctrl+C are ignored, so that the program ends as what
    started the stop says (D-274). Not on Windows, where Ctrl+C ends the program before anything can be done (D-025).
    """
    if sys.platform == "win32":
        yield
        return

    def stop() -> Callable[[int, FrameType | None], object] | int | None:
        """Stop the conversions, and return what Ctrl+C did before."""
        # A further signal would interrupt stop(). Its handler would wait for a program that this thread
        # already waits for, and might never return.
        interrupt = signal.signal(signal.SIGINT, signal.SIG_IGN)
        for number in handled:
            signal.signal(number, signal.SIG_IGN)
        conversions.stop()
        return interrupt

    def terminate(number: int, _: FrameType | None) -> None:
        interrupt = stop()
        # Now end as without this function, so that the parent sees the signal.
        signal.signal(number, signal.SIG_DFL)
        signal.raise_signal(number)
        # Only reached where the signal does not end the program, as in the first process of a container.
        signal.signal(signal.SIGINT, interrupt)

    # Whoever started the program may have told it to ignore the signal.
    # SIGHUP: the terminal was closed. SIGQUIT is left alone, to end the program as it is, for a look into it.
    handled = [number for number in (signal.SIGTERM, signal.SIGHUP) if signal.getsignal(number) == signal.SIG_DFL]
    for number in handled:
        signal.signal(number, terminate)
    try:
        yield
    finally:
        interrupt = stop()
        signal.signal(signal.SIGINT, interrupt)
        for number in handled:
            signal.signal(number, signal.SIG_DFL)


def _read_version(root: Path) -> str:
    """Return the version in the form that the firmware reports."""
    try:
        values = dict(re.findall(r"^(\w+) *= *(\S*)", (root / "VERSION").read_text(encoding="utf-8"), re.MULTILINE))
        version = ".".join(values[key] for key in ("VERSION_MAJOR", "VERSION_MINOR", "PATCHLEVEL"))
    except (OSError, ValueError, KeyError) as error:
        raise ZephyrTreeError(f"{root} is not the source tree of Zephyr: it has no usable VERSION file") from error
    suffix = values.get("EXTRAVERSION")
    return f"{version}-{suffix}" if suffix else version


def _load(path: Path) -> ModuleType:
    # The casts: a path that ends in .py, as DECODER does, always gets a spec with a loader.
    spec = cast(ModuleSpec, importlib.util.spec_from_file_location(path.stem, path))
    module = importlib.util.module_from_spec(spec)
    cast(Loader, spec.loader).exec_module(module)
    return module


def _printable(fields: dict[str, int | str]) -> dict[str, int | str]:
    """Names come from the Target, and the user sees them on a terminal."""
    return {
        key: "".join(c if c.isprintable() else "?" for c in value) if isinstance(value, str) else value
        for key, value in fields.items()
    }
