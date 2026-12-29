"""Keeps what a Target has reported over time in an SQLite file, up to a limit."""

import contextlib
import heapq
import json
import os
import sqlite3
import statistics
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from operator import itemgetter
from pathlib import Path, PurePath
from time import monotonic, sleep
from typing import NamedTuple, cast
from urllib.parse import quote_from_bytes

from .falling import Space
from .metrics import Group, Load, Report
from .protocol import Hello
from .threads import Row

VERSION = 1  # When this changes, convert a file with one before when it is opened (D-062).
BUSY_S = 1  # how long to wait for another zri serve that writes to the same file
DELETED_AT_ONCE = 100  # looks

# A run is the time from one start of a Target to the next. A look has one number for each name of its layout.
# The times are in ms since 1970. missing_since is the time of the look before, when some are missing in between.
SCHEMA = f"""
CREATE TABLE runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    address TEXT NOT NULL, fw TEXT NOT NULL, board TEXT NOT NULL, zephyr TEXT NOT NULL,
    beat_time INTEGER NOT NULL, uptime_ms REAL NOT NULL
);
CREATE TABLE layouts (id INTEGER PRIMARY KEY, run INTEGER NOT NULL, kind TEXT NOT NULL, names TEXT NOT NULL);
CREATE INDEX layouts_of_run ON layouts (run, kind);
CREATE TABLE looks (
    id INTEGER PRIMARY KEY, layout INTEGER NOT NULL, time INTEGER NOT NULL, data TEXT NOT NULL,
    missing_since INTEGER, missing_because TEXT
);
CREATE INDEX looks_over_time ON looks (layout, time);
CREATE INDEX gaps ON looks (layout) WHERE missing_since IS NOT NULL;
PRAGMA user_version = {VERSION};
"""


class HistoryError(Exception):
    """The file cannot be used."""


class Name(NamedTuple):
    """What a number is, such as the used bytes of a heap."""

    source: str  # threads, or a source of metrics
    id: str
    name: str
    field: str

    @property
    def kind(self) -> str:
        return "threads" if self.source == "threads" else "metrics"


Values = Mapping[Name, float | None]  # None: not measured, or not known


@dataclass(frozen=True)
class Origin:
    address: str
    hello: Hello

    @property
    def columns(self) -> tuple[str, str, str, str]:
        return self.address, self.hello.fw, self.hello.board, self.hello.zephyr


def thread_values(rows: list[Row]) -> Values:
    return {
        Name("threads", hex(row.thread.id), row.name, field): value
        for row in rows
        for field, value in (
            ("cpu_percent", _percent(row.cpu)),
            ("stack_used", row.thread.used),
            ("stack_size", row.thread.stack),
            ("priority", row.thread.prio),
        )
    }


def metric_values(report: Report) -> Values:
    values: dict[Name, float | None] = {}
    for source, items in report.items.items():
        for item in items:
            if isinstance(item, Load):
                values[Name(source, str(item.cpu), str(item.cpu), "percent")] = _percent(item.percent)
            elif isinstance(item, Group):
                for counter in item.counters:
                    values[Name(source, hex(item.id), item.name, counter.name)] = counter.value
            else:
                for field in ("used", "free", "most_used"):
                    values[Name(source, hex(item.id), item.name, field)] = getattr(item, field)
    return values


def _percent(value: Fraction | None) -> float | None:
    return None if value is None else round(float(value), 2)


def has_restarted(uptime_before: float, elapsed: float, uptime: float) -> bool:
    """Tell whether a Target started again between two beats. All times are in seconds.

    If it ran on, its uptime is about uptime_before + elapsed. If it started again, it is elapsed at most.
    The limit is halfway, because the clocks of the Target and of this computer do not run exactly alike.
    """
    return uptime < elapsed + uptime_before / 2


def default_file() -> Path:
    if sys.platform == "win32":
        folder = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local"
    else:
        folder = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(folder, "zri", "history.sqlite")


