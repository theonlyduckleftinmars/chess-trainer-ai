import re
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from tests.support import LEAKY_EMAIL, FakeCounter, JwksServer, Signer

CANARY = "canary-3c81e"
REQUEST_ID = re.compile(r"^[0-9a-f]{32}$")


def assert_error(response: httpx2.Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert set(body) == {"success", "data", "error", "meta"}
    assert body["success"] is False
    assert body["data"] is None
    assert body["meta"] is None
    assert set(body["error"]) == {"code", "message", "request_id"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert REQUEST_ID.match(body["error"]["request_id"])
    error: dict[str, Any] = body["error"]
    return error


def test_a_success_has_the_same_four_keys(client: TestClient, token: str) -> None:
    response = client.get("/test/whoami", headers={"Authorization": f"Bearer {token}"})

    body = response.json()
    assert set(body) == {"success", "data", "error", "meta"}
    assert (body["success"], body["error"], body["meta"]) == (True, None, None)


def test_404_for_a_route_that_does_not_exist(client: TestClient) -> None:
    response = client.get(f"/nope/{CANARY}?x={CANARY}")

    assert_error(response, 404, "not_found")
    assert CANARY not in response.text


def test_a_trailing_slash_is_a_404_not_a_redirect(client: TestClient) -> None:
    response = client.get("/health/", follow_redirects=False)

    assert_error(response, 404, "not_found")


def test_405_keeps_the_allow_header(client: TestClient) -> None:
    response = client.delete("/health")

    assert_error(response, 405, "method_not_allowed")
    assert "GET" in response.headers["allow"]


def test_413_for_a_body_over_the_limit(client: TestClient) -> None:
    response = client.post("/test/echo", content=b"x" * (64 * 1024 + 1))

    assert_error(response, 413, "payload_too_large")


@pytest.mark.parametrize(
    ("content", "headers"),
    [
        (f'{{"name": ["{CANARY}"]}}', {"content-type": "application/json"}),
        (f'{{"name": {{"{CANARY}": 1}}}}', {"content-type": "application/json"}),
        (f'{{"wrong": "{CANARY}"}}', {"content-type": "application/json"}),
        (f"{{not json {CANARY}", {"content-type": "application/json"}),
        (CANARY, {"content-type": "text/plain"}),
    ],
)
def test_422_never_repeats_the_input(
    client: TestClient, content: str, headers: dict[str, str]
) -> None:
    response = client.post("/test/echo", content=content, headers=headers)

    assert_error(response, 422, "invalid_request")
    assert CANARY not in response.text


def test_429_says_how_long_to_wait(client: TestClient, token: str) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    statuses = [client.post("/test/write", headers=headers) for _ in range(11)]

    assert [r.status_code for r in statuses[:10]] == [200] * 10
    assert_error(statuses[10], 429, "rate_limited")
    assert 1 <= int(statuses[10].headers["retry-after"]) <= 60


def test_500_shows_no_exception_and_no_traceback(client: TestClient) -> None:
    response = client.get("/test/boom")

    assert_error(response, 500, "internal_error")
    for leaked in (LEAKY_EMAIL, "RuntimeError", "Traceback", "boom", "test_responses"):
        assert leaked not in response.text


def test_503_when_redis_is_down_for_a_write(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    counter.failure = RedisConnectionError("down")

    response = client.post("/test/write", headers={"Authorization": f"Bearer {token}"})

    assert_error(response, 503, "service_unavailable")


def test_503_when_the_keys_cannot_be_fetched(
    client: TestClient, jwks: JwksServer, token: str
) -> None:
    jwks.status = 503

    response = client.get("/test/whoami", headers={"Authorization": f"Bearer {token}"})

    assert_error(response, 503, "service_unavailable")


def test_401_has_the_shape_too(client: TestClient) -> None:
    assert_error(client.get("/test/whoami"), 401, "unauthorized")


def test_every_request_gets_its_own_request_id(client: TestClient) -> None:
    ids = {client.get("/nope").json()["error"]["request_id"] for _ in range(20)}

    assert len(ids) == 20


def test_a_request_id_sent_by_the_client_is_ignored(client: TestClient) -> None:
    response = client.get("/nope", headers={"X-Request-ID": CANARY})

    assert CANARY not in response.text


def test_an_error_after_the_response_started_does_not_escape(
    jwks: JwksServer, counter: FakeCounter, signer: Signer
) -> None:
    from starlette.responses import StreamingResponse

    from tests.support import build_app, settings_for

    app = build_app(settings_for(jwks.url), counter)

    @app.get("/test/stream")
    def stream() -> StreamingResponse:
        def chunks() -> Any:
            yield b"first"
            raise RuntimeError(LEAKY_EMAIL)

        return StreamingResponse(chunks())

    with TestClient(app, raise_server_exceptions=True) as client:
        try:
            response = client.get("/test/stream")
            body = response.text
        except Exception as error:  # noqa: BLE001
            body = str(error)

    assert LEAKY_EMAIL not in body


def test_503_when_the_database_cannot_be_reached(
    client: TestClient, token: str, caplog: pytest.LogCaptureFixture
) -> None:
    response = client.get("/test/db", headers={"Authorization": f"Bearer {token}"})

    error = assert_error(response, 503, "service_unavailable")
    assert "InterfaceError" in caplog.text
    assert "127.0.0.1" not in response.text
    assert error["request_id"] in caplog.text
