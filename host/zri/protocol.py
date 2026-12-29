"""Messages from the Target, one JSON object per line. The data of a trace follows its message.

Everything received from the network is checked here.
"""

import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import BinaryIO, cast

from .reason import Reason

PROTO = 7
MAX_LINE = 4096

SOURCES = ("heap", "slab", "cpu", "stats", "net")
INIT_LEVELS = ("EARLY", "PRE_KERNEL_1", "PRE_KERNEL_2", "POST_KERNEL", "APPLICATION", "SMP")
UINT32 = range(2**32)
HZ = range(1, 2**32)
INT32 = range(-(2**31), 2**31)
UINT64 = range(2**64)
ADDRESS = UINT64
STACK = range(1, 2**32)
TRACE_BUFFER = range(1, 2**26 + 1)  # up to the largest CONFIG_ZRI_TRACE_BUFFER_SIZE
ADDRESS_SIZE = range(1, 2**8)
BUILD_ID = re.compile("[0-9a-f]{40}")


class ProtocolError(Exception):
    """The Target sent something that is not the expected message."""


class UnsupportedProtocol(ProtocolError):
    """The Target speaks a protocol version that this Host does not know."""


@dataclass(frozen=True)
class Hello:
    fw: str
    board: str
    zephyr: str
    trace_buffer: int | None  # bytes. None: the firmware cannot record a trace
    build: str  # the build ID that the linker gave to the firmware, in hex


@dataclass(frozen=True)
class Beat:
    seq: int
    uptime_ms: int


@dataclass(frozen=True)
class Boot:
    """What the Target recorded while booting. As many Init messages follow as there are records."""

    hz: int
    records: int
    lost: int
    main: int | None  # None: not reached yet
    ready: int | None  # None: zri_app_ready() has not been called


@dataclass(frozen=True)
class Span:
    """Cycles of the Target's counter since the boot.

    A firmware before D-079 sends the 32-bit counter itself, which starts again from 0 after 2^32.
    """

    start: int
    end: int


@dataclass(frozen=True)
class Init:
    level: str
    fn: int
    dev: str | None
    span: Span | None  # None: the times cannot be trusted
    result: int


@dataclass(frozen=True)
class Threads:
    """One look at all threads. As many Thread messages follow as there are records."""

    cycles: int  # of all threads together, idle ones included
    records: int
    lost: int


@dataclass(frozen=True)
class Thread:
    id: int
    name: str | None
    prio: int
    cycles: int
    stack: int
    used: int | None  # None: not measurable


@dataclass(frozen=True)
class Metrics:
    """One look at the metrics that Zephyr collects. As many Metric messages follow as there are records."""

    sources: tuple[str, ...]  # what the firmware collects, even when there is no record of it
    records: int
    lost: int  # memory slabs
    heaps_full: bool  # Zephyr's list of heaps is full, so that there may be more


@dataclass(frozen=True)
class Metric:
    """Values of one item. An item with many values takes several messages."""

    source: str
    id: int
    name: str | None
    values: tuple[tuple[str, int | None], ...]  # names may repeat. None: not measured


@dataclass(frozen=True)
class Trace:
    """A recording. As many bytes of CTF data follow."""

    bytes: int
    lost: int  # events after the buffer of the Target was full
    address: int  # bytes that a network address takes in the data


Message = Hello | Beat | Boot | Init | Threads | Thread | Metrics | Metric | Trace

# What follows a message: the records that it announces, the data of a trace, or nothing.
Messages = Iterator[tuple[Message, list[Message] | bytes]]

# The order of the messages: what may come next, after the records that a message announces.
NEXT = {
    Hello: ("boot", "threads", "metrics", "beat", "trace"),
    Boot: ("threads", "metrics", "beat", "trace"),
    Threads: ("metrics", "beat", "trace"),
    Metrics: ("beat", "trace"),
    Beat: ("threads", "metrics", "beat", "trace"),
    Trace: ("beat", "trace"),  # the Target records again for a request that came during a recording (D-217)
}
RECORDS = {Boot: "init", Threads: "thread", Metrics: "metric"}


def read_messages(stream: BinaryIO) -> Messages:
    """Give each message, from the hello on, with the records or the data that it announces."""
    hello = cast(Hello, parse(_read_line(stream), "hello"))  # parse() gives only a message of an expected type
    message: Message = hello
    yield hello, []
    while True:
        message = parse(_read_line(stream), *NEXT[type(message)])
        if isinstance(message, Trace):
            yield message, _read_data(stream, message.bytes, hello.trace_buffer or 0)
        elif isinstance(message, Boot | Threads | Metrics):
            record = RECORDS[type(message)]
            yield message, [parse(_read_line(stream), record) for _ in range(message.records)]
        else:
            yield message, []


def _read_data(stream: BinaryIO, size: int, limit: int) -> bytes:
    if size > limit:
        raise ProtocolError(f"the trace has {size} bytes, but the Target has a buffer of only {limit}")
    data = stream.read(size)
    if len(data) < size:
        raise ConnectionError(_closed())
    return data


def _closed() -> Reason:
    return Reason("the Target closed the connection", "target_closed")


def _read_line(stream: BinaryIO) -> bytes:
    line = stream.readline(MAX_LINE)
    if not line:
        raise ConnectionError(_closed())
    return line


