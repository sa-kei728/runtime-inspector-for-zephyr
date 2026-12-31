"""Shows what matters about the Target on the whole terminal, and keeps it up to date.

frame() makes the picture, and knows nothing about terminals. follow() shows it and reads the keys.
"""

import contextlib
import os
import select
import shutil
import sys
import threading
import time
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction
from itertools import pairwise
from typing import TextIO

from .backend import Backend
from .overview import KEPT, Missing, NamedMemory, Overview, Trend, overview_of
from .threads import Row
from .words import LANGUAGES, Words, in_bytes, percent

if sys.platform == "win32":
    import msvcrt
else:
    import termios
    import tty

UPDATE_S = 1
MOST_THREADS = 7
MOST_MEMORIES = 5
FULL = 80  # percent, from where a bar gets the color of a warning
LANGUAGE_NAMES = {"en": "English", "ja": "日本語"}  # each in itself, for those who cannot read the other

DIM, BLUE, YELLOW, RED, GREEN = 90, 94, 93, 91, 92  # the codes of the terminal
STATE_COLORS = {"connected": GREEN, "recording": YELLOW, "disconnected": RED, "no_target": DIM}

# The other screen, without the cursor, and without going on in the next line where a character is wider than expected.
ENTER = "\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[2J"
LEAVE = "\x1b[?7h\x1b[?25h\x1b[?1049l"

# The dots of one braille character, from the lowest: of its left column, and of its right one.
DOTS = ((0x40, 0x04, 0x02, 0x01), (0x80, 0x20, 0x10, 0x08))

type Span = tuple[str, int | None]  # a text, and its color
type Line = list[Span]


@dataclass(frozen=True)
class Room:
    """How many lines the parts get."""

    graph: int
    threads: int
    memories: int
    has_gaps: bool


# From the best to the smallest. The first one that fits is taken.
ROOMS = (
    *(Room(graph, MOST_THREADS, MOST_MEMORIES, True) for graph in (6, 5, 4)),
    *(Room(graph, MOST_THREADS, MOST_MEMORIES, False) for graph in (6, 5, 4, 3)),
    *(Room(3, threads, memories, False) for threads, memories in ((6, 5), (6, 4), (5, 4), (5, 3), (4, 3), (3, 3))),
    *(Room(2, threads, memories, False) for threads, memories in ((3, 3), (3, 2))),
    *(Room(0, threads, memories, False) for threads, memories in ((3, 2), (2, 2), (2, 1), (1, 1))),
)


def follow(backend: Backend, words: Words, failed: threading.Event, output: TextIO) -> int:
    """Show the Target until a key or Ctrl+C ends it. Return the exit code."""
    trend = Trend()
    before = None
    with _errors_afterwards(), _screen(output), _keys() as wait:
        while not failed.is_set():
            snapshot = backend.snapshot
            overview = overview_of(snapshot)
            trend.add(snapshot, overview)
            size = shutil.get_terminal_size()
            lines = frame(overview, trend, words, size, datetime.now(timezone.utc))
            output.write("\x1b[2J" if size != before else "")
            output.write("".join(f"\x1b[{number};1H{line}" for number, line in enumerate(lines, 1)))
            output.flush()
            before = size
            pressed = wait(UPDATE_S).lower()
            if "q" in pressed or "\x03" in pressed:
                return 0
            if "l" in pressed:
                words = Words(_other(words.language))
    return 1


def _other(language: str) -> str:
    return LANGUAGES[1 - LANGUAGES.index(language)]


# The picture


def frame(overview: Overview, trend: Trend, words: Words, size: tuple[int, int], now: datetime) -> list[str]:
    """Return a line for each of the terminal, with the colors, and none wider than it."""
    width, height = size
    head = _head(overview, words, width)
    drawn = [_body(overview, trend, words, width, now, room) for room in ROOMS]
    body = next((lines for lines in drawn if len(head) + len(lines) < height), drawn[-1])
    shown = [*head, *body][: height - 1]
    empty: list[Line] = [[] for _ in range(height - 1 - len(shown))]
    keys: Line = [(f"L: {LANGUAGE_NAMES[_other(words.language)]}  q: {words.text('quit')}", DIM)]
    return [fit(line, width) for line in (*shown, *empty, keys)]


def _head(overview: Overview, words: Words, width: int) -> list[Line]:
    state = (words.text(overview.state), STATE_COLORS[overview.state])
    address = [(overview.address, None), ("  ", None)] if overview.address else []
    lines: list[Line] = [[("zri top  ", DIM), *address, state], [(words.firmware(overview), None)]]
    notes = [(text, RED if overview.state == "disconnected" else YELLOW) for text in words.connection(overview)]
    if overview.is_simulator:
        notes.append((words.text("simulator"), DIM))
    notes += [(words.text("warning", text=words.warning(warning)), YELLOW) for warning in overview.warnings]
    return lines + [[(part, color)] for text, color in notes for part in wrap(text, width)]


