"""Answers the requests of the web page with what the backend knows. The answers are ready to become JSON."""

import contextlib
import json
import re
from collections.abc import Callable, Hashable, Iterator, Mapping
from datetime import datetime, timezone
from fractions import Fraction
from http import HTTPStatus
from typing import cast

from .backend import Backend, CannotRecord, Reports, Snapshot
from .compare import Change, DEFAULT_LIMIT_MS, DEFAULT_LIMIT_PERCENT, Limits, compare, limit, warnings
from .compare_usage import Change as UsageChange
from .compare_usage import DEFAULT_LIMIT_BYTES, DEFAULT_LIMIT_CPU, UsageLimits, compare_usage, usage_warnings
from .connection import DEFAULT_PORT
from .falling import Fall, Space, past_falls
from .history import Details, History, HistoryError, Name, Reader, Run, reading
from .measurement import Measurement, Step
from .metrics import NEEDS, Group, Item, Load, compare_looks
from .reason import Reason, reason_of
from .result_file import ResultFileError, from_json, to_json
from .threads import compare_samples
from .usage import Usage

LONGEST_TRACE_MS = 600_000
MOST_POINTS = 5000
HOST = re.compile(r"[^\s:/\x00-\x1f\x7f]{1,253}")
SQLITE_INT = range(2**63)
TRACE_OPTION = "CONFIG_ZRI_TRACE=y"

# An answer, ready to become a JSON object.
type Answer = dict[str, object]


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, reason: str):
        super().__init__(reason)
        self.status = status


def said(key: str, reason: str | None) -> Answer:
    """Return the English text, and what the dashboard needs to say it in its language, when that is known."""
    code = reason.code if isinstance(reason, Reason) else None
    return {key: reason, **({f"{key}_reason": code} if code else {})}


def target(backend: Backend) -> Answer:
    now = backend.snapshot
    reports = now.reports
    return {
        "address": now.address,
        "state": _state(now),
        **said("error", now.error),
        **said("elf_error", now.elf_error),
        "firmware": reports and {
            "fw": reports.hello.fw,
            "board": reports.hello.board,
            "zephyr": reports.hello.zephyr,
            "can_trace": reports.hello.trace_buffer is not None,
        },
        "updated": reports and reports.time.isoformat(),
        "uptime_ms": reports.beat.uptime_ms if reports and reports.beat else None,
        "gaps": [
            {"start": gap.start.isoformat(), "end": gap.end and gap.end.isoformat(), "restarted": gap.restarted}
            for gap in now.gaps
        ],
    }  # fmt: skip


def choose_target(backend: Backend, request: object) -> Answer:
    request = _object(request)
    host, port = request.get("host"), request.get("port", DEFAULT_PORT)
    if not isinstance(host, str) or not HOST.fullmatch(host):
        text = "host must be a name or an IPv4 address, without the port"
        raise ApiError(HTTPStatus.BAD_REQUEST, Reason(text, "host_invalid"))
    if type(port) is not int or port not in range(1, 2**16):
        text = "port must be a whole number from 1 to 65535"
        raise ApiError(HTTPStatus.BAD_REQUEST, Reason(text, "port_invalid"))
    backend.choose(host, port)
    return target(backend)


def boot(backend: Backend) -> Answer:
    reports, measurement = _reported(backend.snapshot, lambda reports: reports.boot, "CONFIG_ZRI_BOOT=y")
    return {
        **_origin(measurement),
        "lost": measurement.lost,
        "main_ms": _number(measurement.reached_ms(measurement.main)),
        "ready_ms": _number(measurement.reached_ms(measurement.ready)),
        "counted_from_step": None if measurement.origin is None else measurement.origin + 1,
        "steps": [_step(measurement, step) for step in measurement.steps],
        # Without the names, results of two builds cannot be compared.
        "result": json.loads(to_json(measurement)) if reports.names.functions else None,
    }


def threads(backend: Backend) -> Answer:
    reports, looks = _reported(backend.snapshot, lambda reports: reports.threads, "CONFIG_ZRI_THREADS=y")
    return {
        # The time is there whenever the threads are.
        "updated": cast(datetime, reports.threads_time).isoformat(),
        "lost": looks[1][0].lost,
        "threads": [
            {
                "id": hex(row.thread.id),
                "name": row.name,
                "priority": row.thread.prio,
                "cpu_percent": _number(row.cpu),
                "stack_size": row.thread.stack,
                "stack_used": row.thread.used,
            }
            for row in compare_samples(*looks)
        ],
    }


