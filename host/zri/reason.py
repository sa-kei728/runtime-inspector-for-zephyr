"""Says why something failed or may mislead: in English, and as a kind that the dashboard can put into its language.

A Reason is the English text itself, so that the CLI and everything else use it like any other string (D-143).
"""

from typing import Self, TypedDict

# The names of the values of each kind. web/src/reasons.ts has a Japanese sentence for each, and a test compares both.
KINDS = {
    # why there is no connection
    "connection_refused": ("host", "port", "detail"),
    "no_address": ("host", "detail"),
    "no_answer": ("host", "detail"),
    "target_silent": ("seconds",),
    "target_closed": (),
    "unsupported_protocol": ("got", "supported"),
    "bad_message": ("detail",),
    # the ELF file
    "elf_other_build": (),
    "elf_no_functions": (),
    "elf_no_variables": (),
    "elf_not_elf": (),
    "elf_unsupported_layout": (),
    "elf_damaged": (),
    "elf_not_linked": (),
    # a trace
    "trace_needs_zephyr": (),
    "not_connected": (),
    "trace_unfinished": (),
    "another_target_chosen": (),
    "zephyr_version": ("expected", "root", "version"),
    "trace_not_decoded": ("path", "detail"),
    "trace_partly_decoded": ("decoded", "size"),
    "trace_not_converted": ("detail",),
    "no_finished_trace": (),
    # requests
    "lacks_option": ("option",),
    "no_target_chosen": (),
    "not_sent_yet": (),
    "host_invalid": (),
    "port_invalid": (),
    "request_too_large": ("bytes",),
    "limit_invalid": ("key",),
    # result files
    "result_not_json": (),
    "result_format": ("version", "supported"),
    "result_time_format": ("time",),
    "result_time_zone": ("time",),
    "result_not_object": ("got",),
    "result_damaged": ("detail",),
    "result_wrong_command": ("command",),
    # the history
    "no_history": (),
    "history_unreadable": ("file", "detail"),
    "no_such_run": (),
    # why a comparison may mislead
    "boards_differ": ("old", "new"),
    "steps_lost": ("title", "count"),
    "origins_differ": ("old_step", "old_name", "new_step", "new_name"),
    "periods_differ": ("old_seconds", "old_start", "new_seconds", "new_start"),
    "threads_lost": ("title", "count"),
    "heaps_lacking": ("title",),
    # what the firmware needs to collect a metric, where this is more than the names of options
    "needs_cpu": (),
    "needs_heap": (),
    "needs_net": (),
}


class Code(TypedDict):
    """The kind of a reason and its values, as the dashboard gets them."""

    kind: str
    values: dict[str, str | int]


class Reason(str):
    """The English text. Without a kind, the dashboard shows it as it is."""

    kind: str | None
    values: dict[str, str | int]

    def __new__(cls, text: str, kind: str | None = None, /, **values: str | int) -> Self:
        assert set(values) == set(KINDS[kind] if kind else ()), (kind, values)
        reason = super().__new__(cls, text)
        reason.kind = kind
        reason.values = values
        return reason

    def within(self, side: str) -> "Reason":
        """The same reason, of one side of a comparison: old or new."""
        reason = Reason(f"{side}: {self}")
        if self.kind:
            reason.kind = self.kind
            reason.values = {**self.values, "side": side}
        return reason

    @property
    def code(self) -> Code | None:
        return {"kind": self.kind, "values": self.values} if self.kind else None


def reason_of(error: BaseException) -> Reason:
    """Return the Reason that the error was raised with, or else its text without a kind."""
    first = error.args[0] if error.args else None
    return first if isinstance(first, Reason) else Reason(str(error))
