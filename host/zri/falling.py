"""Finds the heaps and memory slabs whose free memory keeps falling, and tells them from those that go up and down.

What an application gives back shows in the most free memory of a period. So only that is compared, over periods of
many lengths at the same time, because one memory may be used up in minutes and another in weeks.
"""

import math
from collections import deque
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import NamedTuple, cast

# All of these are provisional, until F06 has checked them on hardware.
PERIOD_S = 10  # The shortest periods last this long,
PERIOD_LOOKS = 10  # and have this many looks. Each longer one is made from two of half its length.
PERIODS = 10  # of the same length, which are judged together
LEAST_FALLS = 3  # from one of these periods to the next
LEAST_SHARE = 0.01  # of the memory, which all these falls take together
NEARLY_USED_UP = 0.1  # The warning stays while less than this share is free, also when the fall has ended.


class Space(NamedTuple):
    """What one look says about a memory, in bytes."""

    free: int
    size: int


@dataclass(frozen=True)
class Fall:
    since: float  # when it began, in seconds since 1970
    bytes_per_s: float | None  # None: it has ended, but the memory is nearly used up and has not come back

    def seconds_left(self, free: int) -> float | None:
        """Return how long this much free memory lasts, if it goes on falling like this."""
        return None if self.bytes_per_s is None else free / self.bytes_per_s


class Watch:
    """Follows the memories of one run of a Target."""

    def __init__(self) -> None:
        self._followed: dict[Hashable, _Free] = {}
        self._start: float = 0  # of the period that is not over yet
        self._looks = 0

    def look(self, time: float, memories: Mapping[Hashable, Space | None]) -> dict[Hashable, Fall]:
        """Take the memories at this time, in seconds since 1970. Return the falls that go on, by the same keys."""
        if self._followed.keys() != memories.keys():
            self._followed = {key: self._followed.get(key) or _Free() for key in memories}
        # The clock of the computer may be set back.
        if self._looks >= PERIOD_LOOKS and not 0 <= time - self._start < PERIOD_S:
            for followed in self._followed.values():
                followed.end_period(self._start)
            self._looks = 0
        if self._looks == 0:
            self._start = time
        self._looks += 1
        falls = {}
        for key, space in memories.items():
            if space:
                followed = self._followed[key]
                followed.look(space)
                if followed.fall:
                    falls[key] = followed.fall
        return falls


@dataclass
class PastFall:
    key: Hashable
    since: float  # in seconds since 1970
    until: float  # the last look with a warning
    free: int  # bytes at that time
    goes_on: bool = True  # until the last look of all


def past_falls(looks: Iterable[tuple[float, Mapping[Hashable, Space | None]]]) -> list[PastFall]:
    """Find what the memories of a whole run would have been warned about, the earliest first."""
    watch = Watch()
    found: list[PastFall] = []
    latest: dict[Hashable, PastFall] = {}
    falls: dict[Hashable, Fall] = {}
    for time, memories in looks:
        falls = watch.look(time, memories)
        for key, fall in falls.items():
            past = latest.get(key)
            # A warning may go away for a short time, although the memory falls all the time.
            if past is None or fall.since > past.until:
                past = latest[key] = PastFall(key, fall.since, time, 0)
                found.append(past)
            past.since = min(past.since, fall.since)
            past.until = time
            past.free = cast(Space, memories[key]).free  # look() gives a fall only for a measured memory
    for past in found:
        past.goes_on = past is latest[past.key] and past.key in falls
    return sorted(found, key=lambda past: past.since)


class _Free:
    """Follows the free bytes of one memory."""

    def __init__(self) -> None:
        self.fall: Fall | None = None
        self._most: int | None = None  # in the period that is not over yet. None: not measured
        self._size = 0
        self._lengths = [_Length()]

    def look(self, space: Space) -> None:
        free, self._size = space
        if self._most is None or free > self._most:
            self._most = free

    def end_period(self, start: float) -> None:
        most, self._most = self._most, None
        if most is not None:
            self._add(start, most)
            self.fall = self._judge(most)

    def _add(self, start: float, most: int) -> None:
        for length in self._lengths:
            both = length.add(start, most, self._size)
            if both is None:
                return
            start, most = both
        self._lengths.append(_Length())
        self._lengths[-1].add(start, most, self._size)

    def _judge(self, most: int) -> Fall | None:
        fall = next((length.fall for length in self._lengths if length.fall), None)
        if self.fall is None:
            return fall
        if fall:
            return replace(fall, since=min(fall.since, self.fall.since))
        return replace(self.fall, bytes_per_s=None) if most < NEARLY_USED_UP * self._size else None


class _Length:
    """The last periods of one length, with the most free memory in each."""

    def __init__(self) -> None:
        self.fall: Fall | None = None
        self._periods: deque[tuple[float, int]] = deque()
        self._least_before = math.inf  # of the periods that are not kept
        self._half: tuple[float, int] | None = None  # of the next longer period

    def add(self, start: float, most: int, size: int) -> tuple[float, int] | None:
        """Add a period. Return the next longer one when this completes it."""
        self._periods.append((start, most))
        if len(self._periods) > PERIODS:
            self._least_before = min(self._least_before, self._periods.popleft()[1])
        self.fall = self._judge(size)
        if self._half is None:
            self._half = start, most
            return None
        (first, before), self._half = self._half, None
        return first, max(before, most)

    def _judge(self, size: int) -> Fall | None:
        if len(self._periods) < PERIODS:
            return None
        starts, free = zip(*self._periods)
        falls = [before - after for before, after in zip(free, free[1:])]
        middle = PERIODS // 2
        # What starts up or fills a buffer falls only in one half. What goes up and down slowly falls for a while too,
        # but not below where it has been before.
        if (
            min(falls) < 0
            or sum(fall > 0 for fall in falls) < LEAST_FALLS
            or not any(falls[: len(falls) // 2])
            or not any(falls[-(len(falls) // 2) :])
            or free[middle] >= self._least_before
            or free[0] - free[-1] < LEAST_SHARE * size
            or starts[-1] <= starts[0]
        ):
            return None
        return Fall(starts[0], (free[0] - free[-1]) / (starts[-1] - starts[0]))
