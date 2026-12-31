"""Connects to a Target."""

import contextlib
import errno
import re
import socket
import struct
from collections.abc import Callable, Iterator
from typing import cast

from .protocol import Hello, Messages, read_messages
from .reason import Reason

DEFAULT_PORT = 4243  # of CONFIG_ZRI_AGENT_TCP_PORT
UNREACHABLE = (errno.EHOSTUNREACH, errno.ENETUNREACH)
HOST = re.compile(r"[^\s:/\x00-\x1f\x7f]{1,253}")


def why_no_host(host: object) -> Reason | None:
    """Return why this input cannot be the address of a Target, or None."""
    if isinstance(host, str) and HOST.fullmatch(host):
        return None
    return Reason("host must be a name or an IPv4 address, without the port", "host_invalid")


def why_no_port(port: object) -> Reason | None:
    if type(port) is int and port in range(1, 2**16):
        return None
    return Reason("port must be a whole number from 1 to 65535", "port_invalid")


@contextlib.contextmanager
def open_target(
    host: str, port: int, timeout: float, opened: Callable[[socket.socket], None] = lambda _: None
) -> Iterator[tuple[Hello, Messages, socket.socket]]:
    """Give the hello of the Target, the messages that follow, and the connection.

    opened() gets the connection before the Target has sent anything.
    """
    try:
        connection = socket.create_connection((host, port), timeout)
    except (OSError, UnicodeError) as error:
        raise ConnectionError(_why_not_connected(error, host, port)) from error
    with connection, connection.makefile("rb") as stream:
        # Leave with a reset (linger for 0 seconds). When the Target is still sending at a normal close,
        # the TCP of Zephyr v4.5.1 keeps the connection for about 20 seconds, and it has only a few.
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        opened(connection)
        messages = read_messages(stream)
        try:
            first, _ = next(messages)
            yield cast(Hello, first), messages, connection  # read_messages() gives the hello first
        except TimeoutError as error:
            seconds = f"{connection.gettimeout():g}"
            reason = Reason(
                f"the Target has sent nothing for {seconds} s. It may have stopped, lost its "
                "connection, or be busy with another Host, such as zri serve. If its beats are further apart, "
                "raise --timeout.",
                "target_silent",
                seconds=seconds,
            )
            raise TimeoutError(reason) from error


def _why_not_connected(error: OSError | UnicodeError, host: str, port: int) -> Reason | str:
    """Say what is wrong and what to check, as far as the kind of the error tells."""
    if isinstance(error, ConnectionRefusedError):
        return Reason(
            f"{host} refused the connection to port {port}. Check that the firmware is running, that it was built "
            f"with CONFIG_ZRI_AGENT=y, and that the port (--port) is its CONFIG_ZRI_AGENT_TCP_PORT. ({error})",
            "connection_refused",
            host=host,
            port=port,
            detail=str(error),
        )
    if isinstance(error, (socket.gaierror, UnicodeError)):  # UnicodeError: a part of the name is empty or too long
        return Reason(
            f"there is no address for the name {host!r}. Check it for typing errors. ({error})",
            "no_address",
            host=host,
            detail=str(error),
        )
    if isinstance(error, TimeoutError) or error.errno in UNREACHABLE:
        return Reason(
            f"no answer from {host}. Check its power and network cable, its IP address, that this computer is in the "
            f"same network, and the firewall. ({error})",
            "no_answer",
            host=host,
            detail=str(error),
        )
    return str(error)


def request_trace(connection: socket.socket, ms: int, timeout: float) -> None:
    """Ask the Target to record for this time. It is silent until it sends the trace."""
    connection.sendall(f"trace {ms}\n".encode())
    connection.settimeout(ms / 1000 + timeout)
