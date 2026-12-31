"""F23 without a terminal: what the screen says about a Target, and how it fits into the lines and columns."""

import contextlib
import dataclasses
import re
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from host_cli import HOST_DIR, FakeTargetTest
from test_f02_host import BEAT, HELLO
from test_f04_host import sample, thread
from test_f07_host import heap, look, metric

sys.path.insert(0, str(HOST_DIR))

from zri import top  # noqa: E402
from zri.backend import Backend, Gap, Settings  # noqa: E402
from zri.falling import Fall  # noqa: E402
from zri.overview import FallingMemory, LowStack, Restarted, Trend, overview_of  # noqa: E402
from zri.reason import Reason  # noqa: E402
from zri.words import TEXTS, Words, uptime  # noqa: E402

NOW = datetime(2026, 5, 4, 3, 2, 1, tzinfo=timezone.utc)
BOARD = HELLO.replace(b"qemu_cortex_m3", b"nucleo_f767zi")
BUSY = [thread(f"worker{n}", 100 * n, id=n) for n in range(1, 10)]
# worker9 used the CPU most, and most of its stack.
DATA = b"".join([
    BOARD,
    BEAT,
    sample(0, *(thread(t["name"], 0, id=t["id"]) for t in BUSY)),
    look(metric("cpu", 0, total=1000, busy=100), heap(0x1000)),
    BEAT,
    sample(10_000, *BUSY[:-1], thread("worker9", 900, id=9, used=900)),
    look(metric("cpu", 0, total=2000, busy=452), *(heap(0x1000 * n, free=100 * n, allocated=300) for n in range(1, 8))),
])  # fmt: skip


def plain(lines):
    return [re.sub(r"\x1b\[\d*[mK]", "", shown) for shown in lines]


def picture(overview, trend=None, language="en", size=(80, 24), now=NOW):
    return plain(top.frame(overview, trend or Trend(), Words(language), size, now))


class BackendTest(FakeTargetTest):
    def snapshot(self, data, enough):
        """Return what the Backend knows as soon as that is enough."""
        settings = Settings(5, None, None, None)
        with contextlib.closing(Backend(settings, lambda: None, say=lambda _: None)) as backend:
            backend.choose("127.0.0.1", self.port)
            client, _ = self.server.accept()
            with client:
                client.sendall(data)
                end = time.monotonic() + 10
                while not enough(found := backend.snapshot):
                    self.assertIsNone(found.error)
                    self.assertLess(time.monotonic(), end, found)
                    time.sleep(0.01)
                return found

    def full(self):
        """Return a snapshot with the last message of DATA."""
        return self.snapshot(DATA, lambda s: s.reports and s.reports.metrics and len(s.reports.metrics[1][1]) == 8)


