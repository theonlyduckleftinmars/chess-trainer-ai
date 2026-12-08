from fastapi.testclient import TestClient

from tests.support import FakeCounter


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
