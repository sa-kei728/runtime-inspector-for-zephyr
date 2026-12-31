"""Inspects a Zephyr Target over TCP."""

import argparse
import contextlib
import io
import itertools
import math
import os
import shutil
import signal
import socket
import sys
import threading
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO, cast

from .api import LONGEST_TRACE_MS
from .backend import Backend, Settings, read_names
from .boot import report
from .compare import DEFAULT_LIMIT_MS, DEFAULT_LIMIT_PERCENT, Limits, compare, limit, render, warnings
from .compare_usage import (
    DEFAULT_LIMIT_BYTES,
    DEFAULT_LIMIT_CPU,
    UsageLimits,
    compare_usage,
    render_usage,
    usage_warnings,
)
from .completion import SHELLS, write as write_completion
from .connection import DEFAULT_PORT, open_target, request_trace
from .elf import ElfError, OtherBuild, check_build, function_names, variable_names
from .history import History, HistoryError, default_file
from .intervals import ThreadChoiceError, analyze, render as render_intervals
from .measurement import Measurement, from_messages
from .metrics import Look, compare_looks, render as render_metrics
from .output import OUTPUT_CLOSED, Output, OutputClosed
from .protocol import Beat, Boot, Hello, Init, Message, Messages, Metrics, ProtocolError, Threads, Trace
from .result_file import ResultFileError, from_json, to_json, usage_to_json
from .server import PAGES, Server, read_pages
from .threads import DEFAULT_STACK_LIMIT, Sample, compare_samples, thread_table
from .top import follow
from .usage import Usage, UsageError, from_looks, looks as usage_looks, report as report_usage, wait_for
from .words import LANGUAGES, Words, language_of_this_computer
from .zephyr_tree import SAVED_FOR_PERFETTO, ZephyrTree, ZephyrTreeError, stopping

if sys.platform == "win32":
    import ctypes
    import msvcrt
    from ctypes import wintypes

WORSE = 3  # exit code of compare
INTERRUPTED = 130  # exit code of a command that Ctrl+C ended before it was done, as after SIGINT in a shell
LIMIT_HELP = "allow {} (default: %(default)s)"
HOW_TO_GET_TKINTER = "On Debian and Ubuntu, sudo apt install python3-tk installs it. zri top shows the same without it."

# The args of the commands are a Namespace, whose values only argparse knows: make_parser() sets their types.


@contextlib.contextmanager
def connect(args: argparse.Namespace) -> Iterator[tuple[Hello, Messages, socket.socket]]:
    """Show what the Target is. Give its hello, the messages that follow, and the connection."""
    with open_target(args.host, args.port, args.timeout) as (hello, messages, connection):
        print(f"firmware {hello.fw} on {hello.board}", flush=True)
        yield hello, messages, connection


def take[T](count: int | None, items: Iterable[T]) -> Iterator[T]:
    """Give this many of the items, or all when count is None."""
    numbers = itertools.count() if count is None else range(count)
    return (item for _, item in zip(numbers, items))


def watch(args: argparse.Namespace) -> None:
    with connect(args) as (_, messages, _):
        beats = (message for message, _ in messages if isinstance(message, Beat))
        for beat in take(args.count, beats):
            print(f"beat {beat.seq} at {beat.uptime_ms} ms", flush=True)


class NamesFrom:
    """The names in the file of --elf. A file that cannot be used is found before there is a connection."""

    def __init__(self, file: Path | None, find: Callable[[bytes], dict[int, str]]):
        self.data = file.read_bytes() if file else None
        self.names = {} if self.data is None else find(self.data)

    def of(self, hello: Hello) -> dict[int, str]:
        """Return the names, or none and a warning when the file is from another build than the firmware."""
        try:
            self.check(hello)
        except OtherBuild as error:
            print(f"warning: names are not shown: {error}", file=sys.stderr)
            return {}
        return self.names

    def check(self, hello: Hello) -> None:
        if self.data is not None:
            check_build(self.data, hello.build)


