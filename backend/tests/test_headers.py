import httpx2
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.middleware import SECURITY_HEADERS
from tests.support import (
    WEB_ORIGIN,
    FakeCounter,
    JwksServer,
    build_app,
    settings_for,
)

ORIGIN = {"Origin": WEB_ORIGIN}
EVIL = {"Origin": "https://evil.example.com"}
LOOKALIKES = (
    {"Origin": "null"},
    {"Origin": WEB_ORIGIN + ".evil.com"},
    {"Origin": WEB_ORIGIN + "/"},
    {"Origin": WEB_ORIGIN.upper()},
    {"Origin": WEB_ORIGIN.replace("http://", "https://")},
)
PRODUCTION = {
    "ENVIRONMENT": "production",
    "SUPABASE_URL": "https://abc.supabase.co",
    "WEB_ORIGIN": "https://app.example.com",
    "REDIS_URL": "rediss://:pw@redis.example.com:6380/0",
    "IMPORT_USER_AGENT": "chess-coach/1.0 (+https://app.example.com)",
}


def assert_secure(response: httpx2.Response) -> None:
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value, name
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; frame-ancestors 'none'"
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "max-age=" in response.headers["strict-transport-security"]


def every_status(
    client: TestClient, counter: FakeCounter, token: str
) -> dict[int, httpx2.Response]:
    auth = {"Authorization": f"Bearer {token}"}
    answers = {
        200: client.get("/health"),
        401: client.get("/test/whoami"),
        404: client.get("/nope"),
        405: client.delete("/health"),
        413: client.post("/test/echo", content=b"x" * (64 * 1024 + 1)),
        422: client.post("/test/echo", json={"name": 1}),
        500: client.get("/test/boom"),
    }
    counter.failure = RedisConnectionError("down")
    answers[503] = client.post("/test/write", headers=auth)
    counter.failure = None
    counter.cells.clear()
    for _ in range(11):
        answers[429] = client.post("/test/write", headers=auth)
    return answers


def test_security_headers_are_on_every_status(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    answers = every_status(client, counter, token)

    assert sorted(answers) == [200, 401, 404, 405, 413, 422, 429, 500, 503]
    for status, response in answers.items():
        assert response.status_code == status
        assert_secure(response)


def test_cors_headers_are_on_every_status_for_the_web_origin(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    client.headers.update(ORIGIN)
    answers = every_status(client, counter, token)

    for status, response in answers.items():
        assert response.headers["access-control-allow-origin"] == WEB_ORIGIN, status
        assert "Origin" in response.headers["vary"], status
        assert "access-control-allow-credentials" not in response.headers, status


def test_another_origin_gets_no_cors_headers(client: TestClient) -> None:
    for origin in (EVIL, *LOOKALIKES):
        response = client.get("/health", headers=origin)

        assert "access-control-allow-origin" not in response.headers
        assert "access-control-allow-credentials" not in response.headers


def test_cors_never_answers_with_a_wildcard(client: TestClient) -> None:
    for headers in (ORIGIN, EVIL, {}):
        response = client.get("/health", headers=headers)

        assert response.headers.get("access-control-allow-origin") != "*"


def test_a_preflight_from_the_web_origin_is_allowed_without_a_token_or_a_count(
    client: TestClient, counter: FakeCounter
) -> None:
    response = client.options(
        "/test/write",
        headers={
            **ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == WEB_ORIGIN
    assert response.headers["access-control-allow-methods"] == "GET, POST, PUT, DELETE"
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed
    assert "content-type" in allowed
    assert "*" not in allowed
    assert response.headers["access-control-max-age"] == "600"
    assert "access-control-allow-credentials" not in response.headers
    assert counter.calls == []
    assert_secure(response)


@pytest.mark.parametrize("origin", [EVIL, *LOOKALIKES])
def test_a_preflight_from_any_other_origin_is_refused_with_no_allowed_origin(
    client: TestClient, counter: FakeCounter, origin: dict[str, str]
) -> None:
    response = client.options(
        "/test/write", headers={**origin, "Access-Control-Request-Method": "GET"}
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-credentials" not in response.headers
    assert counter.calls == []
    assert_secure(response)


@pytest.mark.parametrize("method", ["PATCH", "HEAD", "OPTIONS", "TRACE"])
def test_a_preflight_for_a_method_we_do_not_allow_is_refused(
    client: TestClient, method: str
) -> None:
    response = client.options(
        "/test/write", headers={**ORIGIN, "Access-Control-Request-Method": method}
    )

    assert response.status_code == 400
    assert_secure(response)


@pytest.mark.parametrize("header", ["x-evil", "authorization, x-evil", "cookie"])
def test_a_preflight_for_a_header_we_do_not_allow_is_refused(
    client: TestClient, header: str
) -> None:
    response = client.options(
        "/test/write",
        headers={
            **ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": header,
        },
    )

    assert response.status_code == 400
    assert_secure(response)


def test_docs_pages_are_off_in_production(
    jwks: JwksServer, counter: FakeCounter
) -> None:
    app = build_app(settings_for(jwks.url, **PRODUCTION), counter)

    with TestClient(app) as client:
        for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            assert client.get(path).status_code == 404, path


def test_docs_pages_are_on_in_development(client: TestClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        response = client.get(path)

        assert response.status_code == 200, path
        assert_secure(response)