def _body(overview: Overview, trend: Trend, words: Words, width: int, now: datetime, room: Room) -> list[Line]:
    if not overview.hello:  # the head says why there is nothing
        return []
    parts = [
        *_loads(overview, trend, words, width, now, room.graph),
        _threads(overview, words, width, room.threads),
        _memories(overview, words, width, room.memories),
    ]
    gap: list[Line] = [[]] if room.has_gaps else []
    return [line for part in parts for line in (*gap, *part)]


def _loads(
    overview: Overview, trend: Trend, words: Words, width: int, now: datetime, height: int
) -> Iterator[list[Line]]:
    if overview.no_loads:
        yield [[(words.text("load", cpu=0, load="–"), BLUE)], *_reasons([overview.no_loads], words, width)]
    for load in overview.loads:
        value = words.text("not_measured") if load.percent is None else percent(load.percent)
        title: Line = [(words.text("load", cpu=load.cpu, load=value), BLUE)]
        yield [title, *_graph(trend.parts(load.cpu), width, height, now)]


def _threads(overview: Overview, words: Words, width: int, most: int) -> list[Line]:
    rows = overview.threads[:most]
    title: Line = [(words.text("threads", shown=len(rows), all=len(overview.threads)), BLUE)]
    if overview.no_threads:
        return [title, *_reasons([overview.no_threads], words, width)]
    header = _header(("", "CPU", "", words.text("stack"), "", words.text("used")))
    return [title, *_table([header, *(_thread(row, words, _bar_width(width)) for row in rows)], width)]


def _thread(row: Row, words: Words, bar: int) -> Line:
    used = "–" if row.thread.used is None else f"{row.thread.used:,}"
    return [
        (row.name, None),
        ("–" if row.cpu is None else percent(row.cpu), None),
        _bar(row.cpu, bar),
        (words.text("not_measurable") if row.stack is None else percent(row.stack), None),
        _bar(row.stack, bar),
        (f"{used} / {in_bytes(row.thread.stack)}", None),
    ]


def _memories(overview: Overview, words: Words, width: int, most: int) -> list[Line]:
    rows = overview.memories[:most]
    title: Line = [(words.text("memory", shown=len(rows), all=len(overview.memories)), BLUE)]
    if overview.no_memories:
        return [title, *_reasons(overview.no_memories, words, width)]
    header = _header(("", "", "", "", words.text("used"), ""))
    return [title, *_table([header, *(_memory(row, words, _bar_width(width)) for row in rows)], width)]


def _memory(row: NamedMemory, words: Words, bar: int) -> Line:
    space = row.memory.space
    return [
        (row.memory.name, None),
        (words.text(row.source), DIM),
        (words.text("not_measured") if row.share is None else percent(row.share), None),
        _bar(row.share, bar),
        (f"{space.size - space.free:,} / {in_bytes(space.size)}" if space else "–", None),
        (words.text("falling") if row.is_falling else "", YELLOW),
    ]


def _reasons(reasons: Sequence[Missing], words: Words, width: int) -> list[Line]:
    return [[(part, None)] for text in dict.fromkeys(map(words.missing, reasons)) for part in wrap(text, width)]


def _header(cells: Sequence[str]) -> Line:
    return [(cell, DIM) for cell in cells]


def _table(rows: list[Line], width: int) -> list[Line]:
    """Align the cells. The first column gets the room that the others leave, and the others are to the right."""
    widths = [max(width_of(row[at][0]) for row in rows) for at in range(len(rows[0]))]
    rest = sum(1 + each for each in widths[1:])
    widths[0] = min(widths[0], max(12, width - rest))
    return [[_name(row[0], widths[0]), *map(_right, row[1:], widths[1:])] for row in rows]


def _name(span: Span, width: int) -> Span:
    text = cut(span[0], width)
    return text + " " * (width - width_of(text)), span[1]


def _right(span: Span, width: int) -> Span:
    return " " * (1 + width - width_of(span[0])) + span[0], span[1]