def boot(args: argparse.Namespace) -> None:
    elf = NamesFrom(args.elf, function_names)
    with connect(args) as (hello, messages, _):
        if args.save:
            elf.check(hello)  # do not keep wrong names
        names = elf.of(hello)
        records, inits = next(messages)
        if not isinstance(records, Boot):
            sys.exit("error: the firmware has no boot records. Build it with CONFIG_ZRI_BOOT=y.")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    # read_messages() gives the boot with its Init records.
    measurement = from_messages(now, hello, records, cast(list[Init], inits), names)
    print(report(measurement, args.by_time))
    if args.save:
        save_new(args.save, to_json(measurement))


def save_new(path: Path, text: str) -> None:
    with open(path, "x", encoding="utf-8", newline="\n") as file:
        file.write(text)


def usage(args: argparse.Namespace) -> None:
    elf = NamesFrom(args.elf, variable_names)
    if args.save and args.save.exists():  # found before the wait, not after it
        raise FileExistsError(f"{args.save} already exists")
    with connect(args) as (hello, messages, _):
        if args.save:
            elf.check(hello)  # do not keep wrong names
        names = elf.of(hello)
        begin = "" if args.from_seconds is None else f", from {args.from_seconds:g} s after the boot"
        print(f"measuring for {args.seconds:g} s{begin}", flush=True)
        start, end = wait_for(usage_looks(messages), args.seconds, args.from_seconds)
    found = from_looks(datetime.now(timezone.utc).replace(microsecond=0), hello, start, end, names)
    print(report_usage(found))
    if args.save:
        save_new(args.save, usage_to_json(found))


def looks[M: Message, R: Message](messages: Messages, kind: type[M]) -> Iterator[tuple[M, list[R]]]:
    """Give the messages of this kind with their records, or nothing when the firmware does not send them."""
    # A Target sends all that it reports before its first beat.
    before_beat = itertools.takewhile(lambda message: not isinstance(message[0], Beat), messages)
    first = next((message for message in before_beat if isinstance(message[0], kind)), None)
    if first:
        # read_messages() gives each message with the records of its own kind, which the casts say.
        yield cast(tuple[M, list[R]], first)
        yield from (cast(tuple[M, list[R]], message) for message in messages if isinstance(message[0], kind))


def show_looks[M: Message, R: Message](
    args: argparse.Namespace,
    kind: type[M],
    error: str,
    table_for: Callable[[Hello], Callable[[tuple[M, list[R]], tuple[M, list[R]]], str]],
) -> None:
    """Show a table for each two looks in a row. table_for(hello) gives the function that makes it."""
    with connect(args) as (hello, messages, _):
        table = table_for(hello)
        found: Iterator[tuple[M, list[R]]] = looks(messages, kind)
        first = next(found, None)
        if first is None:
            sys.exit(f"error: {error}")
        pairs = itertools.pairwise(itertools.chain([first], found))
        show_each(take(args.count, (table(before, after) for before, after in pairs)))


def threads(args: argparse.Namespace) -> None:
    fits = fits_on_terminal()

    def table(before: Sample, after: Sample) -> str:
        return thread_table(compare_samples(before, after), after[0].lost, args.stack_limit, fits)

    error = "the firmware does not report its threads. Build it with CONFIG_ZRI_THREADS=y."
    show_looks(args, Threads, error, lambda _: table)


def metrics(args: argparse.Namespace) -> None:
    elf = NamesFrom(args.elf, variable_names)
    fits = fits_on_terminal()

    def table_for(hello: Hello) -> Callable[[Look, Look], str]:
        names = elf.of(hello)
        return lambda before, after: render_metrics(compare_looks(before, after, names), fits)

    error = "the firmware does not report metrics. Build it with CONFIG_ZRI_METRICS=y."
    show_looks(args, Metrics, error, table_for)


def understands_escapes(output: TextIO) -> bool:
    """Tell whether escape sequences work there. A Windows console shows them as text until they are turned on."""
    if not output.isatty():
        return False
    # mypy skips what only Windows has in such a block, but not what follows an early return.
    if sys.platform == "win32":
        console = wintypes.HANDLE(msvcrt.get_osfhandle(output.fileno()))
        mode = wintypes.DWORD()
        ctypes.windll.kernel32.GetConsoleMode(console, ctypes.byref(mode))
        enable_virtual_terminal_processing = 4
        return bool(ctypes.windll.kernel32.SetConsoleMode(console, mode.value | enable_virtual_terminal_processing))
    return True


