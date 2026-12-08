import time
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from uuid import UUID

import httpx2
import pytest
from redis import Redis

from app.ratelimit import IP_LIMIT, USER_WRITE_LIMIT
from stack_tests.api import ApiProcess, TcpProxy
from stack_tests.conftest import api_env
from stack_tests.stack import Stack

pytestmark = pytest.mark.usefixtures("clean_limits")
PARALLEL = 40


def burst(count: int, send: Callable[[], int]) -> Counter[int]:
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        futures = [pool.submit(send) for _ in range(count)]
        return Counter(f.result() for f in futures)


def test_parallel_requests_from_one_ip_get_exactly_the_limit_through(
    api: ApiProcess, redis_client: Redis
) -> None:
    with httpx2.Client(timeout=30) as http:
        statuses = burst(
            IP_LIMIT + 100, lambda: http.get(f"{api.url}/test/open").status_code
        )

    assert statuses == {200: IP_LIMIT, 429: 100}
    assert redis_client.get("rl:ip:127.0.0.1") == str(IP_LIMIT + 100).encode()


def test_parallel_writes_from_one_user_get_exactly_the_limit_through(
    api: ApiProcess, access_token: str, signed_in_user: UUID, redis_client: Redis
) -> None:
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx2.Client(timeout=30) as http:
        statuses = burst(
            USER_WRITE_LIMIT + 30,
            lambda: http.post(f"{api.url}/test/write", headers=headers).status_code,
        )

    assert statuses == {200: USER_WRITE_LIMIT, 429: 30}
    ttl = redis_client.ttl(f"rl:user:{signed_in_user}:write")
    assert 1 <= ttl <= 60


def test_every_counter_the_app_made_has_an_expiry(
    api: ApiProcess, access_token: str, redis_client: Redis
) -> None:
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx2.Client(timeout=30) as http:
        burst(60, lambda: http.get(f"{api.url}/test/read", headers=headers).status_code)

    keys = list(redis_client.scan_iter("rl:*"))
    assert len(keys) == 2
    assert all(redis_client.ttl(key) > 0 for key in keys)


def test_health_leaves_no_counter_behind(api: ApiProcess, redis_client: Redis) -> None:
    for _ in range(5):
        assert httpx2.get(f"{api.url}/health", timeout=10).status_code == 200

    assert list(redis_client.scan_iter("rl:*")) == []


@pytest.fixture
def through_a_proxy(
    stack: Stack, database_url: str, redis_url: str
) -> Iterator[tuple[ApiProcess, TcpProxy]]:
    target = urlsplit(redis_url)
    proxy = TcpProxy(target.hostname or "127.0.0.1", target.port or 6379)
    proxy.start()
    env = api_env(stack, database_url, f"redis://127.0.0.1:{proxy.port}/0")
    try:
        with ApiProcess(env) as process:
            yield process, proxy
    finally:
        proxy.stop()


def test_redis_stopped_mid_run_then_started_again(
    through_a_proxy: tuple[ApiProcess, TcpProxy], access_token: str
) -> None:
    api, proxy = through_a_proxy
    headers = {"Authorization": f"Bearer {access_token}"}

    def send(method: str, path: str, auth: bool = True) -> httpx2.Response:
        return httpx2.request(
            method, f"{api.url}{path}", headers=headers if auth else {}, timeout=10
        )

    assert send("POST", "/test/write").status_code == 200
    assert send("GET", "/test/read").status_code == 200

    proxy.stop()
    started = time.monotonic()
    down_write = send("POST", "/test/write")
    elapsed = time.monotonic() - started
    assert down_write.status_code == 503
    assert down_write.json()["error"]["code"] == "service_unavailable"
    assert elapsed < 1
    assert send("PUT", "/test/write").status_code == 503
    for _ in range(IP_LIMIT + 5):
        assert send("GET", "/test/read").status_code == 200
    assert send("GET", "/test/open", auth=False).status_code == 200
    assert send("GET", "/health", auth=False).status_code == 200

    proxy.start()
    assert send("POST", "/test/write").status_code == 200
    assert send("GET", "/test/read").status_code == 200


def test_redis_restarted_while_the_app_was_idle_does_not_fail_the_first_write(
    through_a_proxy: tuple[ApiProcess, TcpProxy], access_token: str
) -> None:
    api, proxy = through_a_proxy

    def write() -> int:
        headers = {"Authorization": f"Bearer {access_token}"}
        return httpx2.post(
            f"{api.url}/test/write", headers=headers, timeout=10
        ).status_code

    assert write() == 200
    proxy.stop()
    proxy.start()

    assert write() == 200


def test_a_redis_that_stops_answering_costs_a_write_about_a_second_not_ten(
    through_a_proxy: tuple[ApiProcess, TcpProxy], access_token: str
) -> None:
    api, proxy = through_a_proxy
    headers = {"Authorization": f"Bearer {access_token}"}
    assert httpx2.post(f"{api.url}/test/write", headers=headers).status_code == 200

    proxy.stop()
    proxy.start(silent=True)
    started = time.monotonic()
    hung = httpx2.post(f"{api.url}/test/write", headers=headers, timeout=30)
    elapsed = time.monotonic() - started

    assert hung.status_code == 503
    assert 0.5 < elapsed < 2.5
    assert httpx2.get(f"{api.url}/health", timeout=10).status_code == 200