def parse(line: bytes, *expected: str) -> Message:
    if not line.endswith(b"\n"):
        raise ProtocolError(f"message is cut off or longer than {MAX_LINE} bytes")
    try:
        # A dict would drop all but the last value of the same name.
        pairs = json.loads(line, object_pairs_hook=tuple)
    except (ValueError, RecursionError) as error:
        raise ProtocolError(f"message is not JSON: {line[:80]!r}") from error
    message: dict[str, object] = dict(pairs) if isinstance(pairs, tuple) else {}
    kind = message.get("type")
    if kind not in expected:
        raise ProtocolError(f"expected a message of type {' or '.join(expected)}, got {line[:80]!r}")
    return PARSERS[kind](message)


def _hello(message: Mapping[str, object]) -> Hello:
    proto = field(message, "proto", int)
    if proto != PROTO:
        text = f"the Target uses protocol {proto}, but this Host supports only {PROTO}"
        raise UnsupportedProtocol(Reason(text, "unsupported_protocol", got=proto, supported=PROTO))
    return Hello(
        fw=field(message, "fw", str),
        board=field(message, "board", str),
        zephyr=field(message, "zephyr", str),
        trace_buffer=or_none(number, message, "trace_buffer", TRACE_BUFFER),
        build=build_id(message),
    )


def _beat(message: Mapping[str, object]) -> Beat:
    return Beat(seq=field(message, "seq", int), uptime_ms=number(message, "uptime_ms", UINT64))


def _boot(message: Mapping[str, object]) -> Boot:
    return Boot(
        hz=number(message, "hz", HZ),
        records=number(message, "records", UINT32),
        lost=number(message, "lost", UINT32),
        main=or_none(number, message, "main", UINT64),
        ready=or_none(number, message, "ready", UINT64),
    )


def _init(message: Mapping[str, object]) -> Init:
    return Init(
        level=init_level(message),
        fn=number(message, "fn", ADDRESS),
        dev=or_none(field, message, "dev", str),
        span=span(message),
        result=number(message, "result", INT32),
    )


def _threads(message: Mapping[str, object]) -> Threads:
    return Threads(
        cycles=number(message, "cycles", UINT64),
        records=number(message, "records", UINT32),
        lost=number(message, "lost", UINT32),
    )


def _thread(message: Mapping[str, object]) -> Thread:
    stack = number(message, "stack", STACK)
    return Thread(
        id=number(message, "id", ADDRESS),
        name=or_none(field, message, "name", str),
        prio=number(message, "prio", INT32),
        cycles=number(message, "cycles", UINT64),
        stack=stack,
        used=or_none(number, message, "used", range(stack + 1)),
    )


def _metrics(message: Mapping[str, object]) -> Metrics:
    return Metrics(
        sources=tuple(source(name) for name in field(message, "sources", list)),
        records=number(message, "records", UINT32),
        lost=number(message, "lost", UINT32),
        heaps_full=field(message, "heaps_full", bool),
    )


def _metric(message: Mapping[str, object]) -> Metric:
    # A JSON object, which object_pairs_hook has made into pairs.
    values: tuple[tuple[str, object], ...] = field(message, "values", tuple)
    if not all(key.isprintable() for key, _ in values):
        raise ProtocolError(f"the name of a value has control characters: {[key for key, _ in values]!r}")
    return Metric(
        source=source(message.get("source")),
        id=number(message, "id", ADDRESS),
        name=or_none(field, message, "name", str),
        values=tuple((key, or_none(number, {key: value}, key, UINT64)) for key, value in values),
    )


def _trace(message: Mapping[str, object]) -> Trace:
    return Trace(
        bytes=number(message, "bytes", UINT32),
        lost=number(message, "lost", UINT32),
        address=number(message, "address", ADDRESS_SIZE),
    )


PARSERS: dict[str, Callable[[Mapping[str, object]], Message]] = {
    "hello": _hello,
    "boot": _boot,
    "init": _init,
    "threads": _threads,
    "thread": _thread,
    "metrics": _metrics,
    "metric": _metric,
    "beat": _beat,
    "trace": _trace,
}


def build_id(message: Mapping[str, object]) -> str:
    build = field(message, "build", str)
    if not BUILD_ID.fullmatch(build):
        raise ProtocolError(f"not a build ID: {build!r}")
    return build


def source(name: object) -> str:
    if name not in SOURCES:
        raise ProtocolError(f"unknown source of metrics: {name!r}")
    return name


def init_level(message: Mapping[str, object]) -> str:
    level = field(message, "level", str)
    if level not in INIT_LEVELS:
        raise ProtocolError(f"unknown initialization level: {level!r}")
    return level


def span(message: Mapping[str, object]) -> Span | None:
    start = or_none(number, message, "start", UINT64)
    end = or_none(number, message, "end", UINT64)
    if (start is None) != (end is None):
        raise ProtocolError(f"only one of start and end is null: {start}, {end}")
    return None if start is None or end is None else Span(start, end)


def field[T](message: Mapping[str, object], key: str, kind: type[T]) -> T:
    value = message.get(key)
    # type() and not isinstance(), because True is an int in Python.
    if type(value) is not kind:
        raise ProtocolError(f"{key} must be {kind.__name__}, got {value!r}")
    if isinstance(value, str) and not value.isprintable():
        raise ProtocolError(f"{key} has control characters: {value!r}")
    return value


def number(message: Mapping[str, object], key: str, allowed: range) -> int:
    value = field(message, key, int)
    if value not in allowed:
        raise ProtocolError(f"{key} is out of range: {value}")
    return value


def or_none[E, T](
    parse: Callable[[Mapping[str, object], str, E], T], message: Mapping[str, object], key: str, expected: E
) -> T | None:
    if key in message and message[key] is None:
        return None
    return parse(message, key, expected)
