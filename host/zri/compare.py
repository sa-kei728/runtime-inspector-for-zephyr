"""Finds what got slower between two boots, and shows it to the user."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from typing import cast

from .boot import show_ms, show_step
from .measurement import Measurement, Step
from .reason import Reason

# What a comparison allows at first. web/src/limits.ts has the same numbers, and a test compares both.
DEFAULT_LIMIT_PERCENT = 10  # also for the use of memory
DEFAULT_LIMIT_MS = 1


@dataclass(frozen=True)
class Limits:
    """A time is slower when it grew by more than both. They are exact, as the times are."""

    percent: Fraction
    ms: Fraction


@dataclass(frozen=True)
class Change:
    """A time in both boots, in ms. None: not known."""

    name: str
    old: Fraction | None
    new: Fraction | None

    @property
    def increase(self) -> Fraction | None:
        return None if self.old is None or self.new is None else self.new - self.old

    def is_slower(self, limits: Limits) -> bool:
        """An increase from 0 is more than every percentage. What is not known is not slower."""
        if self.increase is None:
            return False
        old = cast(Fraction, self.old)  # known, as the increase is
        return self.increase > limits.ms and self.increase > old * limits.percent / 100


@dataclass(frozen=True)
class Comparison:
    limits: Limits
    old: Measurement
    new: Measurement
    changed: list[Change]  # the largest slowdown first
    same_time: int
    not_comparable: list[Change]
    added: list[Step]
    removed: list[Step]
    results: list[tuple[Step, Step]]
    reached: list[Change]  # main() and ready

    @property
    def slower(self) -> list[Change]:
        return [change for change in self.changed + self.reached if change.is_slower(self.limits)]

    @property
    def no_longer_ready(self) -> bool:
        return self.old.ready is not None and self.new.ready is None

    @property
    def is_worse(self) -> bool:
        return bool(self.slower) or self.no_longer_ready


def compare(old: Measurement, new: Measurement, limits: Limits) -> Comparison:
    old_steps, new_steps = _by_identity(old.steps), _by_identity(new.steps)
    both = [(old_steps[key], step) for key, step in new_steps.items() if key in old_steps]
    times = [Change(after.name, old.step_ms(before), new.step_ms(after)) for before, after in both]
    return Comparison(
        limits=limits,
        old=old,
        new=new,
        # The cast: only times with an increase are sorted.
        changed=sorted((t for t in times if t.increase), key=lambda t: cast(Fraction, t.increase), reverse=True),
        same_time=sum(t.increase == 0 for t in times),
        not_comparable=[t for t in times if t.increase is None],
        added=[step for key, step in new_steps.items() if key not in old_steps],
        removed=[step for key, step in old_steps.items() if key not in new_steps],
        results=[(before, after) for before, after in both if before.result != after.result],
        reached=[
            Change("main()", old.reached_ms(old.main), new.reached_ms(new.main)),
            Change("ready", old.reached_ms(old.ready), new.reached_ms(new.ready)),
        ],
    )


def limit(value: str | float) -> Fraction:
    """Return a limit as the user wrote it, or raise ValueError when it is not a number of at least 0."""
    # For up to 15 digits, repr() gives the number that the user typed. The float itself only comes close.
    exact = Fraction(repr(float(value)))
    if exact < 0:
        raise ValueError(f"less than 0: {value}")
    return exact


def _by_identity(steps: Iterable[Step]) -> dict[tuple[str, str | None, int], Step]:
    """Key each step by its function, its device, and how many of the same ran before it."""
    seen: Counter[tuple[str, str | None]] = Counter()
    found = {}
    for step in steps:
        same = step.function, step.device
        found[(*same, seen[same])] = step
        seen[same] += 1
    return found


def warnings(old: Measurement, new: Measurement) -> list[Reason]:
    """Return why the comparison may mislead."""
    found = []
    if old.board != new.board:
        text = f"the boards differ: {old.board} and {new.board}"
        found.append(Reason(text, "boards_differ", old=old.board, new=new.board))
    for title, boot in (("OLD", old), ("NEW", new)):
        if boot.lost:
            text = f"{title} lacks steps that were not recorded: {boot.lost}. Raise CONFIG_ZRI_BOOT_RECORDS."
            found.append(Reason(text, "steps_lost", title=title, count=boot.lost))
    if old.origin is not None and new.origin is not None and _origin_identity(old) != _origin_identity(new):
        text = (
            f"main() and ready are counted from {_show_origin(old)} of OLD, but from {_show_origin(new)} of NEW."
            " Do not rely on how much they differ."
        )
        values: dict[str, str | int] = {
            "old_step": old.origin + 1,
            "old_name": old.steps[old.origin].name,
            "new_step": new.origin + 1,
            "new_name": new.steps[new.origin].name,
        }
        found.append(Reason(text, "origins_differ", **values))
    return found


def _origin_identity(boot: Measurement) -> tuple[str, str | None, int]:
    return list(_by_identity(boot.steps))[cast(int, boot.origin)]  # the caller has checked that there is one


def _show_origin(boot: Measurement) -> str:
    origin = cast(int, boot.origin)  # the caller has checked that there is one
    return f"step {origin + 1} ({boot.steps[origin].name})"


def render(comparison: Comparison) -> str:
    old, new, limits = comparison.old, comparison.new, comparison.limits
    slower = comparison.slower

    def table(title: str, changes: list[Change]) -> list[str]:
        rows = [f"{'OLD':>14}  {'NEW':>14}  {'DIFFERENCE':>14}  {'PERCENT':>8}  {title}"] if changes else []
        return rows + [_row(change, change in slower) for change in changes]

    def section(title: str, rows: list[str]) -> list[str]:
        return [title, *rows] if rows else []

    def steps(boot: Measurement, chosen: list[Step]) -> list[str]:
        return [f"{show_ms(boot.step_ms(step)):>14}  {show_step(step)}" for step in chosen]

    names = ", ".join(change.name for change in slower)
    allowed = f"{show_number(limits.percent)}% and {show_number(limits.ms)} ms"
    verdict = [f"SLOWER by more than {allowed}: {names}" if slower else f"Nothing is slower by more than {allowed}."]
    if comparison.no_longer_ready:
        verdict.append("NOT READY: NEW was saved before zri_app_ready() was called, or it is never called.")
    paragraphs = [
        [_describe("OLD", old), _describe("NEW", new)],
        table("STEP", comparison.changed),
        section("Added:", steps(new, comparison.added)),
        section("Removed:", steps(old, comparison.removed)),
        section("Result changed:", [_result(before, after) for before, after in comparison.results]),
        section(
            "Cannot be compared:",
            [f"{show_ms(c.old):>14}  {show_ms(c.new):>14}  {c.name}" for c in comparison.not_comparable],
        ),
        [f"Same time: {comparison.same_time} step{'' if comparison.same_time == 1 else 's'}"],
        table("REACHED", comparison.reached),
        verdict,
    ]
    return "\n\n".join("\n".join(lines) for lines in paragraphs if lines)


def _describe(title: str, boot: Measurement) -> str:
    time = f"{boot.time:%Y-%m-%d %H:%M:%S} UTC"
    return f"{title}: firmware {boot.fw} on {boot.board}, Zephyr {boot.zephyr}, taken {time}"


def _row(change: Change, slower: bool) -> str:
    old, new = ("unknown" if ms is None else show_ms(ms) for ms in (change.old, change.new))
    if change.increase is None:
        return f"{old:>14}  {new:>14}  {'':14}  {'':8}  {change.name}  cannot be compared"
    difference = f"{float(change.increase):+.3f} ms"
    percent = f"{float(change.increase * 100 / change.old):+.1f}%" if change.old else "-"
    return f"{old:>14}  {new:>14}  {difference:>14}  {percent:>8}  {change.name}{'  SLOWER' if slower else ''}"


def _result(old: Step, new: Step) -> str:
    mark = "  NEWLY FAILED" if new.result and not old.result else ""
    return f"  {new.name}: {old.result} -> {new.result}{mark}"


def show_number(value: Fraction | float) -> str:
    return f"{float(value):.15g}"
