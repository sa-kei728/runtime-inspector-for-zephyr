"""Keeps one connection to a Target, and what the Target has reported, for any number of readers."""

import contextlib
import functools
import socket
import threading
import time
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import cast

from .connection import open_target, request_trace
from .elf import ElfError, check_build, function_names, variable_names
from .falling import Fall, Space, Watch
from .history import History, Origin, has_restarted, metric_values, thread_values
from .measurement import Measurement, from_messages
from .metrics import Look, Memory, Report, compare_looks
from .output import OutputClosed
from .protocol import Beat, Boot, Hello, Init, Message, Metric, Metrics, ProtocolError, Thread, Threads, Trace
from .reason import Reason, reason_of
from .threads import Sample, compare_samples
from .zephyr_tree import Conversions, ZephyrTree, ZephyrTreeError

RETRY_S = 1
MOST_GAPS = 100


@dataclass(frozen=True)
class Names:
    """The names in the firmware file, by address."""

    functions: dict[int, str]
    variables: dict[int, str]


NO_NAMES = Names({}, {})


def read_names(elf: Path, build: str | None = None) -> Names:
    """Read the file. It must be from the build with this ID, unless the ID is None."""
    data = elf.read_bytes()
    names = Names(function_names(data), variable_names(data))
    if build is not None:
        check_build(data, build)
    return names


@dataclass(frozen=True)
class Reports:
    """What the Target has sent on one connection."""

    hello: Hello
    names: Names
    time: datetime  # of the last message
    boot: Measurement | None = None
    beat: Beat | None = None
    # The last two looks. Before the first, there is an empty one.
    threads: tuple[Sample, Sample] | None = None
    metrics: tuple[Look, Look] | None = None
    # When the later look came. Another message may have come after it.
    threads_time: datetime | None = None
    metrics_time: datetime | None = None
    # The heaps and slabs whose free memory keeps falling, by source and ID.
    falls: Mapping[tuple[str, int], Fall] = field(default_factory=dict)


@dataclass(frozen=True)
class Gap:
    """A time without data."""

    start: datetime
    end: datetime | None = None  # None: not over yet
    restarted: bool | None = None  # whether the Target has started again meanwhile. None: not known yet


@dataclass(frozen=True)
class Recording:
    """A trace, from the request on."""

    state: str  # requested, recording, converting, ready, or failed
    ms: int
    lost: int = 0
    events: int = 0
    data: bytes = b""  # for Perfetto
    error: str | None = None

    @property
    def is_going_on(self) -> bool:
        return self.state in ("requested", "recording", "converting")


@dataclass(frozen=True)
class Snapshot:
    address: str | None = None  # None: no Target has been chosen
    is_connected: bool = False
    error: Reason | None = None  # why there is no connection
    elf_error: Reason | None = None
    reports: Reports | None = None  # of the last connection, also after it has ended
    gaps: tuple[Gap, ...] = ()
    recording: Recording | None = None


class CannotRecord(Exception):
    """There is no recording at this time."""


@dataclass(frozen=True)
class Settings:
    """What stays the same for every Target."""

    timeout: float
    elf: Path | None
    zephyr: ZephyrTree | None
    history: History | None

    def why_not_record(self, snapshot: Snapshot) -> str | None:
        """Return why a trace cannot be recorded now, or None when it can."""
        if self.zephyr is None:
            text = "start zri serve with --zephyr, or with ZEPHYR_BASE set, to record a trace"
            return Reason(text, "trace_needs_zephyr")
        if not snapshot.is_connected:
            return Reason("there is no connection to the Target", "not_connected")
        try:
            # A Snapshot that is connected has the reports of its connection.
            self.zephyr.check_version(cast(Reports, snapshot.reports).hello.zephyr)
        except ZephyrTreeError as error:
            return reason_of(error)
        if snapshot.recording and snapshot.recording.is_going_on:
            return Reason("another trace is not finished yet", "trace_unfinished")
        return None


class Backend:
    """Follows the Target that was chosen last. Each has a Link of its own, so that nothing of the one before remains."""

    def __init__(self, settings: Settings, failed: Callable[[], None], say: Callable[[str], None] | None = None):
        self._settings = settings
        self._failed = failed  # called after a bug, when the data gets old
        self._write = say or functools.partial(print, flush=True)
        self._lock = threading.Lock()
        self._printing = threading.Lock()
        self._link: Link | None = None
        self.conversions = Conversions()

    def close(self) -> None:
        """Print nothing any more. Python cannot end properly while another thread is printing."""
        self._printing.acquire()

    def _say(self, text: str) -> None:
        with self._printing:
            self._write(text)

    @property
    def snapshot(self) -> Snapshot:
        link = self._link
        return link.snapshot if link else Snapshot()

    @property
    def history(self) -> History | None:
        return self._settings.history

    def why_not_record(self, snapshot: Snapshot) -> str | None:
        return self._settings.why_not_record(snapshot)

    def record(self, ms: int) -> None:
        """Ask for a trace. The request goes out after the next message of the Target."""
        if link := self._link:
            link.record(ms)
        else:
            raise CannotRecord(Reason("no Target has been chosen", "no_target_chosen"))

    def choose(self, host: str, port: int) -> None:
        """Leave the Target of now for this one. Does not wait for the connection."""
        with self._lock:
            before = self._link
            if before and before.target == (host, port):
                return
            recording = before.leave() if before else None
            link = Link(host, port, self._settings, recording, self._say, self.conversions)
            self._link = link

        def follow() -> None:
            try:
                link.run()
            except OutputClosed:
                pass  # nobody reads what serve says: end it, as any other command ends
            finally:
                if not link.is_left:
                    self._failed()

        threading.Thread(target=follow, daemon=True).start()


