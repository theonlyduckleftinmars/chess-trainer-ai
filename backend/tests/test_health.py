import threading
import time

import anyio.to_thread
from fastapi.testclient import TestClient

from tests.support import FakeCounter, JwksServer, build_app, settings_for


def test_health_returns_ok_in_the_response_shape(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {"status": "ok"},
        "error": None,
        "meta": None,
    }


def test_health_needs_no_token_and_never_touches_the_rate_limit(
    client: TestClient, counter: FakeCounter
) -> None:
    for _ in range(400):
        assert client.get("/health").status_code == 200

    assert counter.calls == []


def test_health_answers_while_every_worker_thread_is_busy(
    jwks: JwksServer, counter: FakeCounter
) -> None:
    started = threading.Event()
    release = threading.Event()
    app = build_app(settings_for(jwks.url), counter)

    @app.get("/test/hold")
    def hold() -> None:
        started.set()
        release.wait(5)

    def one_thread_only() -> None:
        anyio.to_thread.current_default_thread_limiter().total_tokens = 1

    with TestClient(app) as client:
        assert client.portal is not None
        client.portal.call(one_thread_only)
        busy = threading.Thread(target=client.get, args=("/test/hold",))
        busy.start()
        try:
            assert started.wait(5)
            began = time.monotonic()
            response = client.get("/health")
            waited = time.monotonic() - began
        finally:
            release.set()
            busy.join()

    assert response.status_code == 200
    assert waited < 1
