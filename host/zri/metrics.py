"""Compares two looks at the metrics that Zephyr itself collects, and shows them to the user."""

import collections
from bisect import bisect_left
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import count
from typing import cast

from .boot import NOT_MEASURABLE
from .falling import Space
from .protocol import Metric, Metrics
from .reason import Reason

Look = tuple[Metrics, list[Metric]]
Values = list[tuple[str, int | None]]
Table = tuple[str, list[str]]  # the header and the rows

# What the firmware must be built with. CONFIG_ZRI_METRICS turns on the rest.
NEEDS = {
    "cpu": Reason("CONFIG_THREAD_RUNTIME_STATS=y (not possible on native_sim)", "needs_cpu"),
    "heap": Reason("CONFIG_SYS_HEAP_RUNTIME_STATS=y and CONFIG_SYS_HEAP_ARRAY_SIZE above 0", "needs_heap"),
    "slab": "CONFIG_OBJ_CORE=y",
    "stats": "CONFIG_STATS=y",
    "net": Reason("CONFIG_NET_STATISTICS=y and CONFIG_NET_STATISTICS_USER_API=y", "needs_net"),
}


@dataclass(frozen=True)
class Load:
    cpu: int
    percent: Fraction | None  # of the time between the looks. None: not known


@dataclass(frozen=True)
class Memory:
    """A heap or a memory slab, in bytes. None: not measured."""

    id: int
    name: str
    used: int | None
    free: int | None
    most_used: int | None

    @property
    def space(self) -> Space | None:
        return None if self.used is None or self.free is None else Space(self.free, self.used + self.free)


@dataclass(frozen=True)
class Counter:
    name: str
    value: int | None  # None: not measured
    change: int | None  # since the look before. None: not known


@dataclass(frozen=True)
class Group:
    """The values that belong together, such as those of one network interface."""

    id: int
    name: str
    counters: list[Counter]


Item = Load | Memory | Group


@dataclass(frozen=True)
class Report:
    items: dict[str, list[Item]]  # by source. A source that the firmware does not collect is not there
    lost_slabs: int
    heaps_full: bool


def compare_looks(before: Look, after: Look, names: Mapping[int, str]) -> Report:
    """Return what the later look shows. The names of heaps and slabs are looked up by their address."""
    announced = after[0]
    old = _join(before)
    items: dict[str, list[Item]] = {source: [] for source in NEEDS if source in announced.sources}
    for key, values in _join(after).items():
        source, id, name = key
        if source not in items:
            continue
        earlier = old.get(key, {})
        item: Item
        if source == "cpu":
            item = Load(id, _load(earlier, values))
        elif source in ("heap", "slab"):
            name = names.get(id, hex(id))
            item = Memory(id, name, values.get("allocated"), values.get("free"), values.get("max"))
        else:
            counters = [Counter(key, value, _change(earlier.get(key), value)) for key, value in values.items()]
            item = Group(id, name or f"{source} {id:#x}", counters)
        items[source].append(item)
    return Report(items, announced.lost, announced.heaps_full)


def _join(look: Look) -> dict[tuple[str, int, str | None], dict[str, int | None]]:
    """Return the values by source, ID, and name. What has many values takes several messages."""
    joined: dict[tuple[str, int, str | None], Values] = {}
    for metric in look[1]:
        joined.setdefault((metric.source, metric.id, metric.name), []).extend(metric.values)
    return {key: _tell_apart(values) for key, values in joined.items()}


def _tell_apart(values: Values) -> dict[str, int | None]:
    """Number the values of the same name in the order they came: "reads (1)", "reads (2)"."""
    times = collections.Counter(name for name, _ in values)
    numbered = {name: _numbered(name, times) for name in times if times[name] > 1}
    return {next(numbered[name]) if name in numbered else name: value for name, value in values}


def _numbered(name: str, taken: collections.Counter[str]) -> Iterator[str]:
    names = (f"{name} ({number})" for number in count(1))
    return (new for new in names if new not in taken)


def _load(old: Mapping[str, int | None], new: Mapping[str, int | None]) -> Fraction | None:
    try:
        # A value that was not measured is None, and the subtraction raises the TypeError that is caught here.
        busy = cast(int, new["busy"]) - cast(int, old["busy"])
        total = cast(int, new["total"]) - cast(int, old["total"])
    except (KeyError, TypeError):  # new since the look before, or not measured
        return None
    return Fraction(busy * 100, total) if total > 0 else None


