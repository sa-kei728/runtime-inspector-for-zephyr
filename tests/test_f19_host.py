"""F19 on the Host side: which memories the Host takes for running out, and what the API says about them."""

import itertools
import math
import random
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from host_cli import HOST_DIR, FakeTargetTest
from test_f02_host import HELLO
from test_f07_host import heap, look, metric
from test_f08_host import beat

sys.path.insert(0, str(HOST_DIR))

from zri import api  # noqa: E402
from zri.backend import Link, Settings  # noqa: E402
from zri.falling import Watch  # noqa: E402
from zri.metrics import Memory  # noqa: E402

SIZE = 10_000
START = 1_800_000_000  # seconds since 1970
DAY = 86_400


def memory(free, size=SIZE):
    return Memory(1, "heap", None if free is None else size - free, free, None)


def falls_of(frees, step=1, watch=None, start=START):
    """Return what the Host says after each look, with this many seconds between them."""
    watch = watch or Watch()
    return [watch.look(start + i * step, {"heap": memory(free)}).get("heap") for i, free in enumerate(frees)]


def leak(per_s, seconds, noise=0, free=SIZE, step=1):
    """Return the free bytes of a memory that loses some and also has blocks in use for a short time."""
    chance = random.Random(1)
    return [
        max(0, int(free - per_s * second - chance.uniform(0, noise))) for second in range(0, seconds, step)
    ]