def _bar_width(width: int) -> int:
    return max(0, min(20, (width - 58) // 2))


def _bar(share: Fraction | None, width: int) -> Span:
    if share is None:
        return " " * width, None
    eighths = round(min(max(share, Fraction(0)), Fraction(100)) * width * 8 / 100)
    drawn = "█" * (eighths // 8) + " ▏▎▍▌▋▊▉"[eighths % 8].strip()
    return drawn + "·" * (width - len(drawn)), YELLOW if share > FULL else BLUE


def _graph(parts: list[list[tuple[datetime, Fraction]]], width: int, height: int, now: datetime) -> list[Line]:
    """Draw the last minutes in braille, with 2 × 4 dots in each character. Only the points of a part are joined."""
    label = 5
    columns = width - label
    if not height or columns < 1:
        return []
    dots = [[0] * columns for _ in range(height)]
    start = now - KEPT
    for part in parts:
        points = [
            (int((at - start) / KEPT * (columns * 2 - 1)), round(min(load, Fraction(100)) * (height * 4 - 1) / 100))
            for at, load in part
            if start <= at <= now
        ]
        for x, y in [*points[:1], *(dot for pair in pairwise(points) for dot in _between(*pair))]:
            dots[height - 1 - y // 4][x // 2] |= DOTS[x % 2][y % 4]
    marks = {0: "100%", height - 1: "0%"}
    return [
        [(f"{marks.get(at, ''):>4} ", DIM), ("".join(chr(0x2800 + dot) for dot in row), BLUE)]
        for at, row in enumerate(dots)
    ]


def _between(start: tuple[int, int], end: tuple[int, int]) -> Iterator[tuple[int, int]]:
    """Give the dots of a line without holes, except the first."""
    steps = max(abs(end[0] - start[0]), abs(end[1] - start[1]))
    for step in range(1, steps + 1):
        yield tuple(a + round((b - a) * step / steps) for a, b in zip(start, end))  # type: ignore[misc]


# Texts in the columns of a terminal


def _columns(character: str) -> int:
    if not character.isprintable():
        return 1  # fit() shows a question mark
    if unicodedata.category(character) in ("Mn", "Me"):
        return 0
    return 2 if unicodedata.east_asian_width(character) in "WF" else 1


def width_of(text: str) -> int:
    return sum(map(_columns, text))


def cut(text: str, width: int) -> str:
    """Return as much of the text as fits."""
    used = 0
    for at, character in enumerate(text):
        used += _columns(character)
        if used > width:
            return text[:at]
    return text


def wrap(text: str, width: int) -> list[str]:
    """Divide the text into lines, between words, or between Japanese characters."""
    lines = []
    while (line := cut(text, width)) != text:
        end = next((at for at in range(len(line), 0, -1) if _can_break(text, at)), len(line)) or 1
        lines.append(text[:end].rstrip())
        text = text[end:].lstrip()
    return [*lines, text]


def _can_break(text: str, at: int) -> bool:
    before, after = text[at - 1], text[at]
    if after in "、。,.)」%":
        return False
    return before == " " or after == " " or _columns(before) == 2 or _columns(after) == 2


def fit(line: Line, width: int) -> str:
    """Return what to write for the line. Nothing of the line before stays behind it."""
    written = ""
    for text, color in line:
        part = cut(text, width)
        width -= width_of(part)
        shown = "".join(character if character.isprintable() else "?" for character in part)
        written += f"\x1b[{color}m{shown}\x1b[39m" if color and shown else shown
    # In the last column, some terminals would erase the last character.
    return written + "\x1b[K" if width > 0 else written


# The terminal


@contextlib.contextmanager
def _screen(output: TextIO) -> Iterator[None]:
    try:
        output.write(ENTER)
        yield
    finally:
        output.write(LEAVE)
        output.flush()


@contextlib.contextmanager
def _errors_afterwards() -> Iterator[None]:
    """Keep the report of a bug in another thread until the screen is gone. It would vanish with it."""
    report = threading.excepthook
    kept: list[threading.ExceptHookArgs] = []
    threading.excepthook = kept.append
    try:
        yield
    finally:
        threading.excepthook = report
        for args in kept:
            report(args)


@contextlib.contextmanager
def _keys() -> Iterator[Callable[[float], str]]:
    """Give a function that waits this long for keys, and returns those that were pressed."""
    if not sys.stdin or not sys.stdin.isatty():
        yield _no_keys
    elif sys.platform == "win32":
        yield _windows_keys
    else:
        descriptor = sys.stdin.fileno()
        before = termios.tcgetattr(descriptor)
        try:
            tty.setcbreak(descriptor)
            attributes = termios.tcgetattr(descriptor)
            attributes[6][termios.VSUSP] = os.fpathconf(descriptor, "PC_VDISABLE")  # Ctrl+Z would leave the screen on
            termios.tcsetattr(descriptor, termios.TCSANOW, attributes)
            yield lambda seconds: _unix_keys(descriptor, seconds)
        finally:
            termios.tcsetattr(descriptor, termios.TCSAFLUSH, before)


def _no_keys(seconds: float) -> str:
    time.sleep(seconds)
    return ""


if sys.platform == "win32":

    def _windows_keys(seconds: float) -> str:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if msvcrt.kbhit():
                key = msvcrt.getwch()
                if key not in "\0\xe0":
                    return key
                msvcrt.getwch()  # the second half of a key such as an arrow, which can look like a letter
            time.sleep(0.05)
        return ""

else:

    def _unix_keys(descriptor: int, seconds: float) -> str:
        if not select.select([descriptor], [], [], seconds)[0]:
            return ""
        pressed = os.read(descriptor, 1024)
        if not pressed:
            return "q"  # the terminal is gone
        # A key such as an arrow sends the escape character and some letters.
        return "" if pressed.startswith(b"\x1b") else pressed.decode(errors="replace")
