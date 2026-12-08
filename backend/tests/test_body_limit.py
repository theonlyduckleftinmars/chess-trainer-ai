import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from app.middleware import MAX_BODY_BYTES, BodyLimit, RequestContext

LIMIT = 64 * 1024


def echo_payload(size: int) -> bytes:
    overhead = len(json.dumps({"name": ""}))
    return json.dumps({"name": "a" * (size - overhead)}).encode()


def chunked(total: int, piece: int = 4096) -> Iterator[bytes]:
    sent = 0
    while sent < total:
        yield b"a" * min(piece, total - sent)
        sent += piece


def test_the_limit_is_64_kb() -> None:
    assert MAX_BODY_BYTES == LIMIT


def test_a_body_of_exactly_64_kb_is_accepted(client: TestClient) -> None:
    body = echo_payload(LIMIT)
    assert len(body) == LIMIT

    response = client.post(
        "/test/echo", content=body, headers={"content-type": "application/json"}
    )

    assert response.status_code == 200


def test_a_body_one_byte_over_is_rejected_by_content_length(client: TestClient) -> None:
    response = client.post(
        "/test/echo",
        content=echo_payload(LIMIT + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.request.headers["content-length"] == str(LIMIT + 1)
    assert response.headers["connection"] == "close"
    assert response.json()["error"]["code"] == "payload_too_large"


def test_a_body_over_the_limit_is_rejected_before_the_token_is_checked(
    client: TestClient,
) -> None:
    response = client.post("/test/whoami", content=b"x" * (LIMIT + 1))

    assert response.status_code == 413


def test_a_chunked_body_over_the_limit_is_rejected_without_content_length(
    client: TestClient,
) -> None:
    response = client.post(
        "/test/echo",
        content=chunked(LIMIT + 1, piece=1),
        headers={"content-type": "application/json"},
    )

    assert "content-length" not in response.request.headers
    assert response.request.headers["transfer-encoding"] == "chunked"
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_a_chunked_body_at_the_limit_is_accepted(client: TestClient) -> None:
    body = echo_payload(LIMIT)

    response = client.post(
        "/test/echo",
        content=(body[i : i + 1000] for i in range(0, len(body), 1000)),
        headers={"content-type": "application/json"},
    )

    assert "content-length" not in response.request.headers
    assert response.status_code == 200


def test_a_lying_content_length_cannot_get_more_through() -> None:
    sent: list[Message] = []
    seen_bytes = 0

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal seen_bytes
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            seen_bytes += len(message["body"])
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    chunks = [{"type": "http.request", "body": b"a" * 10_000, "more_body": True}] * 20

    async def receive() -> Message:
        return chunks.pop(0) if chunks else {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        sent.append(message)

    import asyncio

    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/x",
        "headers": [(b"content-length", b"100")],
    }
    asyncio.run(BodyLimit(RequestContext(app))(scope, receive, send))

    assert sent[0]["status"] == 413
    assert seen_bytes <= LIMIT


def test_the_app_stops_reading_once_the_limit_is_passed() -> None:
    reads = 0
    outcome: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal reads
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                outcome.append("disconnected")
                break
            reads += 1
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    pieces = [{"type": "http.request", "body": b"a" * 8192, "more_body": True}] * 100
    sent: list[Message] = []

    async def receive() -> Message:
        return pieces.pop(0)

    async def send(message: Message) -> None:
        sent.append(message)

    import asyncio

    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/x",
        "headers": [],
    }
    asyncio.run(BodyLimit(RequestContext(app))(scope, receive, send))

    assert reads == 8
    assert outcome == ["disconnected"]
    assert [m["status"] for m in sent if m["type"] == "http.response.start"] == [413]
    assert len(pieces) == 100 - 9


@pytest.mark.parametrize("method", ["put", "delete", "patch"])
def test_the_limit_applies_to_every_method(client: TestClient, method: str) -> None:
    response = client.request(method, "/test/open", content=b"x" * (LIMIT + 1))

    assert response.status_code == 413


def test_a_declared_length_over_the_limit_is_refused_without_reading_any_body() -> None:
    reads = 0
    sent: list[Message] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        raise AssertionError("the app must not run")

    async def receive() -> Message:
        nonlocal reads
        reads += 1
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    import asyncio

    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/x",
        "headers": [(b"content-length", str(LIMIT + 1).encode())],
    }
    asyncio.run(BodyLimit(RequestContext(app))(scope, receive, send))

    assert reads == 0
    assert sent[0]["status"] == 413


@pytest.mark.parametrize("length", [b"\xb2", b"\xb3", b"\xb9", b"1\xb2"])
def test_a_content_length_of_non_ascii_digits_is_ignored_instead_of_raising(
    length: bytes,
) -> None:
    sent: list[Message] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    import asyncio

    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/x",
        "headers": [(b"content-length", length)],
    }
    asyncio.run(BodyLimit(RequestContext(app))(scope, receive, send))

    assert sent[0]["status"] == 200
