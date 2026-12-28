"""Turns two looks at the threads of a Target into a table for the user."""

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from .boot import NOT_MEASURABLE
from .compare import show_number
from .protocol import Thread, Threads

Sample = tuple[Threads, list[Thread]]
# In percent. web/src/limits.ts has the same number, and a test compares both.
DEFAULT_STACK_LIMIT = 80


@dataclass(frozen=True)
class Row:
    thread: Thread
    cpu: Fraction | None  # percent of the time between the samples. None: no time has passed

    @property
    def name(self) -> str:
        return self.thread.name or hex(self.thread.id)

    @property
    def stack(self) -> Fraction | None:
        """How much of the stack has been used, in percent, or None when that is not measurable."""
        return None if self.thread.used is None else Fraction(self.thread.used * 100, self.thread.stack)


def compare_samples(before: Sample, after: Sample) -> list[Row]:
    """Return the threads of the later sample. The one that used the CPU most comes first."""
    elapsed = after[0].cycles - before[0].cycles
    rows = [
        Row(thread, Fraction(cycles * 100, elapsed) if elapsed > 0 else None)
        for thread, cycles in cycles_between(before, after)
    ]
    return sorted(rows, key=lambda row: row.cpu or 0, reverse=True)


def cycles_between(before: Sample, after: Sample) -> list[tuple[Thread, int]]:
    """Return the threads of the later sample, each with the cycles that it ran between the samples."""
    cycles = {(thread.id, thread.name): thread.cycles for thread in before[1]}

    def ran(thread: Thread) -> int:
        earlier = cycles.get((thread.id, thread.name), 0)
        if earlier > thread.cycles:  # created again, so it has counted from 0
            earlier = 0
        return thread.cycles - earlier

    return [(thread, ran(thread)) for thread in after[1]]


def thread_table(
    rows: list[Row], lost: int, stack_limit: Fraction, fits: Callable[[str], bool] | None = None
) -> str:
    """Return the table. A stack is low when more than stack_limit percent of it has been used.

    With fits, leave out rows from the end until it accepts the table. The first row always stays.
    """
    shown = len(rows)
    text = _table(rows, shown, lost, stack_limit)
    while fits and shown > 1 and not fits(text):
        shown -= 1
        text = _table(rows, shown, lost, stack_limit)
    return text


def _table(rows: list[Row], shown: int, lost: int, stack_limit: Fraction) -> str:
    low = [row for row in rows if row.stack is not None and row.stack > stack_limit]

    lines = [f"{'CPU':>7}  {'PRIORITY':>8}  {'STACK USED':>16}  {'STACK SIZE':>10}  NAME"]
    for row in rows[:shown]:
        cpu = "-" if row.cpu is None else _percent(row.cpu)
        used = NOT_MEASURABLE if row.stack is None else f"{row.thread.used} ({_percent(row.stack)})"
        mark = "  STACK LOW" if row in low else ""
        lines.append(f"{cpu:>7}  {row.thread.prio:8}  {used:>16}  {row.thread.stack:10}  {row.name}{mark}")

    notes = []
    if shown < len(rows):
        notes.append(f"Not shown: {len(rows) - shown} more. Make the terminal taller to see them.")
    if low:
        names = ", ".join(row.name for row in low)
        notes.append(f"STACK LOW: more than {show_number(stack_limit)}% has been used by {names}")
    if lost:
        notes.append(f"Not recorded: {lost} more. Raise CONFIG_ZRI_THREADS_MAX to record them.")
    return "\n".join(lines + ["", *notes] if notes else lines)


def _percent(value: Fraction) -> str:
    return f"{float(value):.1f}%"