class OverviewTest(BackendTest):
    def test_f23_1_one_screen_has_everything(self):
        snapshot = self.full()
        overview = overview_of(snapshot)
        trend = Trend()
        trend.add(snapshot, overview)
        shown = picture(overview, trend, now=snapshot.reports.metrics_time)
        self.assertEqual(len(shown), 24)
        text = "\n".join(shown)
        for part in (
            f"127.0.0.1:{self.port}", "Connected", "Firmware 0.1.0 on nucleo_f767zi, Zephyr 4.5.1, running for 1 s",
            "Warning: worker9 has used 90.0% of its stack (900 of 1,000 B).",
            "Load of CPU 0: 35.2% (last 10 minutes)", "100% ", " 0% ",
            "Busiest threads", "worker9", "9.0%", "900 / 1,000 B", "Fullest memory", "0x1000", "75.0%", "300 / 400 B",
        ):  # fmt: skip
            with self.subTest(part):
                self.assertIn(part, text)
        self.assertRegex(text, "[\u2801-\u28ff]")  # the graph has a dot
        self.assertNotIn("Simulator", text)
        self.assertLess(text.index("\nworker9 "), text.index("\nworker8 "))

    def test_f23_1_the_screen_says_what_the_firmware_does_not_send(self):
        overview = overview_of(self.snapshot(BOARD + BEAT, lambda s: s.reports and s.reports.beat))
        self.assertEqual((overview.loads, overview.threads, overview.memories), ([], [], []))
        text = " ".join(part.strip() for part in picture(overview))
        self.assertIn("CONFIG_ZRI_THREADS=y", text)
        self.assertIn("CONFIG_ZRI_METRICS=y", text)
        without = look(sources=["stats"])
        overview = overview_of(self.snapshot(BOARD + without, lambda s: s.reports and s.reports.metrics))
        text = " ".join(part.strip() for part in picture(overview))
        for option in ("CONFIG_THREAD_RUNTIME_STATS=y", "CONFIG_SYS_HEAP_RUNTIME_STATS=y", "CONFIG_OBJ_CORE=y"):
            with self.subTest(option):
                self.assertIn(option, text)

    def test_f23_1_the_warnings_are_those_of_the_dashboard(self):
        snapshot = self.full()
        fall = Fall(NOW.timestamp(), 1.0)
        reports = dataclasses.replace(snapshot.reports, falls={("heap", 0x2000): fall})
        gap = Gap(NOW, NOW + timedelta(seconds=9), True)
        snapshot = dataclasses.replace(snapshot, reports=reports, gaps=(gap,))
        warnings = overview_of(snapshot).warnings
        self.assertEqual([type(warning) for warning in warnings], [LowStack, FallingMemory, Restarted])
        for language, parts in {
            "en": ("is running out", "in about 3 minutes", "has started again once"),
            "ja": ("減り続けています", "約3分で使い切ります", "1回再起動しました"),
        }.items():
            said = " ".join(map(Words(language).warning, warnings))
            for part in parts:
                with self.subTest(part):
                    self.assertIn(part, said)

    def test_f23_2_a_lost_connection_has_a_reason_and_the_time_of_the_values(self):
        reason = Reason("the target closed the connection", "target_closed")
        snapshot = dataclasses.replace(self.full(), is_connected=False, error=reason)
        for language, said in {
            "en": ("Disconnected", "No connection to the target: the target closed", "The values below are from 20"),
            "ja": ("切断", "Targetに接続できません: Targetが接続を閉じました", "下の値は20"),
        }.items():
            text = "\n".join(picture(overview_of(snapshot), language=language))
            for part in (*said, "worker9"):
                with self.subTest(part):
                    self.assertIn(part, text)

    def test_f23_4_nothing_stays_in_the_other_language(self):
        overview = overview_of(self.full())
        shown = "\n".join(picture(overview, language="ja"))
        for part in ("接続中", "起動から1 s", "警告: worker9は", "CPU 0の負荷", "スタック", "使用率の高いメモリ", "ヒープ",
                     "L: English  q: 終了"):  # fmt: skip
            with self.subTest(part):
                self.assertIn(part, shown)
        for english in ("Connected", "Load of", "Stack", "Used", "heap", "Warning", "quit"):
            with self.subTest(english):
                self.assertNotIn(english, shown)
        self.assertNotRegex("\n".join(picture(overview)).replace("日本語", ""), "[ぁ-んァ-ヶ一-龠]")

    def test_f23_4_every_text_has_the_same_values_in_both_languages(self):
        for key, (english, japanese) in TEXTS.items():
            with self.subTest(key):
                self.assertEqual(*(set(re.findall(r"\{(\w+)\}", text)) for text in (english, japanese)))
                self.assertTrue(english.isascii())

    def test_f23_5_a_simulator_has_a_note(self):
        for board, is_simulator in {"native_sim": True, "qemu_cortex_m3": True, "nucleo_f767zi": False}.items():
            hello = HELLO.replace(b"qemu_cortex_m3", board.encode())
            overview = overview_of(self.snapshot(hello, lambda s: s.reports))
            for language, note in {"en": "Simulator: these times", "ja": "シミュレーター: ここに"}.items():
                with self.subTest(board=board, language=language):
                    self.assertEqual(note in "\n".join(picture(overview, language=language)), is_simulator)

    def test_f23_7_nothing_is_wider_or_higher_than_the_terminal(self):
        snapshot = self.full()
        reason = Reason("refused " * 30, "connection_refused", host="h" * 90, port=4000, detail="refused")
        lost = dataclasses.replace(snapshot, is_connected=False, error=reason)
        for overview in (overview_of(snapshot), overview_of(lost)):
            for language in ("en", "ja"):
                for size in ((1, 1), (2, 3), (7, 2), (20, 10), (39, 12), (80, 24), (81, 17), (200, 60)):
                    with self.subTest(size=size, language=language, state=overview.state):
                        shown = picture(overview, language=language, size=size)
                        self.assertEqual(len(shown), size[1])
                        self.assertLessEqual(max(map(top.width_of, shown)), size[0])

    def test_f23_7_everything_fits_with_two_warnings(self):
        overview = overview_of(self.full())
        low = overview.warnings[0]
        overview = dataclasses.replace(overview, warnings=(low, dataclasses.replace(low, name="other")))
        for language, title in {"en": "Fullest memory (5 of 7)", "ja": "使用率の高いメモリ (7件のうち5件)"}.items():
            with self.subTest(language):
                shown = picture(overview, language=language)
                at = shown.index(title)
                self.assertIn("0x5000", shown[at + 6])
                self.assertTrue(any(part.startswith("  0% ") for part in shown))


