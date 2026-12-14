import logging
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler

import pytest

from app import lichess_oauth
from app.lichess_oauth import CodeRejected, LichessOAuth
from app.site_http import BadResponse, SiteBusy, SiteUnavailable
from tests.site_server import (
    SiteServer,
    drip,
    json_reply,
    junk,
    reply,
    silent,
    site_server,
)
from tests.support import jwks_server, run_with_proxy_variables

TOKEN = "lip_secrettokenvalue123"  # noqa: S105 - a placeholder
GOOD = {"token_type": "Bearer", "access_token": TOKEN}
REDIRECT = "http://localhost:5173/settings/lichess"


def exchange(server: SiteServer) -> str:
    return LichessOAuth("agent", server.url).exchange("code", "verifier", REDIRECT)


def test_the_real_urls_are_fixed_and_https() -> None:
    assert lichess_oauth.ORIGIN == "https://lichess.org"
    assert lichess_oauth.AUTHORIZE_URL == "https://lichess.org/oauth"
    assert lichess_oauth.TOTAL_SECONDS == 5
    assert lichess_oauth.MAX_RESPONSE_BYTES <= 16 * 1024


def test_a_good_answer_gives_the_token_and_sends_our_agent() -> None:
    with site_server() as server:
        server.routes["/api/token"] = json_reply(GOOD)

        assert exchange(server) == TOKEN

        assert server.requests[0]["headers"]["User-Agent"] == "agent"


@pytest.mark.parametrize("script", [junk, silent, drip])
def test_no_usable_answer_is_unavailable_within_the_limit(
    script: Callable[[BaseHTTPRequestHandler], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lichess_oauth, "TOTAL_SECONDS", 0.4)
    with site_server() as server:
        server.routes["/api/token"] = script
        started = time.monotonic()

        with pytest.raises(SiteUnavailable):
            exchange(server)

        assert time.monotonic() - started < 2


def test_a_big_answer_is_refused() -> None:
    big = b'{"token_type":"Bearer","access_token":"' + b"a" * 20_000 + b'"}'
    with site_server() as server:
        server.routes["/api/token"] = reply(200, big)

        with pytest.raises(BadResponse):
            exchange(server)


def test_a_redirect_is_not_followed() -> None:
    with site_server() as elsewhere, site_server() as server:
        server.routes["/api/token"] = reply(
            302, headers={"Location": f"{elsewhere.url}/api/token"}
        )

        with pytest.raises(SiteUnavailable):
            exchange(server)

        assert elsewhere.requests == []


@pytest.mark.parametrize(
    ("status", "error"),
    [(400, CodeRejected), (401, CodeRejected), (429, SiteBusy), (500, SiteUnavailable)],
)
def test_statuses_become_the_matching_errors(
    status: int, error: type[Exception]
) -> None:
    with site_server() as server:
        server.routes["/api/token"] = reply(status)

        with pytest.raises(error):
            exchange(server)


def test_a_refused_connection_is_unavailable() -> None:
    with site_server() as server:
        pass

    with pytest.raises(SiteUnavailable):
        exchange(server)


def test_revoking_never_raises_and_logs_no_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    with site_server() as server:
        server.routes["/api/token"] = reply(500)

        LichessOAuth("agent", server.url).revoke(TOKEN)

    assert "lichess token not revoked" in caplog.text
    assert TOKEN not in caplog.text


def test_a_system_proxy_setting_cannot_divert_the_calls() -> None:
    code = (
        "import sys\n"
        "from app.lichess_oauth import LichessOAuth\n"
        "token = LichessOAuth('agent', sys.argv[1]).exchange('c', 'v', 'http://x/y')\n"
        "assert token.startswith('lip_')\n"
    )
    with site_server() as server, jwks_server() as proxy:
        server.routes["/api/token"] = json_reply(GOOD)
        run_with_proxy_variables(code, proxy.url, server.url)

        assert len(server.requests) == 1
        assert proxy.requests == 0