class History:
    """Writes to the file, for one Target at a time. The thread that talks to the Target holds the lock while it does.

    What goes wrong while writing is kept in error, and does not stop that thread.
    """

    def __init__(self, file: Path, limit: int):
        self.file = file.absolute()
        self.limit = limit  # bytes
        self.error: str | None = None
        self.lock = threading.Lock()
        self.run: int | None = None  # ID of the run that goes on now
        self._origin: Origin | None = None
        self._is_first_beat = False
        self._unsaved: list[tuple[str, int, Values, str | None]] = []  # kind, time, values, why some are missing
        self._missing: dict[str, str] = {}  # why looks are missing before the next one of each kind
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            if self.file.exists():
                _when_free(lambda: _refuse_other_file(self.file))  # before anything is set or written
            self._db = sqlite3.connect(self.file, BUSY_S, isolation_level=None, check_same_thread=False)
            try:
                self._open()
            except BaseException:
                self._db.close()
                raise
        except (OSError, sqlite3.Error) as error:
            raise HistoryError(f"cannot keep the history in {self.file}: {error}") from error

    def _open(self) -> None:
        _when_free(self._prepare)
        with self._transaction():
            if _is_empty_or_history(self._db):
                for statement in SCHEMA.split(";"):
                    self._db.execute(statement)
            self._forget_oldest()
        self._db.execute("PRAGMA incremental_vacuum").fetchall()  # the limit may have been higher before

    def _prepare(self) -> None:
        self._db.execute("PRAGMA auto_vacuum = INCREMENTAL")  # counts only for a new file
        self._db.execute("PRAGMA journal_mode = WAL")  # readers and the writer do not wait for each other
        self._db.execute("PRAGMA synchronous = NORMAL")

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    @property
    def size(self) -> int:
        """The bytes of the file, and of what SQLite has yet to move into it."""
        files = self.file, self.file.with_name(f"{self.file.name}-wal")
        return sum(file.stat().st_size for file in files if file.exists())

    def connected(self, origin: Origin) -> None:
        self.interrupted("disconnected" if self._origin else "stopped")
        if origin != self._origin:
            self.run = None
        self._origin = origin
        self._is_first_beat = True
        self._unsaved = []

    def left(self) -> None:
        """The run does not go on, unless the same Target comes back."""
        self.run = None

    def interrupted(self, reason: str) -> None:
        """Looks are missing from now until the next one."""
        self._missing = dict.fromkeys(("threads", "metrics"), reason)

    def add(self, kind: str, time: datetime, values: Values) -> None:
        """Keep a look in memory until the next beat."""
        self._unsaved.append((kind, _ms(time), values, self._missing.pop(kind, None)))

    def save(self, time: datetime, uptime_ms: int, restarted: bool | None) -> None:
        """Save the looks before this beat.

        The first beat of a connection tells whether the Target has restarted. None: this is the first connection.
        """
        try:
            if self._is_first_beat and restarted is not False:
                self.run = self._run_that_goes_on(_ms(time), uptime_ms) if restarted is None else None
            self._is_first_beat = False
            if self._unsaved:
                before = self.run
                try:
                    with self._transaction():
                        # Known before the commit, because others read the file and this without the lock.
                        self.run = self._save(_ms(time), uptime_ms)
                except sqlite3.Error:
                    self.run = before
                    raise
        except sqlite3.Error as error:
            self.interrupted("not_saved")
            if self.error is None:
                print(f"cannot save the history: {error}", flush=True)
            self.error = str(error)
        else:
            self.error = None
        self._unsaved = []

    def _run_that_goes_on(self, time: int, uptime_ms: int) -> int | None:
        """Return the run that an earlier zri serve has saved, if the Target has not started again since then."""
        found = self._db.execute(
            "SELECT id, beat_time, uptime_ms FROM runs WHERE (address, fw, board, zephyr) = (?, ?, ?, ?)"
            " ORDER BY beat_time DESC LIMIT 1",
            cast(Origin, self._origin).columns,  # connected() comes before save()
        ).fetchone()
        if not found:
            return None
        run, time_before, uptime_before = found
        elapsed = max(0, time - time_before)
        return None if has_restarted(uptime_before / 1000, elapsed / 1000, uptime_ms / 1000) else run

    def _save(self, time: int, uptime_ms: int) -> int:
        run = self.run
        beat = time, float(uptime_ms)  # an integer of SQLite has only 63 bits
        # Another zri serve may have deleted the run, when this Target was away for long.
        if not self._db.execute("UPDATE runs SET beat_time = ?, uptime_ms = ? WHERE id = ?", (*beat, run)).rowcount:
            added = self._db.execute(
                "INSERT INTO runs (address, fw, board, zephyr, beat_time, uptime_ms) VALUES (?, ?, ?, ?, ?, ?)",
                (*cast(Origin, self._origin).columns, *beat),  # connected() comes before save()
            )
            run = cast(int, added.lastrowid)  # an INSERT that did not raise has one
        run = cast(int, run)  # without one, the UPDATE finds nothing, and the INSERT makes one
        for kind, look_time, values, reason in self._unsaved:
            names = sorted(values)  # the threads come in the order of their load
            since = reason and _last_look(self._db, run, kind)
            self._db.execute(
                "INSERT INTO looks (layout, time, data, missing_since, missing_because) VALUES (?, ?, ?, ?, ?)",
                (self._layout(run, kind, _json(names)), look_time, _json([values[name] for name in names]),
                 since, since and reason),
            )  # fmt: skip
        self._forget_oldest()
        return run

    def _layout(self, run: int, kind: str, names: str) -> int:
        layout = run, kind, names
        found = self._db.execute("SELECT id FROM layouts WHERE (run, kind, names) = (?, ?, ?)", layout).fetchone()
        if found:
            return found[0]
        added = self._db.execute("INSERT INTO layouts (run, kind, names) VALUES (?, ?, ?)", layout)
        return cast(int, added.lastrowid)  # an INSERT that did not raise has one

    def _forget_oldest(self) -> None:
        """Delete the oldest looks of all runs. SQLite uses their place in the file for the next ones."""
        while self._used() > self.limit:
            deleted = self._db.execute(
                "DELETE FROM looks WHERE id IN (SELECT id FROM looks ORDER BY id LIMIT ?)", (DELETED_AT_ONCE,)
            ).rowcount
            self._db.execute("DELETE FROM layouts WHERE NOT EXISTS (SELECT 1 FROM looks WHERE layout = layouts.id)")
            self._db.execute("DELETE FROM runs WHERE NOT EXISTS (SELECT 1 FROM layouts WHERE run = runs.id)")
            if not deleted:
                break

    def _used(self) -> int:
        return self._db.execute(
            "SELECT (page_count - freelist_count) * page_size"
            " FROM pragma_page_count, pragma_freelist_count, pragma_page_size"
        ).fetchone()[0]


