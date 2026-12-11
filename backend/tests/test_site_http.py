import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler

import pytest

from app import site_http
from app.site_http import (
    BadResponse,
    NotFound,
    SiteBusy,
    SiteError,
    SiteUnavailable,
    UserNotFound,
    download,
    json_body,
)
from tests.site_server import (
    SLOW_SECONDS,
    Script,
    SiteServer,
    chunked,
    drip,
    junk,
    reply,
    silent,
    site_server,
)
from tests.support import run_with_proxy_variables

AGENT = "test-agent/1.0"


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[SiteServer]:
    monkeypatch.setattr(site_http, "TOTAL_SECONDS", 0.6)
    monkeypatch.setattr(site_http, "READ_SECONDS", 0.3)
    with site_server() as running:
        yield running


def get(server: SiteServer, path: str = "/pub/x") -> bytes:
    return download(f"{server.url}{path}", f"{server.url}/pub/", "text/plain", AGENT)


def test_a_good_answer_comes_back_with_our_agent_and_nothing_personal(
    server: SiteServer,
) -> None:
    server.routes["/pub/x"] = reply(body=b"hello")

    assert get(server) == b"hello"

    [seen] = server.requests
    assert seen["headers"]["User-Agent"] == AGENT
    assert seen["headers"]["Accept"] == "text/plain"
    assert not {"Authorization", "Cookie"} & set(seen["headers"])


def test_the_limits_are_the_designed_ones() -> None:
    assert site_http.TOTAL_SECONDS == 60
    assert site_http.MAX_RESPONSE_BYTES == 10 * 1024 * 1024


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (404, NotFound),
        (429, SiteBusy),
        (500, SiteUnavailable),
        (502, SiteUnavailable),
        (503, SiteUnavailable),
        (403, SiteUnavailable),
        (400, SiteUnavailable),
        (410, SiteUnavailable),
    ],
)
def test_the_status_decides_the_error(
    server: SiteServer, status: int, error: type[SiteError]
) -> None:
    server.routes["/pub/x"] = reply(status, b"canary-body")

    with pytest.raises(error) as caught:
        get(server)

    assert "canary" not in repr(caught.value)


def test_a_redirect_is_refused_and_never_followed(server: SiteServer) -> None:
    with site_server() as elsewhere:
        server.routes["/pub/x"] = reply(
            302, b"", {"Location": f"{elsewhere.url}/pub/y"}
        )

        with pytest.raises(SiteUnavailable):
            get(server)

        assert elsewhere.requests == []


def test_a_system_proxy_setting_cannot_divert_the_request(
    server: SiteServer,
) -> None:
    server.routes["/pub/x"] = reply(body=b"direct")
    code = (
        "import sys, urllib.error, urllib.request\n"
        "from app.site_http import download\n"
        "base = sys.argv[1]\n"
        "got = download(base + '/pub/x', base + '/pub/', 'text/plain', 'a')\n"
        "assert got == b'direct'\n"
        "try:\n"
        "    urllib.request.build_opener().open(base + '/pub/x', timeout=2)\n"
        "except urllib.error.HTTPError:\n"
        "    pass\n"
    )
    with site_server() as proxy:
        run_with_proxy_variables(code, proxy.url, server.url)

        assert len(server.requests) == 1
        assert len(proxy.requests) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:1/pub/x",
        "https://api.chess.com/pub/x",
        "https://evil.example/pub/x",
        "file:///etc/passwd",
        "",
    ],
)
def test_only_addresses_under_the_fixed_prefix_are_requested(
    server: SiteServer, url: str
) -> None:
    with pytest.raises(BadResponse):
        download(url, f"{server.url}/pub/", "text/plain", AGENT)

    assert server.requests == []


@pytest.mark.parametrize("host", ["api.chess.com", "lichess.org"])
def test_a_look_alike_host_is_not_under_the_prefix(
    server: SiteServer, host: str
) -> None:
    prefix = f"https://{host}/"
    for url in (
        f"https://{host}.evil.example/x",
        f"https://{host}@evil.example/x",
        f"http://{host}/x",
    ):
        with pytest.raises(BadResponse):
            download(url, prefix, "text/plain", AGENT)


def test_a_declared_size_over_the_limit_is_refused_before_reading(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_http, "MAX_RESPONSE_BYTES", 1000)
    server.routes["/pub/x"] = reply(body=b"x" * 2000)

    with pytest.raises(BadResponse):
        get(server)


def test_a_stream_over_the_limit_is_cut_at_the_limit(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_http, "MAX_RESPONSE_BYTES", 1000)
    monkeypatch.setattr(site_http, "CHUNK_BYTES", 100)
    server.routes["/pub/x"] = chunked(*([b"x" * 100] * 30))

    with pytest.raises(BadResponse):
        get(server)


def test_a_size_exactly_at_the_limit_is_fine(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_http, "MAX_RESPONSE_BYTES", 1000)
    server.routes["/pub/x"] = reply(body=b"x" * 1000)

    assert get(server) == b"x" * 1000