class LeakTest(unittest.TestCase):
    def test_f19_1_warning_comes_before_the_memory_is_used_up(self):
        for noise in (0, SIZE // 10):
            for lasts in (300, 1800, 6 * 3600):
                with self.subTest(noise=noise, lasts=lasts):
                    falls = falls_of(leak(SIZE / lasts, lasts, noise))
                    first = next(i for i, fall in enumerate(falls) if fall)
                    self.assertGreaterEqual(first, 99)
                    self.assertLess(first, lasts / 2)
                    self.assertLessEqual(START, falls[first].since)
                    self.assertLess(falls[first].since, START + first)
                    after = falls[first:]
                    self.assertTrue(after[-1])
                    # What goes up and down as well can hide the fall for a short time.
                    self.assertGreaterEqual(sum(map(bool, after)) / len(after), 0.85 if noise else 1)

    def test_f19_2_time_that_is_left(self):
        lasts = 1000
        for second, fall in enumerate(falls_of(leak(SIZE / lasts, lasts, SIZE // 20))):
            if fall and second < lasts * 0.8:
                left = fall.seconds_left(SIZE - second * SIZE / lasts)
                self.assertAlmostEqual(left / (lasts - second), 1, delta=0.35, msg=second)

    def test_f19_1_firmware_that_reports_seldom(self):
        falls = falls_of([SIZE - 50 * i for i in range(150)], step=60)
        self.assertEqual(next(i for i, fall in enumerate(falls) if fall), 100)
        self.assertAlmostEqual(falls[-1].seconds_left(500), 600)

    def test_f19_1_firmware_that_reports_often(self):
        falls = falls_of([SIZE - i for i in range(1500)], step=0.1)
        self.assertAlmostEqual(next(i for i, fall in enumerate(falls) if fall), 1000, delta=20)


class NoLeakTest(unittest.TestCase):
    def assert_calm(self, frees, step=1):
        falls = falls_of(frees, step)
        self.assertEqual([i for i, fall in enumerate(falls) if fall], [])

    def test_f19_4_up_and_down(self):
        chance = random.Random(1)
        for name, frees in {
            "nothing changes": [SIZE // 2] * DAY,
            "nothing is free": [0] * 3600,
            "random": [chance.randrange(SIZE) for _ in range(DAY)],
            "sawtooth of 45 s": [SIZE - i % 45 * 200 for i in range(DAY)],
            "loads of 15 s": [SIZE - i // 15 % 3 * 3000 for i in range(DAY)],
        }.items():
            with self.subTest(name):
                self.assert_calm(frees)

    def test_f19_4_start_of_the_firmware(self):
        self.assert_calm([max(6000, SIZE - 100 * i) for i in range(3600)])

    def test_f19_4_slow_waves_warn_only_while_they_go_down_for_the_first_time(self):
        # The first time, nobody can tell a wave from a leak.
        for period in (600, 3600):
            with self.subTest(period):
                wave = [int(SIZE * (0.6 + 0.3 * math.cos(2 * math.pi * i / period))) for i in range(DAY)]
                falls = falls_of(wave)
                self.assertFalse(any(falls[period:]))

    def test_f19_4_small_loss(self):
        self.assert_calm([SIZE - i // 20 for i in range(20 * SIZE // 110)])  # less than 1% in all


class EndTest(unittest.TestCase):
    def test_f19_5_warning_ends_when_the_memory_comes_back(self):
        falls = falls_of(leak(20, 200) + [SIZE] * 30)
        self.assertTrue(falls[199])
        self.assertIsNone(falls[-1])

    def test_f19_5_memory_that_stays_nearly_used_up(self):
        used_up = [*leak(20, 480), *[400] * 3600]
        falls = falls_of([*used_up, *[SIZE // 2] * 30])
        first = next(i for i, fall in enumerate(falls) if fall)
        self.assertTrue(all(falls[first : len(used_up)]))
        self.assertIsNone(falls[len(used_up) - 1].seconds_left(400))
        self.assertEqual(falls[len(used_up) - 1].since, falls[first].since)
        self.assertIsNone(falls[-1])

    def test_f19_5_clock_that_is_set_back(self):
        watch = Watch()
        falls_of(leak(10, 300), watch=watch)
        falls = falls_of(leak(10, 300, free=SIZE - 3000), watch=watch, start=START - 3600)
        for i, fall in enumerate(falls):
            if fall and fall.bytes_per_s is not None:
                self.assertGreater(fall.bytes_per_s, 0, i)
        self.assertAlmostEqual(falls[-1].bytes_per_s, 10, delta=1)

    def test_values_that_are_not_measured(self):
        self.assertEqual(set(falls_of([None] * 200)), {None})
        watch = Watch()
        falls_of(leak(20, 150), watch=watch)
        self.assertEqual(watch.look(START + 150, {}), {})
        self.assertEqual(watch.look(START + 151, {"heap": memory(SIZE - 3000)}), {})  # another one with this name


class LinkTest(FakeTargetTest):
    """The connection to a fake Target, with a clock that goes on by a second for each look."""

    def setUp(self):
        super().setUp()
        ticks = itertools.count()  # a look and a beat take one each
        clock = mock.patch(
            "zri.backend._now",
            lambda: datetime.fromtimestamp(START, timezone.utc) + timedelta(seconds=next(ticks) / 2),
        )
        clock.start()
        self.addCleanup(clock.stop)
        silence = mock.patch("builtins.print")
        silence.start()
        self.addCleanup(silence.stop)
        self.link = Link("127.0.0.1", self.port, Settings(10, None, None, None), None)
        thread = threading.Thread(target=self.link.run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(self.link.leave)

    def accept(self, uptime_ms, frees):
        """Take the next connection, report these free bytes, and return the connection and the last answer."""
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        slab = metric("slab", 0x2000, free=64, allocated=64)
        looks = (look(heap(0x1000, free, SIZE - free), slab) + beat(uptime_ms) for free in frees)
        client.sendall(HELLO + beat(uptime_ms) + b"".join(looks) + beat(uptime_ms + 1))
        deadline = time.monotonic() + 10
        while True:
            reports = self.link.snapshot.reports
            if reports and reports.beat and reports.beat.uptime_ms == uptime_ms + 1:
                return client, api.metrics(self.link)["sources"]
            self.assertLess(time.monotonic(), deadline, self.link.snapshot)
            time.sleep(0.01)

    def test_f19_1_api_names_the_memory_that_falls(self):
        _, sources = self.accept(1000, leak(20, 120))
        self.assertIsNone(sources["slab"]["items"][0]["falling"])
        falling = sources["heap"]["items"][0]["falling"]
        since = datetime.fromisoformat(falling["since"])
        self.assertLess(abs(since.timestamp() - START), 5)
        self.assertAlmostEqual(falling["left_ms"], (SIZE - 119 * 20) / 20 * 1000, delta=1000)

    def test_f19_6_connection_that_was_lost(self):
        client, sources = self.accept(500_000, leak(20, 70))
        self.assertIsNone(sources["heap"]["items"][0]["falling"])
        client.close()
        _, sources = self.accept(501_500, leak(20, 50, free=SIZE - 70 * 20))
        self.assertIsNotNone(sources["heap"]["items"][0]["falling"])

    def test_f19_6_firmware_that_started_again(self):
        client, sources = self.accept(500_000, leak(20, 120))
        self.assertIsNotNone(sources["heap"]["items"][0]["falling"])
        client.close()
        _, sources = self.accept(900, leak(20, 70))
        self.assertIsNone(sources["heap"]["items"][0]["falling"])


if __name__ == "__main__":
    unittest.main()
