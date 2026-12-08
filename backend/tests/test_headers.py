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
PRODUCTION = {
    "ENVIRONMENT": "production",
    "SUPABASE_URL": "https://abc.supabase.co",
    "WEB_ORIGIN": "https://app.example.com",
    "REDIS_URL": "rediss://:pw@redis.example.com:6380/0",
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
    for origin in (EVIL, {"Origin": "null"}, {"Origin": WEB_ORIGIN + ".evil.com"}):
        response = client.get("/health", headers=origin)

        assert "access-control-allow-origin" not in response.headers
        assert "Origin" in response.headers["vary"]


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
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "*" not in response.headers["access-control-allow-methods"]
    assert (
        response.headers["access-control-allow-headers"]
        == "authorization, content-type"
    )
    assert "access-control-allow-credentials" not in response.headers
    assert response.json() == {
        "success": True,
        "data": None,
        "error": None,
        "meta": None,
    }
    assert counter.calls == []
    assert_secure(response)


@pytest.mark.parametrize(
    "extra",
    [
        {"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
        {**ORIGIN, "Access-Control-Request-Method": "PATCH"},
        {
            **ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-evil",
        },
    ],
)
def test_a_preflight_that_is_not_acceptable_is_refused_in_the_response_shape(
    client: TestClient, extra: dict[str, str]
) -> None:
    response = client.options("/test/write", headers=extra)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"
    assert "access-control-allow-origin" not in response.headers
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
