"""Finds which threads and heaps use more than before the change of a firmware, and shows it to the user."""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from typing import cast

from .compare import show_number
from .reason import Reason
from .usage import HeapUse, ThreadUse, Usage, show_bytes, show_percent, show_period

LOAD = "(all but idle)"
# What a comparison allows at first, with DEFAULT_LIMIT_PERCENT of compare.py. web/src/limits.ts has the same numbers.
DEFAULT_LIMIT_BYTES = 128
DEFAULT_LIMIT_CPU = 1  # points


@dataclass(frozen=True)
class UsageLimits:
    percent: Fraction  # of memory, together with bytes
    bytes: Fraction
    cpu: Fraction  # points


@dataclass(frozen=True)
class Change:
    """The use of one thread or heap in both firmwares. None: not known."""

    name: str
    old: Fraction | int | None
    new: Fraction | int | None
    worse: bool

    @property
    def increase(self) -> Fraction | int | None:
        return None if self.old is None or self.new is None else self.new - self.old


@dataclass(frozen=True)
class UsageComparison:
    limits: UsageLimits
    old: Usage
    new: Usage
    cpu: list[Change]  # the largest increase first, and what cannot be compared last
    stacks: list[Change]
    heaps: list[Change]
    sizes: list[Change]  # of stacks. That of a heap also changes with the number of its allocations
    added: list[str]
    removed: list[str]
    lacking: list[str]  # what only the old result has, so that nothing can be said about it

    @property
    def worse(self) -> list[tuple[str, Change]]:
        kinds = ("CPU", self.cpu), ("stack", self.stacks), ("heap", self.heaps)
        return [(kind, change) for kind, changes in kinds for change in changes if change.worse]


def compare_usage(old: Usage, new: Usage, limits: UsageLimits) -> UsageComparison:
    found = _Found()
    _compare_threads(found, old, new, limits)
    _compare_heaps(found, old, new, limits)
    for changes in (found.cpu, found.stacks, found.heaps, found.sizes):
        changes.sort(key=lambda change: (change.increase is None, -(change.increase or 0)))
    return UsageComparison(limits, old, new, **vars(found))


@dataclass
class _Found:
    """What compare_usage() has found so far. The fields are those of UsageComparison."""

    cpu: list[Change] = field(default_factory=list)
    stacks: list[Change] = field(default_factory=list)
    heaps: list[Change] = field(default_factory=list)
    sizes: list[Change] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    lacking: list[str] = field(default_factory=list)


def _compare_threads(found: _Found, old: Usage, new: Usage, limits: UsageLimits) -> None:
    if old.threads and new.threads:
        found.cpu.append(_cpu_change(LOAD, old.threads.load, new.threads.load, limits))
        for before, after in _pairs(found, "thread", old.threads.items, new.threads.items):
            use = old.threads.cpu(before), new.threads.cpu(after)
            found.cpu.append(_cpu_change(after.name, *use, limits, is_idle=after.is_idle))
            found.stacks.append(_memory_change(after.name, before.used, after.used, limits))
            if before.stack != after.stack:
                found.sizes.append(Change(after.name, before.stack, after.stack, False))
    elif old.threads:
        found.lacking.append("threads")


def _compare_heaps(found: _Found, old: Usage, new: Usage, limits: UsageLimits) -> None:
    if old.heaps and new.heaps:
        for old_heap, new_heap in _pairs(found, "heap", old.heaps.items, new.heaps.items):
            found.heaps.append(_memory_change(new_heap.name, old_heap.most_used, new_heap.most_used, limits))
    elif old.heaps:
        found.lacking.append("heaps")


def _pairs[T: (ThreadUse, HeapUse)](
    found: _Found, kind: str, before: Iterable[T], after: Iterable[T]
) -> list[tuple[T, T]]:
    """Give the pairs of the same name. Remember what is only in one of the two."""
    old_items, new_items = _by_name(before), _by_name(after)
    found.added.extend(f"{kind} {key[0]}" for key in new_items if key not in old_items)
    found.removed.extend(f"{kind} {key[0]}" for key in old_items if key not in new_items)
    return [(old_items[key], item) for key, item in new_items.items() if key in old_items]


# The casts: mypy does not see that "None not in" leaves only numbers. A growth above the limit has a number before.
def _memory_change(name: str, before: int | None, after: int | None, limits: UsageLimits) -> Change:
    grown = None not in (before, after) and cast(int, after) - cast(int, before)
    return Change(name, before, after, grown > limits.bytes and grown > cast(int, before) * limits.percent / 100)


def _cpu_change(
    name: str, before: Fraction | None, after: Fraction | None, limits: UsageLimits, is_idle: bool = False
) -> Change:
    known = None not in (before, after)
    worse = known and not is_idle and cast(Fraction, after) - cast(Fraction, before) > limits.cpu
    return Change(name, before, after, worse)


