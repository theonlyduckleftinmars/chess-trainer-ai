import socket
import struct
import threading
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Any

from stack_tests.api import ACCEPT_POLL_SECONDS, LOCALHOST, free_port

STATEMENT_MESSAGES = frozenset({b"Q", b"P"})
LENGTH = struct.Struct("!I")
HEADER_BYTES = 5


@dataclass(frozen=True)
class Traffic:
    round_trips: int
    statements: tuple[str, ...]
    connections: int

    def since(self, earlier: "Traffic") -> "Traffic":
        return Traffic(
            self.round_trips - earlier.round_trips,
            self.statements[len(earlier.statements) :],
            self.connections - earlier.connections,
        )


@dataclass
class Link:
    last_sender: str = "server"


class FrontendStream:
    def __init__(self) -> None:
        self._buffer = bytearray()
        self._started = False

    def feed(self, data: bytes) -> list[str]:
        self._buffer.extend(data)
        statements: list[str] = []
        while True:
            if not self._started:
                if len(self._buffer) < LENGTH.size:
                    return statements
                size = LENGTH.unpack_from(self._buffer)[0]
                if len(self._buffer) < size:
                    return statements
                del self._buffer[:size]
                self._started = True
                continue
            if len(self._buffer) < HEADER_BYTES:
                return statements
            kind = bytes(self._buffer[:1])
            size = LENGTH.unpack_from(self._buffer, 1)[0]
            if len(self._buffer) < size + 1:
                return statements
            payload = bytes(self._buffer[HEADER_BYTES : size + 1])
            del self._buffer[: size + 1]
            if kind in STATEMENT_MESSAGES:
                statements.append(_statement(kind, payload))


def _statement(kind: bytes, payload: bytes) -> str:
    fields = payload.split(b"\0")
    sql = fields[0] if kind == b"Q" else fields[1]
    return sql.decode(errors="replace")


class WireProxy:
    """Sits between the API and Postgres. A round trip is a burst from the client
    that follows something the server sent, so a client that sends several messages
    without waiting for an answer counts once. With an idle timeout, it closes a
    connection the client has not written to for that many seconds, as a pooler does.
    """

    def __init__(
        self, target_host: str, target_port: int, idle_timeout: float | None = None
    ) -> None:
        self.port = free_port()
        self._idle_timeout = idle_timeout
        self._target = (target_host, target_port)
        self._lock = threading.Lock()
        self._round_trips = 0
        self._statements: list[str] = []
        self._connections = 0
        self._stopping = threading.Event()
        self._listener: socket.socket | None = None
        self._open: list[socket.socket] = []
        self._threads: list[threading.Thread] = []

    def __enter__(self) -> "WireProxy":
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((LOCALHOST, self.port))
        listener.listen()
        listener.settimeout(ACCEPT_POLL_SECONDS)
        self._listener = listener
        self._spawn(self._accept, listener)
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._stopping.set()
        with self._lock:
            connections, self._open = self._open, []
            threads, self._threads = self._threads, []
        for connection in connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            connection.close()
        for thread in threads:
            thread.join()
        if self._listener is not None:
            self._listener.close()

    def traffic(self) -> Traffic:
        with self._lock:
            return Traffic(
                self._round_trips, tuple(self._statements), self._connections
            )

    def drop_connections(self) -> None:
        with self._lock:
            connections = list(self._open)
        for connection in connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _spawn(self, target: Callable[..., None], *args: Any) -> None:
        thread = threading.Thread(target=target, args=args, daemon=True)
        with self._lock:
            self._threads.append(thread)
        thread.start()

    def _accept(self, listener: socket.socket) -> None:
        while not self._stopping.is_set():
            try:
                client, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            client.settimeout(None)
            try:
                upstream = socket.create_connection(self._target)
            except OSError:
                client.close()
                continue
            with self._lock:
                self._connections += 1
                self._open.extend((client, upstream))
            link, stream = Link(), FrontendStream()
            self._spawn(self._pipe, client, upstream, "client", link, stream)
            self._spawn(self._pipe, upstream, client, "server", link, None)

    def _pipe(
        self,
        source: socket.socket,
        sink: socket.socket,
        sender: str,
        link: Link,
        stream: FrontendStream | None,
    ) -> None:
        if sender == "client":
            source.settimeout(self._idle_timeout)
        try:
            while data := source.recv(65536):
                with self._lock:
                    if sender == "client" and link.last_sender != "client":
                        self._round_trips += 1
                    link.last_sender = sender
                    if stream is not None:
                        self._statements.extend(stream.feed(data))
                sink.sendall(data)
        except OSError:
            pass
        finally:
            for end in (source, sink):
                try:
                    end.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