def _when_free(do: Callable[[], None]) -> None:
    """Do it again while another zri serve switches the same new file to WAL. SQLite does not always wait for that."""
    until = monotonic() + BUSY_S
    while True:
        try:
            return do()
        except sqlite3.OperationalError as error:
            is_busy = error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY  # the other bits say why
            if not is_busy or monotonic() > until:
                raise
        sleep(0.01)


def _uri(file: PurePath) -> str:
    """The URI of an absolute path, for SQLite."""
    # Path.as_uri() puts the server of a UNC path where a URI has its host, and SQLite refuses such a URI.
    path = quote_from_bytes(os.fsencode(file.as_posix()), safe="/:")
    return f"file://{path}" if path.startswith("/") else f"file:///{path}"  # the second is for a drive


def _refuse_other_file(file: Path) -> None:
    """Raise if the file is neither empty nor a history, and leave every byte of it as it is."""
    # When the last connection that can write closes, SQLite moves what is in the -wal file into the file. A program
    # that was stopped may have left one, or a journal to roll back. Without them, such a connection changes nothing,
    # and removes the files that it has made itself.
    unfinished = any(Path(f"{file.resolve()}{suffix}").exists() for suffix in ("-wal", "-journal"))
    uri = f"{_uri(file)}?mode={'ro' if unfinished else 'rw'}"
    with contextlib.closing(sqlite3.connect(uri, BUSY_S, isolation_level=None, uri=True)) as db:
        try:
            db.execute("BEGIN")  # another zri serve may be making the tables just now
            _is_empty_or_history(db)
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise
            raise sqlite3.DatabaseError(
                f"a program was stopped while it was writing to the file, and left {file.name}-journal. "
                "Open the file once with the program that made it, or give another file to --history"
            ) from error