def _change(old: int | None, new: int | None) -> int | None:
    return None if old is None or new is None else new - old


def render(report: Report, fits: Callable[[str], bool] | None = None) -> str:
    """Return a table for each source, and the notes.

    With fits, cut the longest tables to the same number of rows, the highest that it accepts. One row always stays.
    """
    # compare_looks() puts only one kind of item under each source, which the casts say.
    makers: dict[str, Callable[[list[Item]], Table]] = {
        "cpu": lambda items: _cpu_table(cast(list[Load], items)),
        "heap": lambda items: _memory_table("HEAP BYTES USED", cast(list[Memory], items)),
        "slab": lambda items: _memory_table("SLAB BYTES USED", cast(list[Memory], items)),
        "stats": lambda items: _counter_table("STATS", cast(list[Group], items), hides_zero=False),
        "net": lambda items: _counter_table("NETWORK", cast(list[Group], items), hides_zero=True),
    }
    tables = {source: makers[source](items) for source, items in report.items.items()}
    notes = [f"Not collected: {source}. It needs {need}." for source, need in NEEDS.items()
             if source not in report.items]  # fmt: skip
    if report.lost_slabs:
        notes.append(f"Not recorded: {report.lost_slabs} more slabs. Raise CONFIG_ZRI_METRICS_SLABS_MAX to record them.")
    if report.heaps_full:
        notes.append("There may be more heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE until this note is gone.")

    longest = max((len(rows) for _, rows in tables.values()), default=0)
    text = _text(tables, notes, longest)
    if fits is None or longest <= 1 or fits(text):
        return text
    limit = bisect_left(range(1, longest), True, key=lambda limit: not fits(_text(tables, notes, limit)))
    return _text(tables, notes, max(limit, 1))


def _text(tables: Mapping[str, Table], notes: list[str], limit: int) -> str:
    parts = ["\n".join([header, *rows[:limit]]) for header, rows in tables.values()]
    cut = [f"{len(rows) - limit} more of {source}" for source, (_, rows) in tables.items() if len(rows) > limit]
    if cut:
        notes = [f"Not shown: {', '.join(cut)}. Make the terminal taller to see them.", *notes]
    if notes:
        parts.append("\n".join(notes))
    return "\n\n".join(parts)


def _cpu_table(loads: list[Load]) -> Table:
    rows = [f"{'-' if load.percent is None else _percent(load.percent):>20}  {load.cpu}" for load in loads]
    return _table(f"{'CPU LOAD':>20}  CPU", rows)


def _memory_table(title: str, memories: list[Memory]) -> Table:
    def show_use(memory: Memory) -> str:
        size = None if memory.used is None or memory.free is None else memory.used + memory.free
        if size and memory.used is not None:  # there is no size without it
            return f"{memory.used} ({_percent(Fraction(memory.used * 100, size))})"
        return _show(memory.used)

    rows = [f"{show_use(m):>20}  {_show(m.free):>12}  {_show(m.most_used):>14}  {m.name}" for m in memories]
    return _table(f"{title:>20}  {'FREE':>12}  {'MOST USED':>14}  NAME", rows)


def _counter_table(title: str, groups: list[Group], hides_zero: bool) -> Table:
    rows = []
    for group in groups:
        shown = [counter for counter in group.counters if counter.value or not hides_zero]
        for counter in shown:
            change = "-" if counter.change is None else f"{counter.change:+}"
            rows.append(f"{_show(counter.value):>20}  {change:>12}  {group.name}: {counter.name}")
        if len(shown) < len(group.counters):
            rows.append(f"{'':>20}  {'':>12}  {group.name}: {len(group.counters) - len(shown)} more are 0")
    return _table(f"{title:>20}  {'CHANGE':>12}  NAME", rows)


def _table(header: str, rows: list[str]) -> Table:
    return header, rows or [f"{'none':>20}"]


def _show(value: int | None) -> str:
    return NOT_MEASURABLE if value is None else str(value)


def _percent(value: Fraction) -> str:
    return f"{float(value):.1f}%"