def fits_on_terminal() -> Callable[[str], bool] | None:
    """Return a function that tells whether a text can be replaced once it is shown. None: nothing is replaced."""
    if not understands_escapes(sys.stdout):
        return None

    def fits(text: str) -> bool:
        columns, lines = shutil.get_terminal_size()
        return screen_height(text, columns) < lines  # the cursor is on the line below the text

    return fits


def screen_height(text: str, columns: int) -> int:
    """Return how many lines of a terminal the text takes."""
    return sum(max(1, math.ceil(len(line) / columns)) for line in text.split("\n"))


def show_each(texts: Iterable[str]) -> None:
    """Print one text after another. On a terminal, each takes the place of the one before."""
    can_replace = understands_escapes(sys.stdout)
    separator = ""
    for text in texts:
        print(separator + text, flush=True)
        separator = "\n"
        if can_replace:
            columns = shutil.get_terminal_size().columns
            separator = f"\x1b[{screen_height(text, columns)}F\x1b[J"  # go up to the first line, and erase from there


def zephyr_tree(args: argparse.Namespace) -> ZephyrTree:
    root = args.zephyr or os.environ.get("ZEPHYR_BASE")
    if not root:
        raise ZephyrTreeError("name the source tree of the firmware's Zephyr with --zephyr or ZEPHYR_BASE")
    return ZephyrTree(Path(root))


def trace(args: argparse.Namespace) -> None:
    zephyr = zephyr_tree(args)
    if args.save.exists():
        raise FileExistsError(f"{args.save} already exists")
    with connect(args) as (hello, messages, connection):
        if hello.trace_buffer is None:
            sys.exit("error: the firmware cannot record a trace. Build it with CONFIG_ZRI_TRACE=y.")
        zephyr.check_version(hello.zephyr)
        print(f"recording for {args.ms} ms", flush=True)
        request_trace(connection, args.ms, args.timeout)
        found = next(message for message in messages if isinstance(message[0], Trace))
        recorded, data = cast(tuple[Trace, bytes], found)  # read_messages() gives a trace with its data
    zephyr.save(args.save, data, recorded.address)
    try:
        events = zephyr.decode(args.save)
        zephyr.convert(args.save)
    except (OSError, ZephyrTreeError) as error:
        raise ZephyrTreeError(f"{error}\nThe data of the trace is in {args.save}") from error

    print(f"saved {len(events)} events of {(events[-1].time - events[0].time) / 1e6:.3f} ms to {args.save}\n")
    if recorded.lost:
        print(
            f"Not recorded: {recorded.lost} more. "
            f"Raise CONFIG_ZRI_TRACE_BUFFER_SIZE (now {hello.trace_buffer}) to record them."
        )
    print(f"Open {args.save / SAVED_FOR_PERFETTO} at https://ui.perfetto.dev, or find out why a thread runs late:")
    print(f"  {program()} intervals {args.save} THREAD")


def intervals(args: argparse.Namespace) -> None:
    events = zephyr_tree(args).decode(args.folder)
    print(render_intervals(analyze(events, args.thread)))


def read_result(path: Path) -> Measurement | Usage:
    try:
        return from_json(path.read_bytes())
    except ResultFileError as error:
        raise ResultFileError(f"{path}: {error}") from error


def compare_results(args: argparse.Namespace) -> int:
    old, new = read_result(args.old), read_result(args.new)
    if type(old) is not type(new):
        made = ["usage --save" if isinstance(result, Usage) else "boot --save" for result in (old, new)]
        raise ResultFileError(f"{args.old} was made by {made[0]}, but {args.new} by {made[1]}")
    if isinstance(old, Usage):
        return compare_usages(args, old, cast(Usage, new))  # both are of one type, as checked above
    new = cast(Measurement, new)
    for warning in warnings(old, new):
        print(f"warning: {warning}", file=sys.stderr)
    comparison = compare(old, new, Limits(args.limit_percent, args.limit_ms))
    print(render(comparison))
    return WORSE if comparison.is_worse else 0


