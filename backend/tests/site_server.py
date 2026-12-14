import json
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

Script = Callable[[BaseHTTPRequestHandler], None]

SLOW_SECONDS = 3.0
STOP = threading.Event()


def reply(
    status: int = 200,
    body: bytes = b"{}",
    headers: dict[str, str] | None = None,
    declared: int | None = None,
) -> Script:
    def send(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(status)
        for name, value in (headers or {}).items():
            handler.send_header(name, value)
        handler.send_header(
            "Content-Length", str(len(body) if declared is None else declared)
        )
        handler.end_headers()
        handler.wfile.write(body)

    return send


def json_reply(payload: object, status: int = 200) -> Script:
    return reply(status, json.dumps(payload).encode())


def lines_reply(entries: Sequence[object]) -> Script:
    return reply(200, b"".join(json.dumps(e).encode() + b"\n" for e in entries))


def chunked(*chunks: bytes, finish: bool = True) -> Script:
    def send(handler: BaseHTTPRequestHandler) -> None:
        handler.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
        for chunk in chunks:
            handler.wfile.write(b"%x\r\n%b\r\n" % (len(chunk), chunk))
        if finish:
            handler.wfile.write(b"0\r\n\r\n")

    return send


def silent(handler: BaseHTTPRequestHandler) -> None:
    STOP.wait(SLOW_SECONDS)


def drip(handler: BaseHTTPRequestHandler) -> None:
    handler.send_response(200)
    handler.send_header("Content-Length", "100000")
    handler.end_headers()
    for _ in range(int(SLOW_SECONDS / 0.05)):
        if STOP.is_set():
            return
        handler.wfile.write(b" ")
        handler.wfile.flush()
        STOP.wait(0.05)


def junk(handler: BaseHTTPRequestHandler) -> None:
    handler.wfile.write(b"this is not http\r\n\r\n")


class SiteServer:
    def __init__(self) -> None:
        self.routes: dict[str, Script] = {}
        self.requests: list[dict[str, Any]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                outer.requests.append(
                    {
                        "method": self.command,
                        "path": self.path,
                        "headers": dict(self.headers.items()),
                        "body": self.rfile.read(size).decode(),
                    }
                )
                script = outer.routes.get(self.path.split("?")[0])
                try:
                    if script is None:
                        reply(404)(self)
                    else:
                        script(self)
                except OSError:
                    pass

            do_GET = do_POST = do_DELETE = answer  # noqa: N815

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(
            target=self._server.serve_forever, args=(0.01,), daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@contextmanager
def site_server() -> Iterator[SiteServer]:
    STOP.clear()
    server = SiteServer()
    server.start()
    try:
        yield server
    finally:
        STOP.set()
        server.stop()
