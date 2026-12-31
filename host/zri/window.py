"""Shows what matters about the Target in a window of the desktop, and keeps it up to date.

It says the same as the terminal screen in top.py. Both get it from overview.py and words.py.
"""

import contextlib
import ctypes
import gc
import sys
import threading
import tkinter as tk
from collections.abc import Sequence
from datetime import datetime, timezone
from fractions import Fraction
from tkinter import font, ttk
from types import TracebackType
from typing import Literal

from .backend import Backend
from .connection import why_no_host, why_no_port
from .overview import FULL, KEPT, MOST_MEMORIES, MOST_THREADS, Missing, NamedMemory, Overview, Trend, overview_of
from .reason import Reason
from .threads import Row
from .words import LANGUAGE_NAMES, LANGUAGES, Words, clock, in_bytes, percent

UPDATE_MS = 1000
TITLE = "Runtime Inspector for Zephyr"

GREEN, YELLOW, RED, GRAY, LIGHT = "#0a7a1c", "#8a5a00", "#c01818", "#606060", "#dcdcdc"
STATE_COLORS = {"connected": GREEN, "recording": YELLOW, "disconnected": RED, "no_target": GRAY}
CPU_COLORS = ("#1f6fd0", "#c05000", "#0a7a1c", "#8a3ab0")

THREAD_COLUMNS = ("thread", "cpu", "stack", "used")
MEMORY_COLUMNS = ("name", "kind", "share", "used", "change")


def show(backend: Backend, words: Words, failed: threading.Event, host: str | None, port: int) -> int:
    """Show the window until the user closes it. Return the exit code. Raises tk.TclError where there is no desktop."""
    _use_all_pixels()
    window = Window(backend, words, failed, host or "", port)
    window.root.mainloop()
    error = window.error
    # Tcl aborts the program if another thread, here that of the backend, is the one that frees the window.
    del window
    gc.collect()
    if error:
        raise error
    return 1 if failed.is_set() else 0


def _use_all_pixels() -> None:
    """Without this, Windows enlarges a picture of the window on a screen with small pixels, and it gets blurred."""
    if sys.platform == "win32":
        with contextlib.suppress(OSError):
            ctypes.windll.shcore.SetProcessDpiAwareness(1)