def compare_usages(args: argparse.Namespace, old: Usage, new: Usage) -> int:
    for warning in usage_warnings(old, new):
        print(f"warning: {warning}", file=sys.stderr)
    comparison = compare_usage(old, new, UsageLimits(args.limit_percent, args.limit_bytes, args.limit_cpu))
    print(render_usage(comparison))
    if comparison.lacking:
        # Not a success: otherwise, a check in CI would end without a word when somebody changes a setting.
        lacking = " and ".join(comparison.lacking)
        sys.exit(f"error: {args.new} has no {lacking}, but {args.old} has. Build both with the same settings.")
    return WORSE if comparison.worse else 0


def program() -> str:
    """Return how the user starts this program."""
    return "zri" if Path(sys.argv[0]).stem == "zri" else "python3 -m zri"


def version() -> str:
    """Return the version of the release that this Host is from. scripts/make_release.py writes the file."""
    file = Path(__file__).with_name("VERSION")
    return file.read_text(encoding="utf-8").strip() if file.is_file() else "(not a release)"


def completion(args: argparse.Namespace) -> None:
    print(write_completion(args.shell, make_parser()), end="")


def tcp_port(text: str) -> int:
    port = int(text)
    if port not in range(2**16):
        raise ValueError
    return port


def serve(args: argparse.Namespace) -> int:
    if args.elf:
        read_names(args.elf)  # to find a wrong file at once
    has_zephyr = args.zephyr or os.environ.get("ZEPHYR_BASE")
    zephyr = zephyr_tree(args) if has_zephyr else None
    history = None if args.no_history else History(args.history, args.history_limit * 10**6)
    # Without the data of the Target after a bug, do not go on with what gets old.
    backend = Backend(Settings(args.timeout, args.elf, zephyr, history), lambda: server.shutdown())
    with contextlib.closing(backend), Server(args.http_port, backend, read_pages(PAGES)) as server:
        print(f"serving http://{server.server_name}:{server.server_port}/ until Ctrl+C", flush=True)
        if history:
            print(f"keeping the history in {history.file}, up to {args.history_limit} MB", flush=True)
        if args.host:
            backend.choose(args.host, args.port)
        else:
            print("no target yet. Choose one on the page", flush=True)
        with stopping(backend.conversions):
            server.serve_forever()
        return 1


def top(args: argparse.Namespace) -> int:
    if args.elf:
        read_names(args.elf)  # to find a wrong file at once
    if not understands_escapes(sys.stdout):
        print("error: zri top needs a terminal that understands escape sequences", file=sys.stderr)
        return 1
    if sys.platform == "win32":
        signal.signal(signal.SIGINT, signal.default_int_handler)  # to put the terminal back before the end
    failed = threading.Event()
    settings = Settings(args.timeout, args.elf, None, None)
    with contextlib.closing(Backend(settings, failed.set, say=lambda _: None)) as backend:
        backend.choose(args.host, args.port)
        return follow(backend, Words(args.lang or language_of_this_computer()), failed, sys.stdout)


def window(args: argparse.Namespace) -> int:
    if args.elf:
        read_names(args.elf)  # to find a wrong file at once
    try:
        import tkinter  # Some systems have it in a package of its own.

        from .window import show
    except ImportError as error:
        print(f"error: zri window needs tkinter: {error}\n{HOW_TO_GET_TKINTER}", file=sys.stderr)
        return 1
    failed = threading.Event()
    settings = Settings(args.timeout, args.elf, None, None)
    with contextlib.closing(Backend(settings, failed.set, say=lambda _: None)) as backend:
        if args.host:
            backend.choose(args.host, args.port)
        try:
            return show(backend, Words(args.lang or language_of_this_computer()), failed, args.host, args.port)
        except tkinter.TclError as error:
            print(f"error: cannot show a window: {error}\nzri top shows the same in the terminal.", file=sys.stderr)
            return 1