def test_a_quick_download_has_a_small_size_limit_and_a_short_time_limit() -> None:
    assert site_http.QUICK_RESPONSE_BYTES == 256 * 1024
    assert site_http.QUICK_SECONDS == 10


def test_a_quick_download_is_cut_at_its_own_size_limit(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_http, "QUICK_RESPONSE_BYTES", 1000)
    server.routes["/pub/x"] = reply(body=b"x" * 1001)
    server.routes["/pub/y"] = reply(body=b"x" * 1000)
    prefix = f"{server.url}/pub/"

    with pytest.raises(BadResponse):
        download(f"{server.url}/pub/x", prefix, "text/plain", AGENT, quick=True)
    assert download(f"{server.url}/pub/y", prefix, "text/plain", AGENT, quick=True) == (
        b"x" * 1000
    )
    assert get(server, "/pub/x") == b"x" * 1001


def test_a_quick_download_gives_up_at_the_short_limit_and_a_normal_one_does_not(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_http, "TOTAL_SECONDS", 5)
    monkeypatch.setattr(site_http, "QUICK_SECONDS", 0.3)
    monkeypatch.setattr(site_http, "READ_SECONDS", 2)
    server.routes["/pub/x"] = silent
    started = time.monotonic()

    with pytest.raises(SiteUnavailable):
        download(f"{server.url}/pub/x", f"{server.url}/pub/", "text/plain", AGENT, True)

    assert time.monotonic() - started < 1.5


def odd_length(length: str, body: bytes) -> Script:
    def send(handler: BaseHTTPRequestHandler) -> None:
        handler.wfile.write(
            b"HTTP/1.0 200 OK\r\nContent-Length: %b\r\n\r\n%b" % (length.encode(), body)
        )

    return send


@pytest.mark.parametrize("length", ["-5", "abc", "1e3", " "])
def test_a_nonsense_content_length_is_ignored_and_the_cap_still_applies(
    server: SiteServer, length: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_http, "MAX_RESPONSE_BYTES", 1000)
    server.routes["/pub/x"] = odd_length(length, b"{}")
    server.routes["/pub/big"] = odd_length(length, b"x" * 2000)

    assert get(server) == b"{}"
    with pytest.raises(BadResponse):
        get(server, "/pub/big")


def test_an_answer_cut_off_before_its_declared_length_is_unavailable(
    server: SiteServer,
) -> None:
    server.routes["/pub/x"] = reply(body=b"0123456789", declared=1000)

    with pytest.raises(SiteUnavailable):
        get(server)


def test_a_chunked_answer_cut_off_is_unavailable(server: SiteServer) -> None:
    server.routes["/pub/x"] = chunked(b"abc", b"def", finish=False)

    with pytest.raises(SiteUnavailable):
        get(server)


def test_an_answer_that_never_comes_is_unavailable_at_the_limit(
    server: SiteServer,
) -> None:
    server.routes["/pub/x"] = silent

    started = time.monotonic()
    with pytest.raises(SiteUnavailable):
        get(server)

    assert time.monotonic() - started < SLOW_SECONDS - 1


def test_a_server_that_drips_is_cut_off_at_the_total_limit_not_the_read_limit(
    server: SiteServer,
) -> None:
    server.routes["/pub/x"] = drip

    started = time.monotonic()
    with pytest.raises(SiteUnavailable):
        get(server)
    elapsed = time.monotonic() - started

    assert 0.5 < elapsed < 1.5


def test_a_refused_connection_is_unavailable() -> None:
    with site_server() as gone:
        url = gone.url

    with pytest.raises(SiteUnavailable):
        download(f"{url}/pub/x", f"{url}/pub/", "text/plain", AGENT)


def test_something_that_is_not_http_is_unavailable(server: SiteServer) -> None:
    server.routes["/pub/x"] = junk

    with pytest.raises(SiteUnavailable):
        get(server)


def test_requests_go_one_at_a_time(server: SiteServer) -> None:
    server.routes["/pub/x"] = silent
    with pytest.raises(SiteUnavailable):
        get(server)
    server.routes["/pub/y"] = reply(body=b"second")

    started = time.monotonic()
    second = get(server, "/pub/y")

    assert second == b"second"
    assert time.monotonic() - started < site_http.READ_SECONDS + 1


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (b'{"a": [1, 2]}', {"a": [1, 2]}),
        (b"[]", []),
        (b"null", None),
        ('{"name": "é"}'.encode(), {"name": "é"}),
    ],
)
def test_json_bodies_are_read(body: bytes, expected: object) -> None:
    assert json_body(body) == expected


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<html>",
        b'{"a":',
        b"[" * 200_000,
        b'{"a":' * 200_000,
        b"\xff\xfe\x00",
        b"NaN" * 3,
    ],
)
def test_other_bodies_are_a_bad_response(body: bytes) -> None:
    with pytest.raises(BadResponse):
        json_body(body)


def test_every_error_has_a_code_the_rows_may_hold() -> None:
    codes = {
        error.code
        for error in (UserNotFound, SiteBusy, SiteUnavailable, BadResponse, NotFound)
    }

    assert codes == {
        "unknown_username",
        "site_busy",
        "site_unavailable",
        "site_bad_response",
    }
