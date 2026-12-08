import ipaddress
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import (
    BusyLoadingError,
    ResponseError,
)
from redis.exceptions import (
    ConnectionError as RedisConnectionError,
)
from redis.exceptions import (
    TimeoutError as RedisTimeoutError,
)

from app.ratelimit import (
    IP_LIMIT,
    USER_READ_LIMIT,
    USER_WRITE_LIMIT,
    WINDOW_SECONDS,
    client_key,
)
from app.settings import IPNetwork
from tests.support import (
    FakeCounter,
    JwksServer,
    Signer,
    build_app,
    settings_for,
    user_of,
)

CLIENT_IP = "203.0.113.9"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_d10_numbers() -> None:
    assert (IP_LIMIT, USER_READ_LIMIT, USER_WRITE_LIMIT, WINDOW_SECONDS) == (
        300,
        120,
        10,
        60,
    )


def test_the_301st_request_in_a_minute_from_one_ip_gets_429(
    client: TestClient, counter: FakeCounter
) -> None:
    statuses = [client.get("/nope").status_code for _ in range(IP_LIMIT + 1)]

    assert set(statuses[:IP_LIMIT]) == {404}
    assert statuses[IP_LIMIT] == 429
    assert counter.calls[0] == f"rl:ip:{CLIENT_IP}"


def test_the_limit_resets_when_the_window_ends(
    jwks: JwksServer,
) -> None:
    clock = [1000.0]
    counter = FakeCounter(now=lambda: clock[0])
    with TestClient(
        build_app(settings_for(jwks.url), counter), client=(CLIENT_IP, 1)
    ) as c:
        assert [c.get("/nope").status_code for _ in range(IP_LIMIT + 1)][-1] == 429
        clock[0] += WINDOW_SECONDS - 1
        assert c.get("/nope").status_code == 429
        clock[0] += 2

        assert c.get("/nope").status_code == 404


def test_the_ip_check_runs_before_the_token_is_verified(
    client: TestClient, counter: FakeCounter, jwks: JwksServer, token: str
) -> None:
    for _ in range(IP_LIMIT):
        client.get("/nope")

    response = client.get("/test/whoami", headers=auth(token))

    assert response.status_code == 429
    assert jwks.requests == 0