def positive_integer(text: str) -> int:
    value = int(text)
    if value < 1:
        raise ValueError
    return value


def recording_time(text: str) -> int:
    ms = int(text)
    if ms not in range(1, LONGEST_TRACE_MS + 1):
        raise ValueError
    return ms


def megabytes(text: str) -> int:
    value = int(text)
    if value not in range(1, 10**6 + 1):
        raise ValueError
    return value


def seconds(text: str) -> float:
    value = float(text)
    if not 0 < value <= 86_400:  # false for NaN too
        raise ValueError
    return value


type Commands = argparse._SubParsersAction[argparse.ArgumentParser]  # what add_subparsers() returns


def make_parser() -> argparse.ArgumentParser:
    connection = argparse.ArgumentParser(add_help=False)
    connection.add_argument("--port", type=tcp_port, default=DEFAULT_PORT, help="TCP port of the Target (default: %(default)s)")
    connection.add_argument(
        "--timeout", type=seconds, default=10.0, metavar="S",
        help="give up when the Target is silent for S seconds (default: %(default)g)",
    )  # fmt: skip

    target = argparse.ArgumentParser(add_help=False, parents=[connection])
    target.add_argument("host", help="address of the Target")

    zephyr = argparse.ArgumentParser(add_help=False)
    zephyr.add_argument(
        "--zephyr", type=Path, metavar="FOLDER",
        help="source tree of the Zephyr version that the firmware was built with (default: ZEPHYR_BASE)",
    )  # fmt: skip

    parser = argparse.ArgumentParser(prog=program(), description=__doc__)
    parser.add_argument("--version", action="version", version=f"zri {version()}")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    add_watch(commands, target)
    add_boot(commands, target)
    add_threads(commands, target)
    add_metrics(commands, target)
    add_usage(commands, target)
    add_trace(commands, target, zephyr)
    add_serve(commands, connection, zephyr)
    add_top(commands, target)
    add_window(commands, connection)
    add_intervals(commands, zephyr)
    add_compare(commands)
    add_completion(commands)
    return parser


def add_watch(commands: Commands, target: argparse.ArgumentParser) -> None:
    watch_parser = commands.add_parser("watch", parents=[target], help="show the beats of the Target")
    watch_parser.add_argument("--count", type=positive_integer, metavar="N", help="exit after N beats")
    watch_parser.set_defaults(run=watch)


def add_boot(commands: Commands, target: argparse.ArgumentParser) -> None:
    boot_parser = commands.add_parser("boot", parents=[target], help="show how long each boot step took")
    boot_parser.add_argument("--elf", type=Path, metavar="FILE", help="show function names from this firmware file")
    boot_parser.add_argument("--by-time", action="store_true", help="show the slowest steps first")
    boot_parser.add_argument("--save", type=Path, metavar="FILE", help="save the result to this new file (needs --elf)")
    boot_parser.set_defaults(run=boot, wrong_usage=boot_parser.error)


def add_threads(commands: Commands, target: argparse.ArgumentParser) -> None:
    threads_parser = commands.add_parser("threads", parents=[target], help="show the CPU and stack use of each thread")
    threads_parser.add_argument("--count", type=positive_integer, metavar="N", help="exit after N tables")
    threads_parser.add_argument(
        "--stack-limit", type=limit, default=str(DEFAULT_STACK_LIMIT), metavar="P",
        help="warn when a thread has used more than P%% of its stack (default: %(default)s)",
    )  # fmt: skip
    threads_parser.set_defaults(run=threads)


def add_metrics(commands: Commands, target: argparse.ArgumentParser) -> None:
    metrics_parser = commands.add_parser(
        "metrics", parents=[target], help="show the memory, CPU, network, and other statistics of Zephyr"
    )
    metrics_parser.add_argument("--count", type=positive_integer, metavar="N", help="exit after N looks")
    metrics_parser.add_argument(
        "--elf", type=Path, metavar="FILE", help="show the names of heaps and slabs from this firmware file"
    )
    metrics_parser.set_defaults(run=metrics)


