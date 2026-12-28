"""How much CPU, stack, and heap a Target uses while it runs for some time."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from typing import cast

from .boot import NOT_MEASURABLE
from .metrics import NEEDS, Memory, compare_looks
from .metrics import Look as MetricsLook
from .protocol import Beat, Hello, Message, Messages, Metrics, Threads
from .threads import Sample, cycles_between

IDLE = re.compile(r"idle( \d+)?")  # as Zephyr names the threads that run when no other can


class UsageError(Exception):
    """The Target does not give what was asked for."""


@dataclass(frozen=True)
class ThreadUse:
    name: str
    cycles: int  # while it was measured
    stack: int
    used: int | None  # the most since the boot. None: not measurable

    @property
    def is_idle(self) -> bool:
        return IDLE.fullmatch(self.name) is not None


@dataclass(frozen=True)
class ThreadsUse:
    cycles: int  # of all threads together, idle ones included
    lost: int
    items: tuple[ThreadUse, ...]

    def cpu(self, thread: ThreadUse) -> Fraction | None:
        """Return the percentage of the time, or None when no time has passed."""
        return Fraction(thread.cycles * 100, self.cycles) if self.cycles > 0 else None

    @property
    def load(self) -> Fraction | None:
        """Return the percentage of the time that was not idle, or None when that is not known."""
        idle = [thread.cycles for thread in self.items if thread.is_idle]
        return 100 - Fraction(sum(idle) * 100, self.cycles) if idle and self.cycles > 0 else None


@dataclass(frozen=True)
class HeapUse:
    """In bytes. None: not measured."""

    name: str
    most_used: int | None  # since the boot
    size: int | None


@dataclass(frozen=True)
class HeapsUse:
    full: bool  # Zephyr's list of heaps is full, so that there may be more
    items: tuple[HeapUse, ...]


@dataclass(frozen=True)
class Usage:
    time: datetime  # in UTC
    fw: str
    board: str
    zephyr: str
    start_ms: int  # since the boot
    end_ms: int
    threads: ThreadsUse | None  # None: the firmware does not report them
    heaps: HeapsUse | None


@dataclass(frozen=True)
class Look:
    """What the Target reported after one beat."""

    uptime_ms: int
    threads: Sample | None
    metrics: MetricsLook | None


def looks(messages: Messages) -> Iterator[Look]:
    """Give the look after each beat. The reports before the first beat tell which ones follow every beat."""
    kinds: set[type[Message]] = set()
    reports: dict[type[Message], tuple[Message, list[Message] | bytes]] = {}
    beat = None
    for message, records in messages:
        if isinstance(message, Beat):
            if beat is None:
                kinds = set(reports)
            beat, reports = message, {}
        elif isinstance(message, (Threads, Metrics)):
            reports[type(message)] = message, records
        if beat and set(reports) == kinds:
            # read_messages() gives each report with the records of its own kind, which the casts say.
            threads = cast(Sample | None, reports.get(Threads))
            yield Look(beat.uptime_ms, threads, cast(MetricsLook | None, reports.get(Metrics)))


def wait_for(looks: Iterator[Look], seconds: float, from_seconds: float | None) -> tuple[Look, Look]:
    """Return the looks at the start and at the end. Both are timed by the clock of the Target."""
    first = next(looks)
    if not first.threads and not _reports_heaps(first):
        raise UsageError(
            "the firmware reports neither its threads nor its heaps. Build it with CONFIG_ZRI_THREADS=y, or with "
            f"CONFIG_ZRI_METRICS=y, {NEEDS['heap']}."
        )
    if from_seconds is not None:
        if first.uptime_ms > from_seconds * 1000:
            raise UsageError(
                f"the firmware has already been up for {first.uptime_ms / 1000:.1f} s, which is after "
                f"--from {from_seconds:g}. Restart it, or choose a later time."
            )
        while first.uptime_ms < from_seconds * 1000:
            first = next(looks)
    return first, next(look for look in looks if look.uptime_ms >= first.uptime_ms + seconds * 1000)


def _reports_heaps(look: Look) -> bool:
    return look.metrics is not None and "heap" in look.metrics[0].sources


def from_looks(time: datetime, hello: Hello, start: Look, end: Look, names: Mapping[int, str]) -> Usage:
    """Return the use between two looks. What has no name of its own gets that of its variable."""
    threads = heaps = None
    if start.threads and end.threads:
        announced = end.threads[0]
        threads = ThreadsUse(
            max(0, announced.cycles - start.threads[0].cycles),
            announced.lost,
            tuple(
                ThreadUse(thread.name or names.get(thread.id, hex(thread.id)), cycles, thread.stack, thread.used)
                for thread, cycles in cycles_between(start.threads, end.threads)
            ),
        )
    if _reports_heaps(end):
        metrics = cast(MetricsLook, end.metrics)  # there is one when it reports heaps
        report = compare_looks(metrics, metrics, names)
        heaps = HeapsUse(
            report.heaps_full,
            tuple(
                HeapUse(heap.name, heap.most_used, None if heap.space is None else heap.space.size)
                for heap in cast(list[Memory], report.items["heap"])  # compare_looks() puts only Memory there
            ),
        )
    return Usage(time, hello.fw, hello.board, hello.zephyr, start.uptime_ms, end.uptime_ms, threads, heaps)


def report(usage: Usage) -> str:
    parts = [f"Measured for {show_period(usage)}"]
    notes = []
    if usage.threads:
        threads = usage.threads
        rows = sorted(threads.items, key=lambda thread: thread.cycles, reverse=True)
        parts.append(
            "\n".join(
                [f"{'CPU':>7}  {'STACK MOST USED':>16}  {'STACK SIZE':>10}  THREAD"]
                + [
                    f"{show_percent(threads.cpu(row)):>7}  {_part(row.used, row.stack):>16}  {row.stack:10}  {row.name}"
                    for row in rows
                ]
                + [f"{show_percent(threads.load):>7}  {'':16}  {'':10}  (all but idle)"]
            )
        )
        if threads.lost:
            notes.append(f"Not recorded: {threads.lost} more threads. Raise CONFIG_ZRI_THREADS_MAX to record them.")
    else:
        notes.append("Not collected: threads. They need CONFIG_ZRI_THREADS=y (not possible on native_sim).")
    if usage.heaps:
        heap_rows = [
            f"{_part(heap.most_used, heap.size):>16}  {show_bytes(heap.size):>14}  {heap.name}"
            for heap in usage.heaps.items
        ]
        parts.append("\n".join([f"{'HEAP MOST USED':>16}  {'SIZE':>14}  NAME", *(heap_rows or [f"{'none':>16}"])]))
        if usage.heaps.full:
            notes.append("There may be more heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE until this note is gone.")
    else:
        notes.append(f"Not collected: heap. It needs CONFIG_ZRI_METRICS=y, {NEEDS['heap']}.")
    if notes:
        parts.append("\n".join(notes))
    return "\n\n".join(parts)


def show_period(usage: Usage) -> str:
    start, end = usage.start_ms / 1000, usage.end_ms / 1000
    return f"{end - start:.1f} s, from {start:.1f} s after the boot"


def show_percent(value: Fraction | None) -> str:
    return "-" if value is None else f"{float(value):.1f}%"


def show_bytes(value: int | None) -> str:
    return NOT_MEASURABLE if value is None else str(value)


def _part(used: int | None, size: int | None) -> str:
    return f"{used} ({used * 100 / size:.1f}%)" if used is not None and size else show_bytes(used)