def _is_empty_or_history(db: sqlite3.Connection) -> bool:
    """Return True for an empty database and False for a history. Raise for any other."""
    [version] = db.execute("PRAGMA user_version").fetchone()
    [tables] = db.execute("SELECT count(*) FROM sqlite_schema").fetchone()
    if version == 0 and tables == 0:
        return True
    # Other programs number their files too.
    with contextlib.closing(sqlite3.connect(":memory:")) as history:
        history.executescript(SCHEMA)
        needed = _columns(history)
    if version != VERSION or not needed <= _columns(db):
        raise sqlite3.DatabaseError("it is from another version of zri, or from another program")
    return False


def _columns(db: sqlite3.Connection) -> set[tuple[str, str]]:
    return set(
        db.execute(
            "SELECT tables.name, columns.name FROM sqlite_schema AS tables, pragma_table_info(tables.name) AS columns"
            " WHERE tables.type = 'table'"
        )
    )


def _last_look(db: sqlite3.Connection, run: int, kind: str) -> int | None:
    return db.execute(
        "SELECT max((SELECT max(time) FROM looks WHERE layout = layouts.id)) FROM layouts WHERE (run, kind) = (?, ?)",
        (run, kind),
    ).fetchone()[0]


@dataclass(frozen=True)
class Run:
    id: int
    address: str
    fw: str
    board: str
    zephyr: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class Missing:
    """A time without looks."""

    start_ms: int
    end_ms: int
    reason: str


@dataclass(frozen=True)
class Details:
    run: Run
    interval_ms: float | None  # between two looks. None: there is only one
    gaps: list[Missing]
    names: list[Name]


@dataclass(frozen=True)
class Point:
    """The values of a short time."""

    time_ms: int
    average: float
    low: float
    high: float
    starts_segment: bool  # a value is missing between the point before and this one, or within this one


