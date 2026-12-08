import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler

import pytest

from app import live_session
from app.live_session import SessionCheck, SessionCheckUnavailable
from tests.support import PUBLISHABLE_KEY, JwksServer, jwks_server

TOKEN = "a.b.c"  # noqa: S105 - a placeholder
SLOW_SECONDS = 3.0
STOP = threading.Event()


@pytest.fixture
def auth() -> Iterator[JwksServer]:
    STOP.clear()
    with jwks_server() as server:
        try:
            yield server
        finally:
            STOP.set()


@pytest.fixture
def check(auth: JwksServer) -> SessionCheck:
    return SessionCheck(auth.url, PUBLISHABLE_KEY)


def junk(handler: BaseHTTPRequestHandler) -> None:
    handler.wfile.write(b"this is not http\r\n\r\n")


def silent(handler: BaseHTTPRequestHandler) -> None:
    STOP.wait(SLOW_SECONDS)


def drip(handler: BaseHTTPRequestHandler) -> None:
    handler.wfile.write(b"HTTP/1.1 200 OK\r\n")
    deadline = time.monotonic() + SLOW_SECONDS
    while time.monotonic() < deadline and not STOP.is_set():
        handler.wfile.write(b"X-Slow: a\r\n")
        handler.wfile.flush()
        STOP.wait(0.05)
    handler.wfile.write(b"Content-Length: 0\r\n\r\n")


def ok_with_junk_body(handler: BaseHTTPRequestHandler) -> None:
    handler.send_response(200)
    handler.send_header("Content-Length", "16")
    handler.end_headers()
    handler.wfile.write(b"not json at all!")


def test_a_200_means_the_session_is_live_and_sends_the_token_and_key(
    check: SessionCheck, auth: JwksServer
) -> None:
    assert check.is_live(TOKEN) is True

    [call] = auth.user_calls
    assert call["authorization"] == f"Bearer {TOKEN}"
    assert call["apikey"] == PUBLISHABLE_KEY


@pytest.mark.parametrize("status", [201, 204, 206, 400, 401, 403, 404])
def test_any_other_answer_means_the_session_is_not_live(
    check: SessionCheck, auth: JwksServer, status: int
) -> None:
    auth.user_status = status

    assert check.is_live(TOKEN) is False


@pytest.mark.parametrize("status", [429, 500, 502, 503])
def test_a_429_or_a_server_error_says_nothing_about_the_session(
    check: SessionCheck, auth: JwksServer, status: int
) -> None:
    auth.user_status = status

    with pytest.raises(SessionCheckUnavailable):
        check.is_live(TOKEN)


def test_a_redirect_is_not_followed_and_is_not_a_live_session(
    check: SessionCheck, auth: JwksServer
) -> None:
    with jwks_server() as elsewhere:
        auth.user_status = 302
        auth.user_location = f"{elsewhere.url}/auth/v1/user"

        assert check.is_live(TOKEN) is False

        assert elsewhere.user_calls == []


def test_only_the_status_counts_not_the_body(
    check: SessionCheck, auth: JwksServer
) -> None:
    auth.user_script = ok_with_junk_body

    assert check.is_live(TOKEN) is True


@pytest.mark.parametrize("script", [junk, silent, drip])
def test_no_usable_answer_is_unavailable_not_refused(
    auth: JwksServer,
    script: Callable[[BaseHTTPRequestHandler], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(live_session, "TOTAL_SECONDS", 0.4)
    auth.user_script = script
    check = SessionCheck(auth.url, PUBLISHABLE_KEY)

    started = time.monotonic()
    with pytest.raises(SessionCheckUnavailable):
        check.is_live(TOKEN)

    assert time.monotonic() - started < SLOW_SECONDS - 1


def test_a_server_that_drips_its_answer_is_cut_off_at_the_total_limit(
    auth: JwksServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live_session, "TOTAL_SECONDS", 0.5)
    auth.user_script = drip
    check = SessionCheck(auth.url, PUBLISHABLE_KEY)

    started = time.monotonic()
    with pytest.raises(SessionCheckUnavailable):
        check.is_live(TOKEN)
    elapsed = time.monotonic() - started

    assert 0.4 < elapsed < 1.5


def test_the_total_limit_is_five_seconds() -> None:
    assert live_session.TOTAL_SECONDS == 5


def test_a_refused_connection_is_unavailable() -> None:
    with jwks_server() as server:
        url = server.url
    check = SessionCheck(url, PUBLISHABLE_KEY)

    with pytest.raises(SessionCheckUnavailable):
        check.is_live(TOKEN)


def test_a_system_proxy_setting_cannot_divert_the_request(
    auth: JwksServer, check: SessionCheck, monkeypatch: pytest.MonkeyPatch
) -> None:
    with jwks_server() as proxy:
        monkeypatch.setenv("http_proxy", proxy.url)
        monkeypatch.setenv("HTTP_PROXY", proxy.url)
        monkeypatch.setenv("no_proxy", "")
        monkeypatch.setenv("NO_PROXY", "")

        assert check.is_live(TOKEN) is True

        assert proxy.requests == 0
        assert len(auth.user_calls) == 1
        urllib.request.build_opener().open(f"{auth.url}/other", timeout=2).close()
        assert proxy.requests == 1
