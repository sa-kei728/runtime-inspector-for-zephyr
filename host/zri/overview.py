"""What matters about the Target at a glance, as data: for the terminal screen and the window.

The page in the browser gets the same from the answers of api.py, and shares the reasons with it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from fractions import Fraction

from .backend import Gap, Reports, Snapshot
from .falling import Fall
from .metrics import NEEDS, Load, Memory, Report, compare_looks
from .protocol import Hello
from .reason import Reason
from .threads import DEFAULT_STACK_LIMIT, Row, compare_samples

KEPT = timedelta(minutes=10)  # of the trend, as long as that of the page in the browser
MOST_THREADS = 7  # that are shown
MOST_MEMORIES = 5
FULL = 80  # percent. Above it, a share gets the color of a warning.
SIMULATORS = ("native_sim", "qemu_")  # how the names of their boards begin


@dataclass(frozen=True)
class LowStack:
    name: str
    share: Fraction  # in percent
    used: int
    size: int


@dataclass(frozen=True)
class FallingMemory:
    name: str
    since: float  # in seconds since 1970
    free: int
    seconds_left: float | None  # None: nearly used up, and it does not come back


@dataclass(frozen=True)
class Restarted:
    count: int
    start: datetime  # of the last time without data
    end: datetime | None


@dataclass(frozen=True)
class NoNames:
    why: Reason


Warning = LowStack | FallingMemory | Restarted | NoNames


@dataclass(frozen=True)
class NotCollected:
    """The firmware sends metrics, but not these."""

    needs: str


Missing = Reason | NotCollected


@dataclass(frozen=True)
class NamedMemory:
    source: str  # heap or slab
    memory: Memory
    is_falling: bool

    @property
    def share(self) -> Fraction | None:
        """How much of it is in use, in percent. None: not measured."""
        space = self.memory.space
        return Fraction((space.size - space.free) * 100, space.size) if space and space.size else None


@dataclass(frozen=True)
class Overview:
    state: str  # no_target, disconnected, connected, or recording
    address: str | None
    error: Reason | None  # why there is no connection
    hello: Hello | None
    uptime_ms: int | None
    time: datetime | None  # when the Target sent something last
    warnings: tuple[Warning, ...]
    # Each list is empty when its reason is there.
    loads: list[Load]
    no_loads: Missing | None
    threads: list[Row]  # the one that used the CPU most comes first
    no_threads: Missing | None
    memories: list[NamedMemory]  # the fullest comes first
    no_memories: tuple[Missing, ...]

    @property
    def is_simulator(self) -> bool:
        return bool(self.hello and self.hello.board.startswith(SIMULATORS))

    @property
    def is_stale(self) -> bool:
        return self.address is not None and self.state != "connected"


def overview_of(snapshot: Snapshot) -> Overview:
    reports = snapshot.reports
    report = _report(reports)
    threads = compare_samples(*reports.threads) if reports and reports.threads else []
    memories = _memories(report, reports.falls if reports else {})
    return Overview(
        state=state_of(snapshot),
        address=snapshot.address,
        error=snapshot.error,
        hello=reports.hello if reports else None,
        uptime_ms=reports.beat.uptime_ms if reports and reports.beat else None,
        time=reports.time if reports else None,
        warnings=(
            *_low_stacks(threads),
            *_falling(report, reports.falls if reports else {}),
            *_restarted(snapshot.gaps),
            *([NoNames(snapshot.elf_error)] if snapshot.elf_error else []),
        ),
        loads=[item for item in report.items.get("cpu", []) if isinstance(item, Load)] if report else [],
        no_loads=_why_no(("cpu",), report, snapshot)[0] if not (report and report.items.get("cpu")) else None,
        threads=threads,
        no_threads=None if threads else why_missing(snapshot, "CONFIG_ZRI_THREADS=y"),
        memories=memories,
        no_memories=() if memories else _why_no(("heap", "slab"), report, snapshot),
    )


def state_of(snapshot: Snapshot) -> str:
    if snapshot.address is None:
        return "no_target"
    if not snapshot.is_connected:
        return "disconnected"
    recording = snapshot.recording
    return "recording" if recording and recording.state in ("requested", "recording") else "connected"


def why_missing(snapshot: Snapshot, option: str) -> Reason:
    """Return why the reports lack what the firmware sends when it is built with the option."""
    # A Target sends all that it reports before its first beat.
    if snapshot.reports and snapshot.reports.beat:
        return lacks(option)
    if snapshot.address is None:
        return Reason("no target has been chosen", "no_target_chosen")
    return snapshot.error or Reason("the Target has not sent this yet", "not_sent_yet")


def lacks(option: str) -> Reason:
    text = f"the firmware does not report this. Build it with {option}."
    return Reason(text, "lacks_option", option=option)


def _report(reports: Reports | None) -> Report | None:
    if not reports or not reports.metrics:
        return None
    return compare_looks(*reports.metrics, reports.names.variables)


def _why_no(sources: Sequence[str], report: Report | None, snapshot: Snapshot) -> tuple[Missing, ...]:
    if not report:
        return (why_missing(snapshot, "CONFIG_ZRI_METRICS=y"),)
    return tuple(NotCollected(NEEDS[source]) for source in sources if not report.items.get(source))


def _memories(report: Report | None, falls: Mapping[tuple[str, int], Fall]) -> list[NamedMemory]:
    found = [NamedMemory(source, memory, (source, memory.id) in falls) for source, memory in _heaps_and_slabs(report)]
    return sorted(found, key=lambda each: -1 if each.share is None else each.share, reverse=True)


def _heaps_and_slabs(report: Report | None) -> list[tuple[str, Memory]]:
    items = report.items if report else {}
    return [
        (source, item) for source in ("heap", "slab") for item in items.get(source, []) if isinstance(item, Memory)
    ]


def _low_stacks(threads: list[Row]) -> list[LowStack]:
    return [
        LowStack(row.name, row.stack, row.thread.used, row.thread.stack)
        for row in threads
        if row.stack is not None and row.thread.used is not None and row.stack > DEFAULT_STACK_LIMIT
    ]


def _falling(report: Report | None, falls: Mapping[tuple[str, int], Fall]) -> list[FallingMemory]:
    found = []
    for source, memory in _heaps_and_slabs(report):
        fall = falls.get((source, memory.id))
        if fall and memory.free is not None:
            found.append(FallingMemory(memory.name, fall.since, memory.free, fall.seconds_left(memory.free)))
    return found


def _restarted(gaps: Sequence[Gap]) -> list[Restarted]:
    restarts = [gap for gap in gaps if gap.restarted]
    return [Restarted(len(restarts), restarts[-1].start, restarts[-1].end)] if restarts else []


@dataclass(frozen=True)
class Point:
    time: datetime
    loads: dict[int, Fraction]  # in percent, by CPU


class Trend:
    """The load of the CPUs in the last minutes. Times without data divide it into parts."""

    def __init__(self) -> None:
        self._address: str | None = None
        self._parts: list[list[Point]] = []

    def add(self, snapshot: Snapshot, overview: Overview) -> None:
        """Take in what is new. Call it at least as often as the Target reports."""
        if snapshot.address != self._address:
            self._address, self._parts = snapshot.address, []
        time = snapshot.reports.metrics_time if snapshot.reports else None
        last = self._parts[-1][-1].time if self._parts else None
        if time is None or not overview.loads or (last and time <= last):
            return
        loads = {load.cpu: load.percent for load in overview.loads if load.percent is not None}
        if last is None or any(last <= gap.start < time for gap in snapshot.gaps):
            self._parts.append([])
        self._parts[-1].append(Point(time, loads))
        kept = ([point for point in part if point.time >= time - KEPT] for part in self._parts)
        self._parts = [part for part in kept if part]

    def parts(self, cpu: int) -> list[list[tuple[datetime, Fraction]]]:
        """Return the points of the CPU. Only those of one part belong on one line."""
        parts = ([(point.time, point.loads[cpu]) for point in part if cpu in point.loads] for part in self._parts)
        return [part for part in parts if part]
