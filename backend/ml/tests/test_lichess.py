import hashlib
import http.server
import io
import threading
from collections.abc import Iterator
from email.message import Message
from pathlib import Path

import pytest

from ml import lichess
from ml.data import Code, run
from ml.lichess import (
    SOURCE,
    IncompleteStream,
    Source,
    Verified,
    check_complete,
    open_url,
)
from ml.manifest import Manifest
from ml.settings import Plan
from tests.frozen_support import write_frozen
from tests.pipeline_support import many_games, zstd_frames


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, length: str | None) -> None:
        super().__init__(body)
        self.headers = Message()
        if length is not None:
            self.headers["Content-Length"] = length


def test_the_pinned_source_is_the_month_the_ruling_names() -> None:
    assert SOURCE.month == "2026-11"
    assert SOURCE.url == (
        "https://database.lichess.org/standard/lichess_db_standard_rated_2026-11.pgn.zst"
    )
    assert SOURCE.size == 30_885_485_643
    assert len(SOURCE.sha256) == 64 and SOURCE.sha256 == SOURCE.sha256.lower()


def test_the_bytes_that_pass_are_counted_and_hashed() -> None:
    inner = io.BytesIO(b"abcdefghij")
    stream = Verified(inner)

    assert stream.read(4) + stream.read() == b"abcdefghij"
    assert stream.read(3) == b""
    assert stream.size == 10
    assert stream.hexdigest() == hashlib.sha256(b"abcdefghij").hexdigest()
    stream.close()
    assert inner.closed


def test_a_read_counts_as_complete_only_with_the_listed_size_and_hash() -> None:
    stream = Verified(io.BytesIO(b"abc"))
    stream.read()
    good = Source("m", "u", 3, hashlib.sha256(b"abc").hexdigest())

    check_complete(stream, good)
    with pytest.raises(IncompleteStream, match="Read 3 bytes of 4"):
        check_complete(stream, Source("m", "u", 4, good.sha256))
    with pytest.raises(IncompleteStream, match="SHA-256"):
        check_complete(stream, Source("m", "u", 3, "0" * 64))


def test_the_request_names_a_generic_client_and_the_pinned_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def fake_urlopen(request: object, timeout: float) -> FakeResponse:
        seen["url"] = getattr(request, "full_url")  # noqa: B009
        seen["agent"] = getattr(request, "headers")["User-agent"]  # noqa: B009
        seen["timeout"] = timeout
        return FakeResponse(b"xyz", "3")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    stream = open_url(Source("m", "https://example.invalid/f.zst", 3, "h"))

    assert stream.read() == b"xyz"
    assert seen == {
        "url": "https://example.invalid/f.zst",
        "agent": lichess.USER_AGENT,
        "timeout": lichess.TIMEOUT_SECONDS,
    }
    assert "@" not in lichess.USER_AGENT


@pytest.mark.parametrize("length", [None, "2", "4"])
def test_a_file_of_another_size_is_refused_before_a_byte_is_read(
    monkeypatch: pytest.MonkeyPatch, length: str | None
) -> None:
    response = FakeResponse(b"xyz", length)
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: response)

    with pytest.raises(IncompleteStream, match="Lichess lists"):
        open_url(Source("m", "https://example.invalid/f.zst", 3, "h"))
    assert response.closed


class Handler(http.server.BaseHTTPRequestHandler):
    body = b""
    sent = 1.0

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body[: int(len(self.body) * self.sent)])

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


@pytest.fixture
def server() -> Iterator[tuple[type[Handler], str]]:
    handler = type("Served", (Handler,), {})
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield handler, f"http://127.0.0.1:{httpd.server_address[1]}/games.pgn.zst"
    httpd.shutdown()
    httpd.server_close()


def test_a_whole_job_runs_over_a_real_http_stream(
    tmp_path: Path, server: tuple[type[Handler], str]
) -> None:
    handler, url = server
    handler.body = zstd_frames(many_games(40), frames=3)
    source = Source(
        "2026-11", url, len(handler.body), hashlib.sha256(handler.body).hexdigest()
    )
    plan = Plan(15, 5, 4, 1000)
    done = run(
        plan,
        source,
        lambda: open_url(source),
        tmp_path / "drive",
        tmp_path / "disk",
        Code("a" * 64, "b" * 40),
        write_frozen(tmp_path / "frozen", many_games(40), plan, source),
        log=lambda _: None,
    )

    assert done.complete and done.games_read == 40 and done.shards == 3


def test_a_server_that_closes_early_cannot_fool_a_restart(
    tmp_path: Path, server: tuple[type[Handler], str]
) -> None:
    handler, url = server
    handler.body = zstd_frames(many_games(40), frames=3)
    source = Source(
        "2026-11", url, len(handler.body), hashlib.sha256(handler.body).hexdigest()
    )
    plan = Plan(15, 5, 4, 1000)
    code = Code("a" * 64, "b" * 40)
    frozen = write_frozen(tmp_path / "frozen", many_games(40), plan, source)

    def job(name: str) -> Manifest:
        return run(
            plan,
            source,
            lambda: open_url(source),
            tmp_path / name / "drive",
            tmp_path / name / "disk",
            code,
            frozen,
            log=lambda _: None,
        )

    straight = job("straight")
    handler.sent = 0.7
    with pytest.raises(IncompleteStream):
        job("cut")
    handler.sent = 1.0

    assert job("cut") == straight