class Reader:
    """Reads the file, in any thread, while it is written."""

    def __init__(self, file: Path):
        self._db = sqlite3.connect(f"{_uri(file)}?mode=ro", BUSY_S, isolation_level=None, uri=True)
        self._db.execute("BEGIN")  # so that all it reads is from the same moment

    def runs(self, id: int | None = None) -> list[Run]:
        """Return the latest run first."""
        found = self._db.execute(
            """
            SELECT runs.id, address, fw, board, zephyr, min(start), max(end)
            FROM runs JOIN (
                SELECT run,
                    (SELECT min(time) FROM looks WHERE layout = layouts.id) AS start,
                    (SELECT max(time) FROM looks WHERE layout = layouts.id) AS end
                FROM layouts WHERE :id IS NULL OR run = :id
            ) ON run = runs.id
            GROUP BY runs.id ORDER BY max(end) DESC
            """,
            {"id": id},
        )
        return [Run(*columns) for columns in found]

    def details(self, id: int) -> Details | None:
        found: list[Run] | list[None] = self.runs(id) or [None]
        [run] = found
        if run is None:
            return None
        layouts = self._db.execute(
            "SELECT id, kind, names FROM layouts WHERE run = ? ORDER BY kind, id", (id,)
        ).fetchall()
        kind = layouts[0][1]  # the looks of both kinds come and stay away together
        of_kind = _json([layout for layout, of, _ in layouts if of == kind])
        gaps = self._db.execute(
            "SELECT missing_since, time, missing_because FROM looks INDEXED BY gaps"
            " WHERE layout IN (SELECT value FROM json_each(?)) AND missing_since >= ? ORDER BY time",
            (of_kind, run.start_ms),
        )
        latest = self._db.execute(
            "SELECT time FROM looks WHERE layout = ? ORDER BY time DESC LIMIT 100", (layouts[0][0],)
        ).fetchall()
        intervals = [after - before for (after,), (before,) in zip(latest, latest[1:])]
        names = {Name(*name) for _, _, names in layouts for name in json.loads(names)}
        return Details(
            run, statistics.median(intervals) if intervals else None, [Missing(*gap) for gap in gaps], sorted(names)
        )

    def spaces(self, run: int) -> Iterator[tuple[float, dict[tuple[str, str], Space | None]]]:
        """Go through the looks at the heaps and memory slabs, with the time in seconds since 1970."""
        layouts = self._db.execute("SELECT id, names FROM layouts WHERE (run, kind) = (?, 'metrics')", (run,))
        # The index has the looks of each layout in order. Sorting those of all layouts would take long.
        return heapq.merge(*(self._spaces(*layout) for layout in layouts.fetchall()), key=itemgetter(0))

    def _spaces(self, layout: int, names: str) -> Iterator[tuple[float, dict[tuple[str, str], Space | None]]]:
        places = {tuple(name): place for place, name in enumerate(json.loads(names))}
        memories = [
            ((source, id), place, places[source, id, name, "used"])
            for (source, id, name, field), place in places.items()
            if source in ("heap", "slab") and field == "free"
        ]
        for time, data in self._db.execute("SELECT time, data FROM looks WHERE layout = ? ORDER BY time", (layout,)):
            values = json.loads(data)
            spaces = {}
            for key, free_place, used_place in memories:
                free, used = values[free_place], values[used_place]
                spaces[key] = None if free is None or used is None else Space(free, free + used)
            yield time / 1000, spaces

    def points(self, run: int, name: Name, shows_change: bool, start_ms: int, end_ms: int, most: int) -> list[Point]:
        """Return at most this many points. With shows_change, they show how much the value has changed since
        the look before."""
        layouts = self._db.execute("SELECT id, names FROM layouts WHERE (run, kind) = (?, ?)", (run, name.kind))
        places = {}
        for layout, names in layouts:
            names = json.loads(names)
            # A look without this value counts too, because the line must not go on over it.
            places[layout] = f"$[{names.index(list(name))}]" if list(name) in names else None
        # SQLite does the work, because a week has more than 600,000 looks.
        value = "value"
        if shows_change:
            value = "CASE WHEN missing_since IS NULL THEN value - lag(value) OVER (ORDER BY time) END"
        found = self._db.execute(
            f"""
            WITH places AS MATERIALIZED (
                SELECT CAST(key AS INTEGER) AS place_layout, value AS place FROM json_each(:places)
            ),
            found AS (
                SELECT time, missing_since, json_extract(data, place) AS value
                FROM places CROSS JOIN looks ON layout = place_layout
                WHERE time BETWEEN :start AND :end
            ),
            shown AS (SELECT time, missing_since, {value} AS value FROM found)
            SELECT min(CASE WHEN value IS NOT NULL THEN time END), avg(value), min(value), max(value),
                max(missing_since IS NOT NULL OR value IS NULL)
            FROM shown GROUP BY (time - :start) / :width ORDER BY min(time)
            """,
            {"places": json.dumps(places), "start": start_ms, "end": end_ms,
             "width": max(1, -(-(end_ms - start_ms + 1) // most))},
        )  # fmt: skip
        points = []
        starts_segment = True
        for time, average, low, high, is_broken in found:
            starts_segment = starts_segment or bool(is_broken)
            if time is not None:
                points.append(Point(time, average, low, high, starts_segment))
                starts_segment = False
        return points


@contextlib.contextmanager
def reading(file: Path) -> Iterator[Reader]:
    try:
        reader = Reader(file)
        with contextlib.closing(reader._db):
            yield reader
    except sqlite3.Error as error:
        raise HistoryError(f"cannot read the history in {file}: {error}") from error


def _json(value: object) -> str:
    return json.dumps(value, separators=(",", ":"))


def _ms(time: datetime) -> int:
    return round(time.timestamp() * 1000)
