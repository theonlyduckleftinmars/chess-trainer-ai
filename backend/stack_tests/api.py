import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import IO

import httpx2

BACKEND = Path(__file__).resolve().parents[1]
UVICORN_FLAGS = ("--host", "127.0.0.1", "--no-access-log", "--no-proxy-headers")
READY_SECONDS = 30.0
LOCALHOST = "127.0.0.1"
ACCEPT_POLL_SECONDS = 0.05


def free_port() -> int:
    with closing(socket.socket()) as probe:
        probe.bind((LOCALHOST, 0))
        port: int = probe.getsockname()[1]
        return port


@dataclass
class ApiProcess:
    env: Mapping[str, str] = field(repr=False)
    flags: tuple[str, ...] = UVICORN_FLAGS
    port: int = field(default_factory=free_port)
    _process: subprocess.Popen[bytes] | None = None
    _log: IO[bytes] | None = None

    @property
    def url(self) -> str:
        return f"http://{LOCALHOST}:{self.port}"

    @property
    def pid(self) -> int:
        assert self._process is not None
        return self._process.pid

    def __enter__(self) -> "ApiProcess":
        self._log = tempfile.TemporaryFile()  # noqa: SIM115
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "stack_tests.server:app_for_tests",
            "--factory",
            "--port",
            str(self.port),
            *self.flags,
        ]
        self._process = subprocess.Popen(  # noqa: S603 - fixed arguments
            command,
            cwd=BACKEND,
            env={**os.environ, **self.env},
            stdin=subprocess.DEVNULL,
            stdout=self._log,
            stderr=subprocess.STDOUT,
        )
        self._wait_until_ready()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        if self._log is not None:
            self._log.close()

    def output(self) -> str:
        assert self._log is not None
        self._log.flush()
        self._log.seek(0)
        return self._log.read().decode(errors="replace")

    def _wait_until_ready(self) -> None:
        assert self._process is not None
        deadline = time.monotonic() + READY_SECONDS
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise RuntimeError(f"The API exited early:\n{self.output()}")
            try:
                if httpx2.get(f"{self.url}/health", timeout=1).status_code == 200:
                    return
            except httpx2.HTTPError:
                time.sleep(0.1)
        raise RuntimeError(f"The API did not start in time:\n{self.output()}")


@dataclass
class WorkerProcess:
    env: Mapping[str, str] = field(repr=False)
    module: str = "app.worker"
    queue: str = "sync"
    _process: subprocess.Popen[bytes] | None = None
    _log: IO[bytes] | None = None

    @property
    def pid(self) -> int:
        assert self._process is not None
        return self._process.pid

    def __enter__(self) -> "WorkerProcess":
        self._log = tempfile.TemporaryFile()  # noqa: SIM115
        self._process = subprocess.Popen(  # noqa: S603 - fixed arguments
            [sys.executable, "-m", self.module, self.queue],
            cwd=BACKEND,
            env={**os.environ, **self.env},
            stdin=subprocess.DEVNULL,
            stdout=self._log,
            stderr=subprocess.STDOUT,
        )
        self._wait_until_listening()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self._process.kill()
        if self._log is not None:
            self._log.close()

    def output(self) -> str:
        assert self._log is not None
        self._log.flush()
        self._log.seek(0)
        return self._log.read().decode(errors="replace")

    def _wait_until_listening(self) -> None:
        assert self._process is not None
        deadline = time.monotonic() + READY_SECONDS
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise RuntimeError(f"The worker exited early:\n{self.output()}")
            if "Listening on" in self.output():
                return
            time.sleep(0.1)
        raise RuntimeError(f"The worker did not start in time:\n{self.output()}")


class TcpProxy:
    """The network path to Redis, which a test can cut, hang and restore."""

    def __init__(self, target_host: str, target_port: int) -> None:
        self.target = (target_host, target_port)
        self.port = free_port()
        self._listener: socket.socket | None = None
        self._acceptor: threading.Thread | None = None
        self._stopping = threading.Event()
        self._open: list[socket.socket] = []
        self._pipes: list[threading.Thread] = []
        self._lock = threading.Lock()
        self._silent = False

    def start(self, *, silent: bool = False) -> None:
        if self._listener is not None:
            raise RuntimeError("The proxy is already running")
        self._silent = silent
        self._stopping = threading.Event()
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((LOCALHOST, self.port))
        listener.listen()
        # Closing a listener does not wake a thread blocked in accept() on Linux,
        # so the loop wakes up on its own to look at the stop flag
        listener.settimeout(ACCEPT_POLL_SECONDS)
        self._listener = listener
        self._acceptor = threading.Thread(
            target=self._accept,
            args=(listener, self._stopping),
            name="proxy-accept",
            daemon=True,
        )
        self._acceptor.start()

    def stop(self) -> None:
        if self._listener is None or self._acceptor is None:
            return
        self._stopping.set()
        self._acceptor.join()
        self._listener.close()
        self._listener = None
        self._acceptor = None
        with self._lock:
            connections, self._open = self._open, []
            pipes, self._pipes = self._pipes, []
        for connection in connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            connection.close()
        for pipe in pipes:
            pipe.join()

    def _accept(self, listener: socket.socket, stopping: threading.Event) -> None:
        while not stopping.is_set():
            try:
                client, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            client.settimeout(None)
            if self._silent:
                with self._lock:
                    self._open.append(client)
                continue
            try:
                upstream = socket.create_connection(self.target)
            except OSError:
                client.close()
                continue
            pipes = [
                threading.Thread(target=self._pipe, args=ends, daemon=True)
                for ends in ((client, upstream), (upstream, client))
            ]
            with self._lock:
                self._open.extend((client, upstream))
                self._pipes.extend(pipes)
            for pipe in pipes:
                pipe.start()

    @staticmethod
    def _pipe(source: socket.socket, sink: socket.socket) -> None:
        try:
            while data := source.recv(65536):
                sink.sendall(data)
        except OSError:
            pass
        finally:
            for end in (source, sink):
                try:
                    end.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