class Window:
    def __init__(self, backend: Backend, words: Words, failed: threading.Event, host: str, port: int):
        self._backend, self._words, self._failed = backend, words, failed
        self._trend = Trend()
        self._invalid: Reason | None = None  # why the last input is no target
        self.error: BaseException | None = None  # what ended the window
        self.root = tk.Tk()
        self.root.title(TITLE)
        # Without this, tkinter prints an error, and goes on with a window that no longer changes.
        self.root.report_callback_exception = self._end
        self.host, self.port = tk.StringVar(self.root, host), tk.StringVar(self.root, str(port))
        self._bold = font.nametofont("TkDefaultFont").copy()
        self._bold.configure(weight="bold")
        line = font.nametofont("TkDefaultFont").metrics("linespace")
        ttk.Style(self.root).configure("Treeview", rowheight=round(line * 1.4))
        self._gap = line // 2
        self._make_parts(line)
        self.update()

    def _make_parts(self, line: int) -> None:
        page = ttk.Frame(self.root, padding=self._gap)
        page.pack(fill="both", expand=True)
        self._bar(page)
        self.state = ttk.Label(page, font=self._bold)
        self.firmware = ttk.Label(page)
        self.notes = ttk.Label(page)
        for label in (self.state, self.firmware, self.notes):
            label.pack(fill="x", pady=(self._gap // 2, 0))
        self.warnings = ttk.Label(page, foreground=RED)
        self.warnings.pack(fill="x")
        self.body = ttk.Frame(page)
        self.body.pack(fill="both", expand=True)
        self.graph = tk.Canvas(self.body, height=line * 6, background="white", highlightthickness=0)
        self.threads = Table(self.body, THREAD_COLUMNS, MOST_THREADS, self._bold, line)
        self.memories = Table(self.body, MEMORY_COLUMNS, MOST_MEMORIES, self._bold, line)
        # What is packed last gives up its space first: the graph, and not the tables.
        self.memories.pack(side="bottom", fill="x")
        self.threads.pack(side="bottom", fill="x")
        self.graph.pack(fill="both", expand=True, pady=self._gap)
        page.bind("<Configure>", lambda event: self._wrap(event.width - 2 * self._gap))
        self.root.update_idletasks()  # finds the height that the parts need
        most = self.root.winfo_screenheight() - line * 6  # the title and the taskbar need a place too
        self.root.geometry(f"{line * 50}x{min(line * 46, most)}")
        self.root.minsize(line * 40, min(self.root.winfo_reqheight(), most))

    def _bar(self, page: ttk.Frame) -> None:
        """The input of the target, and the choice of the language."""
        bar = ttk.Frame(page)
        bar.pack(fill="x")
        self._host_label, self._port_label = ttk.Label(bar), ttk.Label(bar)
        self.host_entry = ttk.Entry(bar, textvariable=self.host, width=24)
        self.port_entry = ttk.Entry(bar, textvariable=self.port, width=7)
        self.connect = ttk.Button(bar, command=self._choose)
        for part in (self._host_label, self.host_entry, self._port_label, self.port_entry, self.connect):
            part.pack(side="left", padx=(0, self._gap))
        for entry in (self.host_entry, self.port_entry):
            entry.bind("<Return>", lambda _: self._choose())
        self.language = ttk.Combobox(bar, values=list(LANGUAGE_NAMES.values()), state="readonly", width=9)
        self.language.set(LANGUAGE_NAMES[self._words.language])
        self.language.bind("<<ComboboxSelected>>", lambda _: self._choose_language())
        self.language.pack(side="right")
        self._language_label = ttk.Label(bar)
        self._language_label.pack(side="right", padx=self._gap)
        self.host_entry.focus_set()

    def _choose(self) -> None:
        host, port = self.host.get().strip(), self.port.get().strip()
        number = int(port) if port.isascii() and port.isdecimal() else None
        self._invalid = why_no_host(host) or why_no_port(number)
        if number is not None and not self._invalid:
            self._backend.choose(host, number)
        self.refresh()

    def _choose_language(self) -> None:
        self._words = Words(LANGUAGES[self.language.current()])
        self.language.selection_clear()
        self.refresh()

    def _wrap(self, width: int) -> None:
        for label in (self.firmware, self.notes, self.warnings, self.threads.why, self.memories.why):
            label.configure(wraplength=width)

    def _end(self, _: type[BaseException], error: BaseException, __: TracebackType | None) -> None:
        self.error = error
        self.root.destroy()

    def update(self) -> None:
        if self._failed.is_set():
            self.root.destroy()
            return
        self.refresh()
        self.root.after(UPDATE_MS, self.update)

    def refresh(self) -> None:
        snapshot, words = self._backend.snapshot, self._words
        overview = overview_of(snapshot)
        self._trend.add(snapshot, overview)
        self._host_label.configure(text=words.text("target"))
        self._port_label.configure(text=words.text("port"))
        self.connect.configure(text=words.text("connect"))
        self._language_label.configure(text=words.text("language"))
        state = "  ".join(filter(None, [words.text(overview.state), overview.address]))
        self.state.configure(text=state, foreground=STATE_COLORS[overview.state])
        self.firmware.configure(text=words.firmware(overview))
        invalid = [words.reason(self._invalid)] if self._invalid else []
        simulator = [words.text("simulator")] if overview.is_simulator else []
        self.notes.configure(text="\n".join([*invalid, *words.connection(overview), *simulator]))
        self.warnings.configure(
            text="\n".join(words.text("warning", text=words.warning(each)) for each in overview.warnings)
        )
        if not overview.hello:  # the lines above say why there is nothing
            self.body.pack_forget()
            return
        self.body.pack(fill="both", expand=True)
        self._draw(overview, datetime.now(timezone.utc))
        self._show_threads(overview)
        self._show_memories(overview)

    def _show_threads(self, overview: Overview) -> None:
        rows = overview.threads[:MOST_THREADS]
        title = self._words.text("threads", shown=len(rows), all=len(overview.threads))
        missing = [overview.no_threads] if overview.no_threads else []
        self.threads.show(title, self._words, [self._thread(row) for row in rows], missing)

    def _show_memories(self, overview: Overview) -> None:
        rows = overview.memories[:MOST_MEMORIES]
        title = self._words.text("memory", shown=len(rows), all=len(overview.memories))
        self.memories.show(title, self._words, [self._memory(row) for row in rows], overview.no_memories)

    def _thread(self, row: Row) -> tuple[list[str], bool]:
        used = "–" if row.thread.used is None else f"{row.thread.used:,}"
        cells = [
            row.name,
            "–" if row.cpu is None else percent(row.cpu),
            self._words.text("not_measurable") if row.stack is None else percent(row.stack),
            f"{used} / {in_bytes(row.thread.stack)}",
        ]
        return cells, _is_full(row.stack)

    def _memory(self, row: NamedMemory) -> tuple[list[str], bool]:
        space = row.memory.space
        cells = [
            row.memory.name,
            self._words.text(row.source),
            self._words.text("not_measured") if row.share is None else percent(row.share),
            f"{space.size - space.free:,} / {in_bytes(space.size)}" if space else "–",
            self._words.text("falling") if row.is_falling else "",
        ]
        return cells, _is_full(row.share) or row.is_falling

    def _draw(self, overview: Overview, now: datetime) -> None:
        """Draw the load of each CPU in the last minutes, with a line of text above for each."""
        graph, line = self.graph, font.nametofont("TkDefaultFont").metrics("linespace")
        graph.delete("all")
        if overview.no_loads:
            why = self._words.missing(overview.no_loads)
            graph.create_text(line, line, text=why, anchor="nw", width=graph.winfo_width() - 2 * line)
            return
        for at, load in enumerate(overview.loads):
            share = self._words.text("not_measured") if load.percent is None else percent(load.percent)
            text = self._words.text("load", cpu=load.cpu, load=share)
            color = CPU_COLORS[at % len(CPU_COLORS)]
            graph.create_text(line // 2, line * at, text=text, anchor="nw", fill=color, font=self._bold)
        area = Area(
            line * 3, line * (len(overview.loads) + 1),
            graph.winfo_width() - line * 2, graph.winfo_height() - line * 1.5, now,
        )  # fmt: skip
        self._draw_axes(area)
        for at, load in enumerate(overview.loads):
            for part in self._trend.parts(load.cpu):
                points = [area.place(time, share) for time, share in part]
                color = CPU_COLORS[at % len(CPU_COLORS)]
                # A line needs two points.
                graph.create_line([*points, points[-1]], fill=color, width=2, tags="load")

    def _draw_axes(self, area: "Area") -> None:
        for share in (0, 50, 100):
            x, y = area.place(area.now - KEPT, Fraction(share))
            self.graph.create_line(x, y, area.right, y, fill=LIGHT)
            self.graph.create_text(x - 4, y, text=f"{share}%", anchor="e", fill=GRAY)
        for step in range(6):
            time = area.now - KEPT + KEPT * step / 5
            x, y = area.place(time, Fraction(0))
            self.graph.create_text(x, y + 4, text=clock(time)[:5], anchor="n", fill=GRAY)


class Area:
    """Where the graph is on the canvas."""

    def __init__(self, left: float, top: float, right: float, bottom: float, now: datetime):
        self.left, self.top, self.right, self.bottom, self.now = left, top, right, bottom, now

    def place(self, time: datetime, share: Fraction) -> tuple[float, float]:
        past = min(max((self.now - time) / KEPT, 0), 1)
        return self.right - (self.right - self.left) * past, self.bottom - (self.bottom - self.top) * float(share) / 100


class Table(ttk.Frame):
    """Rows with a title, or the reasons why there are none."""

    def __init__(self, page: ttk.Frame, columns: Sequence[str], height: int, bold: font.Font, line: int):
        super().__init__(page)
        self._shown = columns
        self.title = ttk.Label(self, font=bold)
        self.title.pack(fill="x")
        frame = ttk.Frame(self)
        frame.pack(fill="x", pady=(0, line // 2))
        self.why = ttk.Label(frame)
        self.rows = ttk.Treeview(frame, columns=list(columns), show="headings", height=height, selectmode="none")
        self.rows.tag_configure("full", foreground=RED)
        for at, column in enumerate(columns):
            anchor: Literal["e", "w"] = "e" if at else "w"
            self.rows.heading(column, anchor=anchor)
            self.rows.column(column, anchor=anchor, width=line * (7 if at else 9))
        self.rows.pack(fill="x")

    def show(
        self, title: str, words: Words, rows: Sequence[tuple[list[str], bool]], missing: Sequence[Missing]
    ) -> None:
        self.title.configure(text=title)
        for column in self._shown:
            self.rows.heading(column, text=words.text(f"column_{column}"))
        self.rows.delete(*self.rows.get_children())
        for cells, is_full in rows:
            self.rows.insert("", "end", values=cells, tags=("full",) if is_full else ())
        self.why.configure(text="\n".join(dict.fromkeys(map(words.missing, missing))))
        shown, hidden = (self.why, self.rows) if missing else (self.rows, self.why)
        hidden.pack_forget()
        shown.pack(fill="x")


def _is_full(share: Fraction | None) -> bool:
    return share is not None and share > FULL