def add_usage(commands: Commands, target: argparse.ArgumentParser) -> None:
    usage_parser = commands.add_parser(
        "usage", parents=[target], help="measure the CPU, stack, and heap use for some time, to compare it"
    )
    usage_parser.add_argument(
        "--seconds", type=seconds, default=10.0, metavar="S", help="measure for S seconds (default: %(default)g)"
    )
    usage_parser.add_argument(
        "--from", type=seconds, metavar="S", dest="from_seconds",
        help="begin when the firmware has been up for S seconds (default: at once)",
    )  # fmt: skip
    usage_parser.add_argument("--elf", type=Path, metavar="FILE", help="show the names of heaps from this firmware file")
    usage_parser.add_argument("--save", type=Path, metavar="FILE", help="save the result to this new file (needs --elf)")
    usage_parser.set_defaults(run=usage, wrong_usage=usage_parser.error)


def add_trace(commands: Commands, target: argparse.ArgumentParser, zephyr: argparse.ArgumentParser) -> None:
    trace_parser = commands.add_parser(
        "trace", parents=[target, zephyr], help="record what the threads do, and save it"
    )
    trace_parser.add_argument("--save", type=Path, metavar="FOLDER", required=True, help="save to this new folder")
    trace_parser.add_argument(
        "--ms", type=recording_time, default=1000, metavar="N", help="record for N ms (default: %(default)s)"
    )
    trace_parser.set_defaults(run=trace)


def add_serve(commands: Commands, connection: argparse.ArgumentParser, zephyr: argparse.ArgumentParser) -> None:
    serve_parser = commands.add_parser(
        "serve", parents=[connection, zephyr], help="stay connected, and show the data in a browser on this computer"
    )
    serve_parser.add_argument("host", nargs="?", help="address of the Target. Without it, choose one on the page")
    serve_parser.add_argument("--elf", type=Path, metavar="FILE", help="show names from this firmware file")
    serve_parser.add_argument(
        "--http-port", type=tcp_port, default=8243, metavar="N", help="0 takes any free port (default: %(default)s)"
    )
    serve_parser.add_argument(
        "--history", type=Path, metavar="FILE", help="keep the metrics in this file (default: %(default)s)",
        default=default_file(),
    )
    serve_parser.add_argument(
        "--history-limit", type=megabytes, default=1000, metavar="MB",
        help="delete the oldest metrics when the file gets larger (default: %(default)s)",
    )  # fmt: skip
    serve_parser.add_argument("--no-history", action="store_true", help="do not keep the metrics")
    serve_parser.set_defaults(run=serve)


def add_top(commands: Commands, target: argparse.ArgumentParser) -> None:
    top_parser = commands.add_parser(
        "top", parents=[target], help="stay connected, and show what matters on the whole terminal"
    )
    add_overview(top_parser)
    top_parser.set_defaults(run=top)


def add_window(commands: Commands, connection: argparse.ArgumentParser) -> None:
    window_parser = commands.add_parser(
        "window", parents=[connection], help="stay connected, and show what matters in a window of the desktop"
    )
    window_parser.add_argument("host", nargs="?", help="address of the Target (default: choose it in the window)")
    add_overview(window_parser)
    window_parser.set_defaults(run=window)


