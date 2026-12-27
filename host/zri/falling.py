"""Finds the heaps and memory slabs whose free memory keeps falling, and tells them from those that go up and down.

What an application gives back shows in the most free memory of a period. So only that is compared, over periods of
many lengths at the same time, because one memory may be used up in minutes and another in weeks.
"""

import math
from collections import deque
from collections.abc import Hashable, Mapping
from dataclasses import dataclass, replace

from .metrics import Memory

# All of these are provisional, until F06 has checked them on hardware.
PERIOD_S = 10  # The shortest periods last this long,
PERIOD_LOOKS = 10  # and have this many looks. Each longer one is made from two of half its length.
PERIODS = 10  # of the same length, which are judged together
LEAST_FALLS = 3  # from one of these periods to the next
LEAST_SHARE = 0.01  # of the memory, which all these falls take together
NEARLY_USED_UP = 0.1  # The warning stays while less than this share is free, also when the fall has ended.


@dataclass(frozen=True)
class Fall:
    since: float  # when it began, in seconds since 1970
    bytes_per_s: float | None  # None: it has ended, but the memory is nearly used up and has not come back

    def seconds_left(self, free: int) -> float | None:
        """Return how long this much free memory lasts, if it goes on falling like this."""
        return None if self.bytes_per_s is None else free / self.bytes_per_s


class Watch:
    """Follows the memories of one run of a Target."""

    def __init__(self):
        self._followed = {}

    def look(self, time: float, memories: Mapping[Hashable, Memory]) -> dict[Hashable, Fall]:
        """Take the memories at this time, in seconds since 1970. Return the falls that go on, by the same keys."""
        followed = {key: self._followed.get(key) or Free() for key in memories}
        self._followed = followed
        falls = {}
        for key, memory in memories.items():
            if memory.used is None or memory.free is None:
                continue
            followed[key].look(time, memory.free, memory.used + memory.free)
            if fall := followed[key].fall:
                falls[key] = fall
        return falls


class Free:
    """Follows the free bytes of one memory."""

    def __init__(self):
        self.fall: Fall | None = None
        self._start = self._most = 0  # of the period that is not over yet
        self._looks = 0
        self._lengths = [_Length()]

    def look(self, time: float, free: int, size: int) -> None:
        # The clock of the computer may be set back.
        if self._looks >= PERIOD_LOOKS and not 0 <= time - self._start < PERIOD_S:
            self._add_period(self._start, self._most)
            self.fall = self._judge(self._most, size)
            self._looks = 0
        if self._looks == 0:
            self._start, self._most = time, free
        self._most = max(self._most, free)
        self._looks += 1

    def _add_period(self, start, most):
        for length in self._lengths:
            both = length.add(start, most)
            if both is None:
                return
            start, most = both
        self._lengths.append(_Length())
        self._lengths[-1].add(start, most)

    def _judge(self, most, size):
        fall = next(filter(None, (length.fall(size) for length in self._lengths)), None)
        if self.fall is None:
            return fall
        if fall:
            return replace(fall, since=min(fall.since, self.fall.since))
        return replace(self.fall, bytes_per_s=None) if most < NEARLY_USED_UP * size else None


class _Length:
    """The last periods of one length, with the most free memory in each."""

    def __init__(self):
        self._periods = deque()
        self._least_before = math.inf  # of the periods that are not kept
        self._half = None  # of the next longer period

    def add(self, start, most):
        """Add a period. Return the next longer one when this completes it."""
        self._periods.append((start, most))
        if len(self._periods) > PERIODS:
            self._least_before = min(self._least_before, self._periods.popleft()[1])
        if self._half is None:
            self._half = start, most
            return None
        (first, before), self._half = self._half, None
        return first, max(before, most)

    def fall(self, size):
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
