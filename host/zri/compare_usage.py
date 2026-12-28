"""Finds which threads and heaps use more than before the change of a firmware, and shows it to the user."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from .compare import show_number
from .reason import Reason
from .usage import Usage, show_bytes, show_percent, show_period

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


def compare_usage(old: Usage, new: Usage, limits: UsageLimits) -> UsageComparison:  # noqa: C901
    def memory(name, before, after):
        grown = None not in (before, after) and after - before
        return Change(name, before, after, grown > limits.bytes and grown > before * limits.percent / 100)

    def cpu(name, before, after, is_idle=False):
        known = None not in (before, after)
        return Change(name, before, after, known and not is_idle and after - before > limits.cpu)

    changes = {"cpu": [], "stacks": [], "heaps": [], "sizes": []}
    added, removed, lacking = [], [], []

    def pairs(kind, before, after):
        """Give the pairs of the same name. Remember what is only in one of the two."""
        old_items, new_items = _by_name(before), _by_name(after)
        added.extend(f"{kind} {key[0]}" for key in new_items if key not in old_items)
        removed.extend(f"{kind} {key[0]}" for key in old_items if key not in new_items)
        return [(old_items[key], item) for key, item in new_items.items() if key in old_items]

    if old.threads and new.threads:
        changes["cpu"].append(cpu(LOAD, old.threads.load, new.threads.load))
        for before, after in pairs("thread", old.threads.items, new.threads.items):
            use = old.threads.cpu(before), new.threads.cpu(after)
            changes["cpu"].append(cpu(after.name, *use, is_idle=after.is_idle))
            changes["stacks"].append(memory(after.name, before.used, after.used))
            if before.stack != after.stack:
                changes["sizes"].append(Change(after.name, before.stack, after.stack, False))
    elif old.threads:
        lacking.append("threads")
    if old.heaps and new.heaps:
        for before, after in pairs("heap", old.heaps.items, new.heaps.items):
            changes["heaps"].append(memory(after.name, before.most_used, after.most_used))
    elif old.heaps:
        lacking.append("heaps")

    for found in changes.values():
        found.sort(key=lambda change: (change.increase is None, -(change.increase or 0)))
    return UsageComparison(limits, old, new, **changes, added=added, removed=removed, lacking=lacking)


def _by_name(items):
    """Key each item by its name, and by how many of the same name came before it."""
    seen = Counter()
    found = {}
    for item in items:
        found[item.name, seen[item.name]] = item
        seen[item.name] += 1
    return found


def usage_warnings(old: Usage, new: Usage) -> list[str]:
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
        values = {}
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


def _differs(old_ms, new_ms):
    """Tell whether the times differ by more than both 1 s and 10%."""
    return abs(old_ms - new_ms) > max(1000, old_ms / 10)


def render_usage(comparison: UsageComparison) -> str:
    old, new, limits = comparison.old, comparison.new, comparison.limits
    paragraphs = [[_describe("OLD", old), _describe("NEW", new)]]
    if old.threads and new.threads:
        paragraphs.append(_table("CPU", comparison.cpu, show_percent, _show_points, lambda c: abs(c.increase) >= 0.1))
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


def _describe(title, usage):
    time = f"{usage.time:%Y-%m-%d %H:%M:%S} UTC"
    return (
        f"{title}: firmware {usage.fw} on {usage.board}, Zephyr {usage.zephyr}, taken {time}\n"
        f"     for {show_period(usage)}"
    )


def _show_points(value):
    return f"{float(value):+.1f}"


def _table(
    title: str, changes: list[Change], show: Callable, show_increase: Callable, is_change: Callable = lambda c: c.increase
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