def add_overview(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--elf", type=Path, metavar="FILE", help="show names from this firmware file")
    parser.add_argument(
        "--lang", choices=LANGUAGES, metavar="LANGUAGE",
        help="show everything in this language: en or ja (default: language of this computer)",
    )  # fmt: skip


def add_intervals(commands: Commands, zephyr: argparse.ArgumentParser) -> None:
    intervals_parser = commands.add_parser(
        "intervals", parents=[zephyr], help="show how regularly a thread runs, and what delayed it"
    )
    intervals_parser.add_argument("folder", type=Path, metavar="FOLDER", help="result of trace --save")
    intervals_parser.add_argument("thread", metavar="THREAD", help="name of the thread, or its ID, such as 0x20000430")
    intervals_parser.set_defaults(run=intervals)


def add_compare(commands: Commands) -> None:
    compare_parser = commands.add_parser(
        "compare", help="show what got slower, or uses more, between two saved results",
        description=f"Shows what got slower, or uses more, between two saved results. Exits with {WORSE} when a time "
        "or the use of memory grew by more than both of its limits, or the use of the CPU by more than its limit.",
    )  # fmt: skip
    compare_parser.add_argument("old", type=Path, metavar="OLD", help="result of boot or usage --save before the change")
    compare_parser.add_argument("new", type=Path, metavar="NEW", help="result of the same command after the change")
    for option, default, letter, what in (
        ("--limit-percent", DEFAULT_LIMIT_PERCENT, "P", "P%% more time or memory"),
        ("--limit-ms", DEFAULT_LIMIT_MS, "M", "M ms more time"),
        ("--limit-bytes", DEFAULT_LIMIT_BYTES, "B", "B bytes more memory"),
        ("--limit-cpu", DEFAULT_LIMIT_CPU, "C", "C points more of the CPU"),
    ):
        # A string, so that argparse converts the default with type, as it does with what the user gives.
        compare_parser.add_argument(
            option, type=limit, default=str(default), metavar=letter, help=LIMIT_HELP.format(what)
        )
    compare_parser.set_defaults(run=compare_results)


def add_completion(commands: Commands) -> None:
    completion_parser = commands.add_parser("completion", help="write what a shell needs to complete the command zri")
    completion_parser.add_argument("shell", choices=SHELLS)
    completion_parser.set_defaults(run=completion)


def main() -> int:
    # None: closed before the start, as with 2>&-. print() and argparse would write to the standard output instead,
    # so what is for the standard error goes nowhere. A name may have what the encoding does not: as sys.stderr does.
    with (
        open(os.devnull, "w", errors="backslashreplace")
        if sys.stderr is None
        else contextlib.nullcontext(sys.stderr)
    ) as error_stream:
        # None for the standard output, as with >&-, stays: run_command() reports it.
        output, errors = None if sys.stdout is None else Output(sys.stdout), Output(error_stream)
        # They have what zri, argparse, and the servers of Python use.
        with contextlib.redirect_stdout(cast(TextIO, output)), contextlib.redirect_stderr(cast(TextIO, errors)):
            try:
                code = run_and_flush()
            except OutputClosed:
                return OUTPUT_CLOSED
    # A thread of serve may have found one closed.
    return OUTPUT_CLOSED if errors.is_closed or (output is not None and output.is_closed) else code


def run_and_flush() -> int:
    try:
        try:
            return run_command()
        finally:
            # What is left in a buffer would fail only when Python ends.
            for stream in (sys.stdout, sys.stderr):
                if stream is not None:
                    stream.flush()
    except OSError as error:  # from a flush, or from the report of an error
        print(f"error: {error}", file=sys.stderr)
        return 1


def run_command() -> int:
    args = make_parser().parse_args()
    if args.run in (boot, usage) and args.save and not args.elf:
        args.wrong_usage("--save needs --elf, because addresses differ in each build")
    if sys.stdout is None:  # after what --version and --help need
        print("error: there is no standard output", file=sys.stderr)
        return 1
    # Names come from the Target, and the encoding of a redirected output may not have all their characters.
    # It is a TextIOWrapper, or the Output around it, which has all that the one inside has.
    cast(io.TextIOWrapper, sys.stdout).reconfigure(errors="backslashreplace")
    if sys.platform == "win32":
        # Python would act on Ctrl+C only after the wait for the Target, which may take minutes.
        # Let Windows end the program at once instead.
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    try:
        code = args.run(args) or 0
        sys.stdout.flush()  # Ctrl+C can also come while the result waits for its reader
        return code
    except (OSError, ProtocolError, ElfError, HistoryError, ResultFileError, ThreadChoiceError, UsageError, ZephyrTreeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        # Ctrl+C is how these end. The others have not given their result.
        return 0 if args.run in (watch, threads, metrics, serve, top, window) else INTERRUPTED


if __name__ == "__main__":
    sys.exit(main())