def metrics(backend: Backend) -> Answer:
    reports, looks = _reported(backend.snapshot, lambda reports: reports.metrics, "CONFIG_ZRI_METRICS=y")
    report = compare_looks(*looks, reports.names.variables)
    return {
        # The time is there whenever the metrics are.
        "updated": cast(datetime, reports.metrics_time).isoformat(),
        "lost_slabs": report.lost_slabs,
        "heaps_full": report.heaps_full,
        "sources": {
            source: {
                "collected": source in report.items,
                **said("needs", None if source in report.items else need),
                "items": [_metric(source, item, reports.falls) for item in report.items.get(source, [])],
            }
            for source, need in NEEDS.items()
        },
    }


def trace(backend: Backend) -> Answer:
    now = backend.snapshot
    recording = now.recording
    reason = _lacks(TRACE_OPTION) if _cannot_trace(now) else backend.why_not_record(now)
    if recording is None:
        return {"state": "none", **said("cannot_start", reason)}
    return {
        "state": recording.state,
        **said("cannot_start", reason),
        "ms": recording.ms,
        "events": recording.events,
        "lost": recording.lost,
        **said("error", recording.error),
    }


def trace_file(backend: Backend) -> bytes:
    recording = backend.snapshot.recording
    if recording is None or recording.state != "ready":
        raise ApiError(HTTPStatus.NOT_FOUND, Reason("there is no finished trace", "no_finished_trace"))
    return recording.data


def start_trace(backend: Backend, request: object) -> Answer:
    ms = _object(request).get("ms")
    if type(ms) is not int or ms not in range(1, LONGEST_TRACE_MS + 1):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"ms must be a whole number from 1 to {LONGEST_TRACE_MS}")
    if _cannot_trace(backend.snapshot):
        raise ApiError(HTTPStatus.NOT_FOUND, _lacks(TRACE_OPTION))
    try:
        backend.record(ms)
    except CannotRecord as error:
        raise ApiError(HTTPStatus.CONFLICT, reason_of(error)) from error
    return trace(backend)


def compare_results(backend: Backend, request: object) -> Answer:
    old, new = _results(request, Measurement, "zri boot")
    limits = Limits(
        _limit(request, "limit_percent", DEFAULT_LIMIT_PERCENT), _limit(request, "limit_ms", DEFAULT_LIMIT_MS)
    )
    comparison = compare(old, new, limits)

    def change(of: Change) -> Answer:
        return {
            "name": of.name,
            "old_ms": _number(of.old),
            "new_ms": _number(of.new),
            "increase_ms": _number(of.increase),
            "slower": of.is_slower(comparison.limits),
        }

    found = warnings(old, new)
    return {
        "old": _origin(old),
        "new": _origin(new),
        "warnings": found,
        "warning_reasons": [warning.code for warning in found],
        "worse": comparison.is_worse,
        "no_longer_ready": comparison.no_longer_ready,
        "reached": [change(of) for of in comparison.reached],
        "changed": [change(of) for of in comparison.changed],
        "not_comparable": [change(of) for of in comparison.not_comparable],
        "same_time": comparison.same_time,
        "added": [_step(new, step) for step in comparison.added],
        "removed": [_step(old, step) for step in comparison.removed],
        "results": [
            {"name": after.name, "old": before.result, "new": after.result} for before, after in comparison.results
        ],
    }


def compare_usages(backend: Backend, request: object) -> Answer:
    old, new = _results(request, Usage, "zri usage")
    limits = UsageLimits(
        _limit(request, "limit_percent", DEFAULT_LIMIT_PERCENT),
        _limit(request, "limit_bytes", DEFAULT_LIMIT_BYTES),
        _limit(request, "limit_cpu", DEFAULT_LIMIT_CPU),
    )
    comparison = compare_usage(old, new, limits)

    def rows(changes: list[UsageChange]) -> list[Answer]:
        return [
            {
                "name": of.name,
                "old": _number(of.old),
                "new": _number(of.new),
                "increase": _number(of.increase),
                "worse": of.worse,
            }
            for of in changes
        ]

    found = usage_warnings(old, new)
    return {
        "old": {**_origin(old), "start_ms": old.start_ms, "end_ms": old.end_ms},
        "new": {**_origin(new), "start_ms": new.start_ms, "end_ms": new.end_ms},
        "warnings": found,
        "warning_reasons": [warning.code for warning in found],
        "worse": bool(comparison.worse),
        "lacking": comparison.lacking,
        "cpu": rows(comparison.cpu),
        "stacks": rows(comparison.stacks),
        "heaps": rows(comparison.heaps),
        "stack_sizes": rows(comparison.sizes),
        "added": comparison.added,
        "removed": comparison.removed,
    }