class Link:
    """Follows one Target. Only run() talks to it. The other threads read snapshots, which never change."""

    def __init__(
        self,
        host: str,
        port: int,
        settings: Settings,
        recording: Recording | None,
        say: Callable[[str], None],
        conversions: Conversions,
    ):
        self.target = host, port
        self._address = f"{host}:{port}"
        self._timeout = settings.timeout
        self._elf = settings.elf
        self._zephyr = settings.zephyr
        self._history = settings.history
        self._settings = settings
        self._say = say
        self._conversions = conversions
        self._lock = threading.Lock()
        self._snapshot = Snapshot(address=self._address, recording=recording)
        # The uptime of the last beat of any connection, with the time.monotonic() when it came.
        self._last_beat: tuple[int, float] | None = None
        self._watch = Watch()
        self._connection: socket.socket | None = None
        self._left = threading.Event()

    @property
    def snapshot(self) -> Snapshot:
        return self._snapshot

    def _update(self, change: Callable[[Snapshot], Snapshot]) -> None:
        with self._lock:
            self._snapshot = change(self._snapshot)

    @property
    def is_left(self) -> bool:
        return self._left.is_set()

    def leave(self) -> Recording | None:
        """End the connection, and let run() return. Return the recording that this ended."""
        with self._lock:
            self._left.set()
            recording = self._snapshot.recording
            if self._connection:
                with contextlib.suppress(OSError):  # when it has ended already
                    self._connection.shutdown(socket.SHUT_RDWR)  # wakes up run()
        if recording and recording.is_going_on:
            text = "another target was chosen before the trace was finished"
            return replace(recording, state="failed", error=Reason(text, "another_target_chosen"))
        return None

    def _opened(self, connection: socket.socket) -> None:
        with self._lock:
            self._connection = connection
            if self.is_left:
                raise ConnectionError("another target was chosen")

    def _keep(self, change: Callable[[History], None]) -> None:
        """Write to the history, unless there is none, or it belongs to the next Target already."""
        if self._history:
            with self._history.lock:
                if not self.is_left:
                    change(self._history)

    def run(self) -> None:
        """Stay connected to the Target until leave()."""
        self._keep(lambda history: history.left())
        while not self.is_left:
            try:
                with open_target(*self.target, self._timeout, self._opened) as (hello, messages, connection):
                    self._connected(hello)
                    for message, records in messages:
                        self._received(message, records, connection)
                        self._send_request(connection)
            except (OSError, ProtocolError) as error:
                if not self.is_left:
                    reason = reason_of(error)
                    if isinstance(error, ProtocolError) and not reason.kind:
                        reason = Reason(reason, "bad_message", detail=str(reason))
                    self._disconnected(reason)
            self._left.wait(RETRY_S)

    def _connected(self, hello: Hello) -> None:
        names, elf_error = NO_NAMES, None
        if self._elf:
            try:
                names = read_names(self._elf, hello.build)  # the firmware may be a new one
            except (OSError, ElfError) as error:
                elf_error = reason_of(error)
        now = _now()

        def change(snapshot: Snapshot) -> Snapshot:
            gaps = snapshot.gaps
            if gaps and gaps[-1].end is None:
                gaps = (*gaps[:-1], replace(gaps[-1], end=now))
            return replace(
                snapshot, is_connected=True, error=None, elf_error=elf_error, gaps=gaps,
                reports=Reports(hello, names, now),
            )  # fmt: skip

        self._update(change)
        self._keep(lambda history: history.connected(Origin(self._address, hello)))
        self._say(f"connected to firmware {hello.fw} on {hello.board}")

    def _disconnected(self, error: Reason) -> None:
        before = self._snapshot

        def change(snapshot: Snapshot) -> Snapshot:
            gaps, recording = snapshot.gaps, snapshot.recording
            if snapshot.is_connected:
                # A Snapshot that is connected has the reports of its connection.
                gaps = (*gaps, Gap(cast(Reports, snapshot.reports).time))[-MOST_GAPS:]
            if recording and recording.state in ("requested", "recording"):
                recording = replace(recording, state="failed", error=error)
            return replace(snapshot, is_connected=False, error=error, gaps=gaps, recording=recording)

        self._update(change)
        if before.is_connected or before.error != error:
            self._say(f"not connected: {error}")

    def _reports(self) -> Reports:
        """Return the reports of this connection, which are there from the hello on."""
        return cast(Reports, self._snapshot.reports)

    def _received(self, message: Message, records: list[Message] | bytes, connection: socket.socket) -> None:
        # read_messages() gives each message with what belongs to its own kind, which the casts say.
        now = _now()
        if isinstance(message, Boot):
            reports = self._reports()
            inits = cast(list[Init], records)
            boot = from_messages(now.replace(microsecond=0), reports.hello, message, inits, reports.names.functions)
            self._report(lambda reports: replace(reports, time=now, boot=boot))
        elif isinstance(message, Threads):
            samples = _last_two(self._reports().threads, (message, cast(list[Thread], records)))
            self._report(lambda reports: replace(reports, time=now, threads=samples, threads_time=now))
            self._keep(lambda history: history.add("threads", now, thread_values(compare_samples(*samples))))
        elif isinstance(message, Metrics):
            looks = _last_two(self._reports().metrics, (message, cast(list[Metric], records)))
            report = compare_looks(*looks, self._reports().names.variables)
            falls = self._falls(now, report)
            self._report(lambda reports: replace(reports, time=now, metrics=looks, metrics_time=now, falls=falls))
            self._keep(lambda history: history.add("metrics", now, metric_values(report)))
        elif isinstance(message, Beat):
            restarted: bool | None = False
            if self._reports().beat is None:
                restarted = self._judge_gap(message)
                if restarted:
                    self._watch = Watch()
            self._last_beat = message.uptime_ms, time.monotonic()
            self._report(lambda reports: replace(reports, time=now, beat=message))
            self._keep(lambda history: history.save(now, message.uptime_ms, restarted))
        elif isinstance(message, Trace):
            recording = self._snapshot.recording
            if recording is None or recording.state != "recording":
                raise ProtocolError("the Target sent a trace that nobody asked for")
            self._report(lambda reports: replace(reports, time=now))
            self._keep(lambda history: history.interrupted("recording"))
            connection.settimeout(self._timeout)
            self._convert(message, cast(bytes, records))

    def _report(self, change: Callable[[Reports], Reports]) -> None:
        # Only _received() changes the reports, after the hello.
        self._update(lambda snapshot: replace(snapshot, reports=change(cast(Reports, snapshot.reports))))

    def _falls(self, now: datetime, report: Report) -> dict[tuple[str, int], Fall]:
        # Before the first beat of a connection, nobody knows whether the Target has started again.
        if self._reports().beat is None:
            return {}
        # compare_looks() puts only memories under these sources.
        memories: dict[Hashable, Space | None] = {
            (source, item.id): item.space
            for source in ("heap", "slab")
            for item in cast(list[Memory], report.items.get(source, []))
        }
        # The falls have the keys of the memories.
        return cast(dict[tuple[str, int], Fall], self._watch.look(now.timestamp(), memories))

    def _judge_gap(self, beat: Beat) -> bool | None:
        """Find out from the first beat of a connection whether the Target has started again.

        Return None when there was no beat before.
        """
        if not self._last_beat:
            return None
        uptime, came = self._last_beat
        restarted = has_restarted(uptime / 1000, time.monotonic() - came, beat.uptime_ms / 1000)
        self._update(
            lambda snapshot: replace(
                snapshot, gaps=(*snapshot.gaps[:-1], replace(snapshot.gaps[-1], restarted=restarted))
            )
        )
        return restarted

    def record(self, ms: int) -> None:
        def change(snapshot: Snapshot) -> Snapshot:
            if reason := self._settings.why_not_record(snapshot):
                raise CannotRecord(reason)
            return replace(snapshot, recording=Recording("requested", ms))

        self._update(change)

    def _send_request(self, connection: socket.socket) -> None:
        recording = self._snapshot.recording
        if recording and recording.state == "requested":
            self._update_recording(lambda going: replace(going, state="recording"))
            request_trace(connection, recording.ms, self._timeout)

    def _update_recording(self, change: Callable[[Recording], Recording]) -> None:
        # Only for a Snapshot that has a recording: it is kept once it is there.
        self._update(lambda snapshot: replace(snapshot, recording=change(cast(Recording, snapshot.recording))))

    def _convert(self, trace: Trace, data: bytes) -> None:
        """Convert the trace in another thread, because the Target goes on sending."""
        self._update_recording(lambda going: replace(going, state="converting", lost=trace.lost))
        # Without a source tree of Zephyr, why_not_record() lets nobody ask for a trace.
        zephyr = cast(ZephyrTree, self._zephyr)

        def convert() -> None:
            try:
                events, converted = self._conversions.convert(zephyr, data, trace.address)
            except (OSError, ZephyrTreeError) as error:
                reason = reason_of(error)  # error is gone after this block, also for a lambda
                self._update_recording(lambda going: replace(going, state="failed", error=reason))
            else:
                self._update_recording(lambda going: replace(going, state="ready", events=len(events), data=converted))

        threading.Thread(target=convert, daemon=True).start()


def _last_two[L: (Sample, Look)](looks: tuple[L, L] | None, new: L) -> tuple[L, L]:
    return (looks[1] if looks else (new[0], []), new)


def _now() -> datetime:
    return datetime.now(timezone.utc)