def test_a_token_check_happens_before_the_user_is_counted(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    client.get("/test/whoami", headers={"Authorization": "Bearer junk"})

    assert counter.calls == [f"rl:ip:{CLIENT_IP}"]


def test_the_ip_is_counted_first_then_the_user(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    client.get("/test/whoami", headers=auth(token))

    assert counter.calls == [
        f"rl:ip:{CLIENT_IP}",
        f"rl:user:{user_of(token)}:read",
    ]


def test_reads_are_limited_to_120_a_minute_per_user(
    client: TestClient, token: str
) -> None:
    statuses = [
        client.get("/test/whoami", headers=auth(token)).status_code
        for _ in range(USER_READ_LIMIT + 1)
    ]

    assert set(statuses[:USER_READ_LIMIT]) == {200}
    assert statuses[USER_READ_LIMIT] == 429


def test_writes_are_limited_to_10_a_minute_per_user_and_reads_are_separate(
    client: TestClient, token: str
) -> None:
    for _ in range(USER_WRITE_LIMIT):
        assert client.post("/test/write", headers=auth(token)).status_code == 200

    assert client.post("/test/write", headers=auth(token)).status_code == 429
    assert client.get("/test/whoami", headers=auth(token)).status_code == 200


def test_one_user_hitting_the_limit_does_not_slow_another(
    client: TestClient, signer: Signer, jwks: JwksServer, token: str
) -> None:
    other = signer.token(jwks.url)
    for _ in range(USER_WRITE_LIMIT + 1):
        client.post("/test/write", headers=auth(token))

    assert client.post("/test/write", headers=auth(other)).status_code == 200


def test_health_is_never_counted(client: TestClient, counter: FakeCounter) -> None:
    for _ in range(IP_LIMIT + 50):
        assert client.get("/health").status_code == 200

    assert counter.calls == []


@pytest.mark.parametrize(
    "failure",
    [
        RedisConnectionError("down"),
        RedisTimeoutError("slow"),
        BusyLoadingError("loading"),
        ResponseError("OOM command not allowed"),
        ConnectionResetError("reset"),
        TimeoutError("timed out"),
    ],
)
def test_with_redis_down_writes_get_503_and_reads_keep_working(
    client: TestClient, counter: FakeCounter, token: str, failure: Exception
) -> None:
    counter.failure = failure

    assert client.post("/test/write", headers=auth(token)).status_code == 503
    assert client.put("/test/open").status_code == 503
    assert client.delete("/anything").status_code == 503
    assert client.get("/test/whoami", headers=auth(token)).status_code == 200
    assert client.get("/nope").status_code == 404
    assert client.get("/health").status_code == 200


def test_with_redis_down_only_for_the_user_check_writes_still_get_503(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    counter.failure = RedisConnectionError("down")
    counter.failing_prefix = "rl:user:"

    assert client.post("/test/write", headers=auth(token)).status_code == 503
    assert client.get("/test/whoami", headers=auth(token)).status_code == 200


def test_reads_keep_working_without_a_limit_when_redis_is_down(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    counter.failure = RedisConnectionError("down")

    statuses = {
        client.get("/test/whoami", headers=auth(token)).status_code for _ in range(200)
    }

    assert statuses == {200}


def test_a_bug_in_the_counter_is_a_500_not_a_free_pass(
    client: TestClient, counter: FakeCounter, token: str
) -> None:
    counter.failure = ValueError("bug")

    assert client.get("/test/whoami", headers=auth(token)).status_code == 500


def test_a_real_redis_client_that_cannot_connect_is_treated_as_down(
    jwks: JwksServer, token: str
) -> None:
    app = build_app(settings_for(jwks.url, REDIS_URL="redis://127.0.0.1:1/0"), None)  # type: ignore[arg-type]

    with TestClient(app) as client:
        assert client.post("/test/write", headers=auth(token)).status_code == 503
        assert client.get("/test/whoami", headers=auth(token)).status_code == 200
        assert client.get("/health").status_code == 200


def scope_for(peer: str | None, *forwarded: str) -> dict[str, Any]:
    return {
        "type": "http",
        "client": (peer, 1234) if peer else None,
        "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded],
    }


def nets(*cidrs: str) -> tuple[IPNetwork, ...]:
    return tuple(ipaddress.ip_network(c) for c in cidrs)


def test_a_proxy_header_is_ignored_when_no_proxy_is_trusted() -> None:
    assert client_key(scope_for("198.51.100.4", "1.2.3.4"), ()) == "198.51.100.4"


def test_a_proxy_header_is_ignored_when_the_peer_is_not_a_trusted_proxy() -> None:
    scope = scope_for("198.51.100.4", "1.2.3.4")

    assert client_key(scope, nets("10.0.0.0/8")) == "198.51.100.4"


def test_a_trusted_proxy_gives_the_client_from_the_header() -> None:
    scope = scope_for("10.0.0.5", "1.2.3.4")

    assert client_key(scope, nets("10.0.0.0/8")) == "1.2.3.4"


def test_entries_a_client_prepends_are_ignored() -> None:
    scope = scope_for("10.0.0.5", "9.9.9.9, 1.2.3.4")

    assert client_key(scope, nets("10.0.0.0/8")) == "1.2.3.4"


def test_a_chain_of_trusted_proxies_is_walked_from_the_right() -> None:
    scope = scope_for("10.0.0.5", "9.9.9.9, 1.2.3.4, 10.0.0.9")

    assert client_key(scope, nets("10.0.0.0/8")) == "1.2.3.4"


def test_when_every_entry_is_trusted_the_leftmost_is_used() -> None:
    scope = scope_for("10.0.0.5", "10.0.0.1, 10.0.0.2")

    assert client_key(scope, nets("10.0.0.0/8")) == "10.0.0.1"


def test_several_header_lines_count_as_one_list() -> None:
    scope = scope_for("10.0.0.5", "9.9.9.9", "1.2.3.4")

    assert client_key(scope, nets("10.0.0.0/8")) == "1.2.3.4"


@pytest.mark.parametrize("bad", ["garbage", "1.2.3.4:80", "1.2.3.4, nope", ""])
def test_a_header_that_cannot_be_read_falls_back_to_the_proxy(bad: str) -> None:
    scope = scope_for("10.0.0.5", bad)

    assert client_key(scope, nets("10.0.0.0/8")) == "10.0.0.5"


def test_a_trusted_proxy_without_the_header_is_counted_as_itself() -> None:
    assert client_key(scope_for("10.0.0.5"), nets("10.0.0.0/8")) == "10.0.0.5"


def test_ipv6_clients_share_one_limit_per_64_bit_prefix() -> None:
    a = client_key(scope_for("2001:db8:1:2::1"), ())
    b = client_key(scope_for("2001:db8:1:2:ffff::9"), ())
    c = client_key(scope_for("2001:db8:1:3::1"), ())

    assert a == b == "2001:db8:1:2::/64"
    assert c != a


def test_ipv4_mapped_addresses_count_as_ipv4() -> None:
    assert client_key(scope_for("::ffff:198.51.100.4"), ()) == "198.51.100.4"
    scope = scope_for("::ffff:10.0.0.5", "1.2.3.4")
    assert client_key(scope, nets("10.0.0.0/8")) == "1.2.3.4"


def test_a_client_that_is_not_an_ip_or_missing_still_gets_a_key() -> None:
    assert client_key(scope_for("testclient"), ()) == "testclient"
    assert client_key(scope_for(None), ()) == "unknown"


def test_through_the_app_a_spoofed_header_does_not_change_the_counted_ip(
    client: TestClient, counter: FakeCounter
) -> None:
    client.get("/nope", headers={"X-Forwarded-For": "1.2.3.4"})

    assert counter.calls == [f"rl:ip:{CLIENT_IP}"]


def test_through_the_app_a_trusted_proxy_header_is_used(
    jwks: JwksServer, counter: FakeCounter
) -> None:
    settings = settings_for(jwks.url, TRUSTED_PROXIES="203.0.113.0/24")
    with TestClient(build_app(settings, counter), client=(CLIENT_IP, 1)) as c:
        c.get("/nope", headers={"X-Forwarded-For": "1.2.3.4"})

    assert counter.calls == ["rl:ip:1.2.3.4"]
