"""Tells a standard output or error that its reader has closed apart from every other failure.

A connection to the Target that breaks can raise BrokenPipeError too, so the kind of the error is not enough:
only what the writes to these two raise counts.
"""

import contextlib
import errno
import os
import stat
import sys
from collections.abc import Iterator
from typing import TextIO

OUTPUT_CLOSED = 141  # exit code, the same as of a program that SIGPIPE ends


class OutputClosed(Exception):
    """The reader of the standard output or error is gone. Not an OSError, which the commands report as an error."""


class Output:
    """Stands in for the standard output or error. Once a write has failed, what follows is thrown away."""

    def __init__(self, stream: TextIO):
        self._stream = stream
        self.is_closed = False

    def write(self, text: str) -> int:
        with self._watched():
            return self._stream.write(text)

    def flush(self) -> None:
        with self._watched():
            self._stream.flush()

    def __getattr__(self, name: str) -> object:
        return getattr(self._stream, name)

    @contextlib.contextmanager
    def _watched(self) -> Iterator[None]:
        try:
            yield
        except OSError as error:
            closed = _is_closed(error, self._stream)
            _discard(self._stream)
            if not closed:
                raise
            self.is_closed = True
            raise OutputClosed from error


def _is_closed(error: OSError, stream: TextIO) -> bool:
    if isinstance(error, BrokenPipeError):
        return True
    # Windows often says "invalid argument" instead, when the reader of a pipe is gone.
    return sys.platform == "win32" and error.errno == errno.EINVAL and stat.S_ISFIFO(os.fstat(stream.fileno()).st_mode)


def _discard(stream: TextIO) -> None:
    """Send what is still in the buffer nowhere. Python would try to write it when it ends, and complain."""
    nowhere = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nowhere, stream.fileno())
    os.close(nowhere)