def _results[T](request: object, kind: type[T], command: str) -> list[T]:
    """Return the two results of a request, which must both be of this kind."""
    request = _object(request)
    results: list[T] = []
    for key in ("old", "new"):
        try:
            result = from_json(json.dumps(request.get(key)).encode())
        except ResultFileError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, reason_of(error).within(key)) from error
        if not isinstance(result, kind):
            reason = Reason(f"this is not a result of {command}", "result_wrong_command", command=command)
            raise ApiError(HTTPStatus.BAD_REQUEST, reason.within(key))
        results.append(result)
    return results


def history(backend: Backend, query: Mapping[str, str]) -> Answer:
    kept = _history(backend)
    with _read_history(kept) as reader:
        runs = reader.runs()
    return {
        "file": str(kept.file),
        "size_bytes": kept.size,
        "limit_bytes": kept.limit,
        **said("error", kept.error),
        "runs": [_run(kept, run) for run in runs],
    }


def history_run(backend: Backend, query: Mapping[str, str]) -> Answer:
    kept = _history(backend)
    with _read_history(kept) as reader:
        details = _details(reader, query)
    return {
        **_run(kept, details.run),
        "interval_ms": details.interval_ms,
        "gaps": [
            {"start": _iso(gap.start_ms), "end": _iso(gap.end_ms), "reason": gap.reason} for gap in details.gaps
        ],
        "values": [name._asdict() for name in details.names],
    }


def history_falls(backend: Backend, query: Mapping[str, str]) -> Answer:
    with _read_history(_history(backend)) as reader:
        details = _details(reader, query)
        # A dict with narrower keys is not a Mapping[Hashable, ...] for mypy, although past_falls() only reads it.
        spaces = cast(Iterator[tuple[float, Mapping[Hashable, Space | None]]], reader.spaces(details.run.id))
        falls = past_falls(spaces)
    names = {(name.source, name.id): name.name for name in details.names}
    # The keys of the falls are those that spaces() gives: the source and the ID.
    keyed = [(cast(tuple[str, str], fall.key), fall) for fall in falls]
    return {
        "falls": [
            {
                "source": key[0],
                "id": key[1],
                "name": names[key],
                "since": _iso(fall.since * 1000),
                "until": _iso(fall.until * 1000),
                "goes_on": fall.goes_on,
                "free": fall.free,
            }
            for key, fall in keyed
        ]
    }


def history_points(backend: Backend, query: Mapping[str, str]) -> Answer:
    kept = _history(backend)
    try:
        name = Name(*(query[field] for field in Name._fields))
    except KeyError as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{error.args[0]} is missing") from error
    show = query.get("show", "value")
    if show not in ("value", "change"):
        raise ApiError(HTTPStatus.BAD_REQUEST, "show must be value or change")
    start, end = _whole_number(query, "from_ms"), _whole_number(query, "to_ms")
    most = _whole_number(query, "points", 500)
    if start > end or most not in range(1, MOST_POINTS + 1):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"from_ms must be before to_ms, and points from 1 to {MOST_POINTS}")
    with _read_history(kept) as reader:
        run = _details(reader, query).run.id
        points = reader.points(run, name, show == "change", start, end, most)
    return {
        "points": [
            {
                "time_ms": p.time_ms,
                "average": p.average,
                "low": p.low,
                "high": p.high,
                "starts_segment": p.starts_segment,
            }
            for p in points
        ]
    }


def _history(backend: Backend) -> History:
    if backend.history is None:
        raise ApiError(HTTPStatus.NOT_FOUND, Reason("zri serve runs with --no-history", "no_history"))
    return backend.history


@contextlib.contextmanager
def _read_history(kept: History) -> Iterator[Reader]:
    try:
        with reading(kept.file) as reader:
            yield reader
    except HistoryError as error:
        reason = Reason(str(error), "history_unreadable", file=str(kept.file), detail=str(error.__cause__))
        raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, reason) from error


