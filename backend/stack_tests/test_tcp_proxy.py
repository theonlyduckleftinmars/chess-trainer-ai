import socket
import threading
from collections.abc import Iterator
from contextlib import closing

import pytest

from stack_tests.api import LOCALHOST, TcpProxy

CYCLES = 20
ACCEPT_THREAD = "proxy-accept"


@pytest.fixture
def upstream() -> Iterator[int]:
    server = socket.socket()
    server.bind((LOCALHOST, 0))
    server.listen()

    def echo(connection: socket.socket) -> None:
        with closing(connection):
            try:
                while data := connection.recv(4096):
                    connection.sendall(data)
            except OSError:
                pass

    def serve() -> None:
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=echo, args=(connection,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    yield int(server.getsockname()[1])
    server.close()


@pytest.fixture
def proxy(upstream: int) -> Iterator[TcpProxy]:
    proxy = TcpProxy(LOCALHOST, upstream)
    proxy.start()
    yield proxy
    proxy.stop()


def connect(port: int) -> socket.socket:
    return socket.create_connection((LOCALHOST, port), timeout=2)


def ping(port: int) -> bytes:
    with closing(connect(port)) as connection:
        connection.sendall(b"ping")
        return connection.recv(16)


def accept_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name.startswith(ACCEPT_THREAD)]


def test_it_forwards_while_it_runs(proxy: TcpProxy) -> None:
    assert ping(proxy.port) == b"ping"


def test_stop_refuses_new_connections_at_once(proxy: TcpProxy) -> None:
    proxy.stop()

    with pytest.raises(OSError):
        connect(proxy.port)


def test_stop_closes_connections_that_are_open(proxy: TcpProxy) -> None:
    held = connect(proxy.port)
    held.sendall(b"hold")
    assert held.recv(16) == b"hold"

    proxy.stop()

    with closing(held):
        assert held.recv(16) == b""


def test_start_after_stop_binds_the_same_port_again(proxy: TcpProxy) -> None:
    port = proxy.port
    proxy.stop()

    proxy.start()

    assert proxy.port == port
    assert ping(port) == b"ping"


def test_many_stops_and_starts_with_no_connection_between_them(
    proxy: TcpProxy,
) -> None:
    for cycle in range(CYCLES):
        proxy.stop()
        proxy.start(silent=bool(cycle % 2))
    proxy.stop()
    proxy.start()

    assert ping(proxy.port) == b"ping"


def test_stop_ends_the_accept_thread_before_it_returns(proxy: TcpProxy) -> None:
    assert accept_threads()

    proxy.stop()

    assert accept_threads() == []


def test_a_silent_proxy_accepts_connections_and_never_answers(proxy: TcpProxy) -> None:
    proxy.stop()
    proxy.start(silent=True)

    with closing(connect(proxy.port)) as connection:
        connection.settimeout(0.4)
        connection.sendall(b"ping")
        with pytest.raises(TimeoutError):
            connection.recv(16)


def test_stop_closes_the_connections_a_silent_proxy_holds(proxy: TcpProxy) -> None:
    proxy.stop()
    proxy.start(silent=True)
    held = connect(proxy.port)

    proxy.stop()

    with closing(held):
        assert held.recv(16) == b""


def test_stopping_twice_is_harmless(proxy: TcpProxy) -> None:
    proxy.stop()
    proxy.stop()


def test_starting_twice_is_refused(proxy: TcpProxy) -> None:
    with pytest.raises(RuntimeError):
        proxy.start()
