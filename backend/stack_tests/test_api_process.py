import re
from pathlib import Path

import httpx2
import pytest
from redis import Redis

from stack_tests.api import UVICORN_FLAGS, ApiProcess, WorkerProcess
from stack_tests.conftest import WEB_ORIGIN, api_env
from stack_tests.stack import Stack

pytestmark = pytest.mark.usefixtures("clean_limits")
CANARY = "canary-6b0e7"
METHOD_CANARY = "CANARY-6B0E7"
LEAKY_EMAIL = "someone@example.com"
README = Path(__file__).resolve().parents[2] / "README.md"
UVICORN_ACCESS_LINE = re.compile(r'127\.0\.0\.1:\d+ - "')
WITHOUT_ACCESS_LOG_FLAG = ("--host", "127.0.0.1", "--no-proxy-headers")


@pytest.fixture
def env(stack: Stack, database_url: str, redis_url: str) -> dict[str, str]:
    return api_env(stack, database_url, redis_url)


def traffic(api: ApiProcess, token: str | None = None) -> None:
    headers = {"X-Forwarded-For": "203.0.113.77"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    httpx2.get(f"{api.url}/test/open?email={LEAKY_EMAIL}&q={CANARY}", headers=headers)
    httpx2.get(f"{api.url}/nope/{CANARY}?q={CANARY}", headers=headers)
    httpx2.post(
        f"{api.url}/test/open?x={CANARY}",
        content=f'{{"email": "{LEAKY_EMAIL}", "x": "{CANARY}"}}',
        headers=headers,
    )
    httpx2.get(f"{api.url}/test/read?q={CANARY}", headers=headers)
    httpx2.get(f"{api.url}/test/boom?q={CANARY}", headers=headers)
    httpx2.request(METHOD_CANARY, f"{api.url}/test/open?q={CANARY}", headers=headers)
    with pytest.raises(httpx2.RemoteProtocolError):
        httpx2.get(f"{api.url}/test/stream-boom?q={CANARY}", headers=headers)


def assert_clean(output: str, token: str) -> None:
    for secret in (
        CANARY,
        METHOD_CANARY,
        LEAKY_EMAIL,
        "someone",
        token,
        "203.0.113.77",
    ):
        assert secret not in output, secret
    assert not UVICORN_ACCESS_LINE.search(output)
    assert "Traceback" not in output
    assert "Exception in ASGI application" not in output
    assert "RuntimeError: " not in output


@pytest.mark.parametrize("helper", [ApiProcess, WorkerProcess])
def test_a_process_helper_does_not_show_its_environment(
    helper: type[ApiProcess | WorkerProcess],
) -> None:
    assert CANARY not in repr(helper({"DATABASE_URL": CANARY}))


def test_the_readme_shows_the_flags_these_tests_use() -> None:
    text = README.read_text()

    assert "app.main:app_from_env --factory " + " ".join(UVICORN_FLAGS) in text


def test_the_log_has_our_line_per_request_and_nothing_that_is_forbidden(
    env: dict[str, str], access_token: str
) -> None:
    with ApiProcess(env) as api:
        traffic(api, access_token)
        output = api.output()

    assert_clean(output, access_token)
    lines = [
        line
        for line in output.splitlines()
        if " app.access " in line and "route=/health " not in line
    ]
    assert len(lines) == 7
    assert any("method=- route=/test/open status=405" in line for line in lines)
    assert any("route=/test/open status=200" in line for line in lines)
    assert any("route=- status=404" in line for line in lines)
    assert any("route=/test/boom status=500" in line for line in lines)
    assert any(
        " app.problems " in line and "RuntimeError at" in line
        for line in output.splitlines()
    )


def test_the_app_silences_the_uvicorn_access_log_even_without_the_flag(
    env: dict[str, str], access_token: str
) -> None:
    with ApiProcess(env, flags=WITHOUT_ACCESS_LOG_FLAG) as api:
        traffic(api, access_token)
        output = api.output()

    assert_clean(output, access_token)


def counted_ips(redis_client: Redis) -> set[str]:
    return {
        key.decode().removeprefix("rl:ip:") for key in redis_client.scan_iter("rl:ip:*")
    }


def test_a_spoofed_forwarded_for_header_does_not_change_the_counted_ip(
    env: dict[str, str], redis_client: Redis
) -> None:
    with ApiProcess(env) as api:
        httpx2.get(f"{api.url}/test/open", headers={"X-Forwarded-For": "203.0.113.77"})

    assert counted_ips(redis_client) == {"127.0.0.1"}


def test_without_the_flag_uvicorn_would_rewrite_the_ip_by_itself(
    env: dict[str, str], redis_client: Redis
) -> None:
    with ApiProcess(env, flags=("--host", "127.0.0.1", "--no-access-log")) as api:
        httpx2.get(f"{api.url}/test/open", headers={"X-Forwarded-For": "203.0.113.77"})

    assert counted_ips(redis_client) == {"203.0.113.77"}


def test_a_trusted_proxy_setting_is_what_makes_the_header_count(
    env: dict[str, str], redis_client: Redis
) -> None:
    with ApiProcess({**env, "TRUSTED_PROXIES": "127.0.0.1"}) as api:
        httpx2.get(f"{api.url}/test/open", headers={"X-Forwarded-For": "203.0.113.77"})

    assert counted_ips(redis_client) == {"203.0.113.77"}


def test_bad_settings_stop_the_process_with_a_message_and_no_secret(
    env: dict[str, str],
) -> None:
    bad = {**env, "REDIS_URL": f"http://:{CANARY}@example.com", "WEB_ORIGIN": "*"}

    with pytest.raises(RuntimeError) as stopped:
        with ApiProcess(bad):
            pass

    assert "REDIS_URL" in str(stopped.value)
    assert "WEB_ORIGIN" in str(stopped.value)
    assert CANARY not in str(stopped.value)


def test_the_real_server_adds_cors_and_security_headers_and_skips_preflights(
    env: dict[str, str], redis_client: Redis
) -> None:
    origin = {"Origin": WEB_ORIGIN}
    with ApiProcess(env) as api:
        preflight = httpx2.options(
            f"{api.url}/test/write",
            headers={**origin, "Access-Control-Request-Method": "POST"},
        )
        refused = httpx2.options(
            f"{api.url}/test/write",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        error = httpx2.get(f"{api.url}/nope", headers=origin)

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == WEB_ORIGIN
    assert refused.status_code == 400
    assert "access-control-allow-origin" not in refused.headers
    assert error.status_code == 404
    assert error.headers["access-control-allow-origin"] == WEB_ORIGIN
    for response in (preflight, refused, error):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["content-security-policy"] == (
            "default-src 'none'; frame-ancestors 'none'"
        )
    assert counted_ips(redis_client) == {"127.0.0.1"}