def _details(reader: Reader, query: Mapping[str, str]) -> Details:
    details = reader.details(_whole_number(query, "run"))
    if details is None:
        text = "there is no such run. It may have been deleted for newer ones"
        raise ApiError(HTTPStatus.NOT_FOUND, Reason(text, "no_such_run"))
    return details


def _run(kept: History, run: Run) -> Answer:
    return {
        "run": run.id,
        "address": run.address,
        "fw": run.fw,
        "board": run.board,
        "zephyr": run.zephyr,
        "start": _iso(run.start_ms),
        "end": _iso(run.end_ms),
        "goes_on": run.id == kept.run,
    }


def _iso(ms: float) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def _whole_number(query: Mapping[str, str], key: str, default: int | None = None) -> int:
    text = query.get(key, default)
    try:
        # int() raises the TypeError that is caught here when there is neither a text nor a default.
        if (value := int(cast(str | int, text))) in SQLITE_INT:
            return value
    except (TypeError, ValueError):
        pass
    raise ApiError(HTTPStatus.BAD_REQUEST, f"{key} must be a whole number")


def _state(snapshot: Snapshot) -> str:
    if snapshot.address is None:
        return "no_target"
    if not snapshot.is_connected:
        return "disconnected"
    recording = snapshot.recording
    return "recording" if recording and recording.state in ("requested", "recording") else "connected"


def _reported[T](snapshot: Snapshot, get: Callable[[Reports], T | None], option: str) -> tuple[Reports, T]:
    """Return the last report that get() picks, which may be from before the connection ended."""
    reports = snapshot.reports
    found = get(reports) if reports else None
    if reports and found:
        return reports, found
    # A Target sends all that it reports before its first beat.
    if reports and reports.beat:
        raise ApiError(HTTPStatus.NOT_FOUND, _lacks(option))
    if snapshot.address is None:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, Reason("no target has been chosen", "no_target_chosen"))
    waiting = Reason("the Target has not sent this yet", "not_sent_yet")
    raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, snapshot.error or waiting)


def _cannot_trace(snapshot: Snapshot) -> bool:
    return snapshot.reports is not None and snapshot.reports.hello.trace_buffer is None


def _lacks(option: str) -> Reason:
    text = f"the firmware does not report this. Build it with {option}."
    return Reason(text, "lacks_option", option=option)


def _origin(measurement: Measurement | Usage) -> Answer:
    return {
        "time": measurement.time.isoformat(),
        "fw": measurement.fw,
        "board": measurement.board,
        "zephyr": measurement.zephyr,
    }


def _step(measurement: Measurement, step: Step) -> Answer:
    return {
        "level": step.level,
        "function": step.function,
        "device": step.device,
        "ms": _number(measurement.step_ms(step)),
        "result": step.result,
    }


def _metric(source: str, item: Item, falls: Mapping[tuple[str, int], Fall]) -> Answer:
    if isinstance(item, Load):
        return {"cpu": item.cpu, "percent": _number(item.percent)}
    if isinstance(item, Group):
        counters = [{"name": c.name, "value": c.value, "change": c.change} for c in item.counters]
        return {"id": hex(item.id), "name": item.name, "values": counters}
    fall = falls.get((source, item.id))
    return {
        "id": hex(item.id),
        "name": item.name,
        "used": item.used,
        "free": item.free,
        "most_used": item.most_used,
        # Only a memory that was measured has a fall.
        "falling": fall and _fall(fall, cast(int, item.free)),
    }


def _fall(fall: Fall, free: int) -> Answer:
    left = fall.seconds_left(free)
    return {
        "since": datetime.fromtimestamp(fall.since, timezone.utc).isoformat(),
        "left_ms": None if left is None else left * 1000,
    }


def _number(value: Fraction | int | None) -> float | None:
    return None if value is None else float(value)


def _object(request: object) -> dict[str, object]:
    if type(request) is not dict:
        raise ApiError(HTTPStatus.BAD_REQUEST, "expected a JSON object")
    return request


def _limit(request: object, key: str, default: int) -> Fraction:
    value = _object(request).get(key, default)
    try:
        if type(value) not in (int, float):
            raise ValueError
        return limit(cast(float, value))  # an int or a float, as checked above
    except (ValueError, OverflowError) as error:
        reason = Reason(f"{key} must be a number of at least 0", "limit_invalid", key=key)
        raise ApiError(HTTPStatus.BAD_REQUEST, reason) from error