def _by_name[T: (ThreadUse, HeapUse)](items: Iterable[T]) -> dict[tuple[str, int], T]:
    """Key each item by its name, and by how many of the same name came before it."""
    seen: Counter[str] = Counter()
    found = {}
    for item in items:
        found[item.name, seen[item.name]] = item
        seen[item.name] += 1
    return found


def usage_warnings(old: Usage, new: Usage) -> list[Reason]:
    """Return why the comparison may mislead."""
    found = []
    if old.board != new.board:
        text = f"the boards differ: {old.board} and {new.board}"
        found.append(Reason(text, "boards_differ", old=old.board, new=new.board))
    if _differs(old.end_ms - old.start_ms, new.end_ms - new.start_ms) or _differs(old.start_ms, new.start_ms):
        text = (
            f"OLD was measured for {show_period(old)}, but NEW for {show_period(new)}. "
            "Use the same --from and --seconds for both."
        )
        values: dict[str, str] = {}
        for title, usage in (("old", old), ("new", new)):
            values[f"{title}_seconds"] = f"{(usage.end_ms - usage.start_ms) / 1000:.1f}"
            values[f"{title}_start"] = f"{usage.start_ms / 1000:.1f}"
        found.append(Reason(text, "periods_differ", **values))
    for title, usage in (("OLD", old), ("NEW", new)):
        if usage.threads and usage.threads.lost:
            text = f"{title} lacks threads: {usage.threads.lost}. Raise CONFIG_ZRI_THREADS_MAX."
            found.append(Reason(text, "threads_lost", title=title, count=usage.threads.lost))
        if usage.heaps and usage.heaps.full:
            text = f"{title} may lack heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE."
            found.append(Reason(text, "heaps_lacking", title=title))
    return found


def _differs(old_ms: int, new_ms: int) -> bool:
    """Tell whether the times differ by more than both 1 s and 10%."""
    return abs(old_ms - new_ms) > max(1000, old_ms / 10)


def render_usage(comparison: UsageComparison) -> str:
    old, new, limits = comparison.old, comparison.new, comparison.limits
    paragraphs = [[_describe("OLD", old), _describe("NEW", new)]]
    if old.threads and new.threads:
        paragraphs.append(_table("CPU", comparison.cpu, show_percent, _show_points, _shows_points))
        paragraphs.append(_table("STACK MOST USED, BYTES", comparison.stacks, show_bytes, "{:+}".format))
    if old.heaps and new.heaps:
        paragraphs.append(_table("HEAP MOST USED, BYTES", comparison.heaps, show_bytes, "{:+}".format))
    for title, rows in (
        ("Stack size changed:", [f"  {c.name}: {c.old} -> {c.new}" for c in comparison.sizes]),
        ("Added:", [f"  {name}" for name in comparison.added]),
        ("Removed:", [f"  {name}" for name in comparison.removed]),
    ):
        if rows:
            paragraphs.append([title, *rows])

    memory = f"{show_number(limits.percent)}% and {show_number(limits.bytes)} bytes"
    allowed = f"allowed (CPU: {show_number(limits.cpu)} points, memory: {memory})"
    if comparison.worse:
        names = ", ".join(f"{kind} of {change.name}" if kind != "heap" else change.name for kind, change in comparison.worse)
        paragraphs.append([f"USES MORE than {allowed}: {names}"])
    elif not comparison.lacking:
        paragraphs.append([f"Nothing uses more than {allowed}."])
    return "\n\n".join("\n".join(lines) for lines in paragraphs)


def _describe(title: str, usage: Usage) -> str:
    time = f"{usage.time:%Y-%m-%d %H:%M:%S} UTC"
    return (
        f"{title}: firmware {usage.fw} on {usage.board}, Zephyr {usage.zephyr}, taken {time}\n"
        f"     for {show_period(usage)}"
    )


def _show_points(value: Fraction | int) -> str:
    return f"{float(value):+.1f}"


def _shows_points(change: Change) -> bool:
    return abs(cast(Fraction, change.increase)) >= 0.1  # _table() asks only when there is an increase


def _table(
    title: str,
    changes: list[Change],
    # Any parameters: each table passes the function for its own kind of value, int or Fraction, as show.
    show: Callable[..., str],
    show_increase: Callable[[Fraction | int], str],
    is_change: Callable[[Change], object] = lambda c: c.increase,
) -> list[str]:
    """Return the rows of what changed, and only the number of the others."""
    rows = [f"{'OLD':>14}  {'NEW':>14}  {'DIFFERENCE':>10}  {title}"]
    same = 0
    for change in changes:
        if change.increase is not None and not change.worse and not is_change(change):
            same += 1
            continue
        increase = "" if change.increase is None else show_increase(change.increase)
        note = "  cannot be compared" if change.increase is None else "  MORE" if change.worse else ""
        rows.append(f"{show(change.old):>14}  {show(change.new):>14}  {increase:>10}  {change.name}{note}")
    return rows + [f"{'':14}  {'':14}  {'':10}  about the same: {same}"] if same else rows
