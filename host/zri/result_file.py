"""Converts a boot or the usage of a Target to and from the JSON text of a result file.

Everything read from a file is checked here.
"""

import json
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta

from .measurement import Measurement, Step
from .protocol import HZ, INT32, STACK, UINT32, UINT64, ProtocolError, field, init_level, number, or_none, span
from .reason import Reason, reason_of
from .usage import HeapsUse, HeapUse, ThreadsUse, ThreadUse, Usage

# When a format changes, give it a new number, and keep reading the files with the ones before (D-062).
BOOT_FORMAT = 1
USAGE_FORMAT = 2


class ResultFileError(Exception):
    """The file is not a result that this Host can read."""


def to_json(measurement: Measurement) -> str:
    return json.dumps(
        {
            "format": BOOT_FORMAT,
            "time": measurement.time.isoformat(),
            "fw": measurement.fw,
            "board": measurement.board,
            "zephyr": measurement.zephyr,
            "hz": measurement.hz,
            "lost": measurement.lost,
            "main": measurement.main,
            "ready": measurement.ready,
            "steps": [
                {
                    "level": step.level,
                    "function": step.function,
                    "device": step.device,
                    "start": step.span.start if step.span else None,
                    "end": step.span.end if step.span else None,
                    "result": step.result,
                }
                for step in measurement.steps
            ],
        },
        indent=2,
    ) + "\n"  # fmt: skip


def usage_to_json(usage: Usage) -> str:
    threads, heaps = usage.threads, usage.heaps
    return json.dumps(
        {
            "format": USAGE_FORMAT,
            "time": usage.time.isoformat(),
            "fw": usage.fw,
            "board": usage.board,
            "zephyr": usage.zephyr,
            "start_ms": usage.start_ms,
            "end_ms": usage.end_ms,
            "threads": threads and {
                "cycles": threads.cycles,
                "lost": threads.lost,
                "items": [
                    {"name": thread.name, "cycles": thread.cycles, "stack": thread.stack, "used": thread.used}
                    for thread in threads.items
                ],
            },
            "heaps": heaps and {
                "full": heaps.full,
                "items": [{"name": heap.name, "most_used": heap.most_used, "size": heap.size} for heap in heaps.items],
            },
        },
        indent=2,
    ) + "\n"  # fmt: skip


def from_json(data: bytes) -> Measurement | Usage:
    try:
        parsed: object = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ResultFileError(Reason("not JSON, or damaged", "result_not_json")) from error
    try:
        saved = _check_object(parsed)
        version = field(saved, "format", int)
        if version not in READERS:
            supported = " and ".join(map(str, READERS))
            text = f"the file has format {version}, but this Host supports only {supported}"
            raise ResultFileError(Reason(text, "result_format", version=version, supported=supported))
        return READERS[version](saved)
    except ProtocolError as error:
        reason = reason_of(error)
        if not reason.kind:
            reason = Reason(reason, "result_damaged", detail=str(reason))
        raise ResultFileError(reason) from error


def _measurement(saved: dict[str, object]) -> Measurement:
    return Measurement(
        time=_utc_time(saved),
        fw=field(saved, "fw", str),
        board=field(saved, "board", str),
        zephyr=field(saved, "zephyr", str),
        hz=number(saved, "hz", HZ),
        lost=number(saved, "lost", UINT32),
        main=or_none(number, saved, "main", UINT64),
        ready=or_none(number, saved, "ready", UINT64),
        steps=tuple(_step(step) for step in field(saved, "steps", list)),
    )


def _step(item: object) -> Step:
    saved = _check_object(item)
    return Step(
        level=init_level(saved),
        function=field(saved, "function", str),
        device=or_none(field, saved, "device", str),
        span=span(saved),
        result=number(saved, "result", INT32),
    )


def _usage(saved: dict[str, object]) -> Usage:
    return Usage(
        time=_utc_time(saved),
        fw=field(saved, "fw", str),
        board=field(saved, "board", str),
        zephyr=field(saved, "zephyr", str),
        start_ms=(start_ms := number(saved, "start_ms", UINT64)),
        end_ms=number(saved, "end_ms", range(start_ms, UINT64.stop)),
        threads=or_none(_threads, saved, "threads", dict),
        heaps=or_none(_heaps, saved, "heaps", dict),
    )


def _threads(saved: Mapping[str, object], key: str, kind: type[object]) -> ThreadsUse:
    threads = _check_object(field(saved, key, kind))  # kind is dict, so this only tells the type
    return ThreadsUse(
        number(threads, "cycles", UINT64),
        number(threads, "lost", UINT32),
        tuple(_thread(thread) for thread in field(threads, "items", list)),
    )


def _thread(item: object) -> ThreadUse:
    saved = _check_object(item)
    stack = number(saved, "stack", STACK)
    return ThreadUse(
        name=field(saved, "name", str),
        cycles=number(saved, "cycles", UINT64),
        stack=stack,
        used=or_none(number, saved, "used", range(stack + 1)),
    )


def _heaps(saved: Mapping[str, object], key: str, kind: type[object]) -> HeapsUse:
    heaps = _check_object(field(saved, key, kind))  # kind is dict, so this only tells the type
    return HeapsUse(field(heaps, "full", bool), tuple(_heap(heap) for heap in field(heaps, "items", list)))


def _heap(item: object) -> HeapUse:
    saved = _check_object(item)
    return HeapUse(
        name=field(saved, "name", str),
        most_used=or_none(number, saved, "most_used", UINT64),
        size=or_none(number, saved, "size", UINT64),
    )


READERS: dict[int, Callable[[dict[str, object]], Measurement | Usage]] = {
    BOOT_FORMAT: _measurement,
    USAGE_FORMAT: _usage,
}


def _utc_time(saved: dict[str, object]) -> datetime:
    text = field(saved, "time", str)
    try:
        time = datetime.fromisoformat(text)
    except ValueError as error:
        reason = Reason(f"time is not in ISO 8601: {text!r}", "result_time_format", time=text)
        raise ResultFileError(reason) from error
    if time.utcoffset() != timedelta(0):
        raise ResultFileError(Reason(f"time is not in UTC: {text!r}", "result_time_zone", time=text))
    return time


def _check_object(saved: object) -> dict[str, object]:
    if type(saved) is not dict:
        got = f"{saved!r:.80}"
        raise ResultFileError(Reason(f"expected an object, got {got}", "result_not_object", got=got))
    return saved