class DrawingTest(unittest.TestCase):
    def test_f23_7_a_full_line_is_not_erased(self):
        self.assertEqual(top.fit([("abc", None)], 3), "abc")
        self.assertEqual(top.fit([("abc", None)], 4), "abc\x1b[K")

    def test_f23_7_a_japanese_character_needs_two_columns(self):
        self.assertEqual(top.fit([("負荷", None)], 3), "負\x1b[K")
        self.assertEqual(top.wrap("負荷です。はい", 8), ["負荷で", "す。はい"])

    def test_f23_7_words_stay_whole_where_they_can(self):
        self.assertEqual(top.wrap("one two three", 8), ["one two", "three"])
        self.assertEqual(top.wrap("abcdefghij", 4), ["abcd", "efgh", "ij"])

    def test_f23_7_a_character_that_controls_the_terminal_is_not_written(self):
        self.assertEqual(top.fit([("a\x1b[2Jb", None)], 9), "a?[2Jb\x1b[K")

    def test_f23_1_the_graph_does_not_join_the_parts(self):
        full, none = Fraction(100), Fraction(0)
        minute = timedelta(minutes=1)
        parts = [[(NOW - 9 * minute, full), (NOW - 6 * minute, full)], [(NOW - 2 * minute, none), (NOW, none)]]
        rows = ["".join(text for text, _ in row[1:]) for row in top._graph(parts, 85, 2, NOW)]
        blank = "\u2800"
        self.assertTrue(set(rows[0][8:32]).isdisjoint(blank))
        self.assertEqual(set(rows[0][34:]), {blank})
        self.assertEqual(set(rows[1][:62]), {blank})
        self.assertTrue(set(rows[1][65:]).isdisjoint(blank))

    def test_f23_1_the_uptime_has_two_units(self):
        for ms, said in {0: "0 s", 59_999: "59 s", 3_900_000: "1 h 5 min", 86_400_000: "1 d 0 h"}.items():
            with self.subTest(ms):
                self.assertEqual(uptime(ms), said)


class TrendTest(BackendTest):
    def test_f23_1_a_gap_and_a_new_address_divide_the_trend(self):
        snapshot = self.full()
        overview = overview_of(snapshot)
        start = snapshot.reports.metrics_time

        def at(seconds, **changes):
            reports = dataclasses.replace(snapshot.reports, metrics_time=start + timedelta(seconds=seconds))
            return dataclasses.replace(snapshot, reports=reports, **changes)

        trend = Trend()
        for later in (at(0), at(0), at(1)):
            trend.add(later, overview)
        self.assertEqual([len(part) for part in trend.parts(0)], [2])
        gap = Gap(start + timedelta(seconds=2), start + timedelta(seconds=3), False)
        trend.add(at(4, gaps=(gap,)), overview)
        self.assertEqual([len(part) for part in trend.parts(0)], [2, 1])
        trend.add(at(601, gaps=(gap,)), overview)
        self.assertEqual([len(part) for part in trend.parts(0)], [1, 2])
        trend.add(at(602, address="other:4000"), overview)
        self.assertEqual([len(part) for part in trend.parts(0)], [1])


if __name__ == "__main__":
    unittest.main()
