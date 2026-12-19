import base64
import hashlib
import logging
import time
import urllib.parse
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import ProgrammingError

from app.lichess_oauth import LichessOAuth
from app.lichess_verify import RedisVerifyStates
from tests.site_server import SiteServer, json_reply, reply, site_server
from tests.support import (
    WEB_ORIGIN,
    FakeBackoff,
    FakeCounter,
    FakeVerifyStates,
    user_of,
)

CANARY = "canary-5d09e"
TOKEN = "lip_secrettokenvalue123"  # noqa: S105 - a placeholder
CODE = "liu_authorizationcode456"
STATE = "A" * 43
OTHER_STATE = "B" * 43
VERIFIER = "v" * 64
START = "/chess-accounts/lichess/verify/start"
FINISH = "/chess-accounts/lichess/verify/finish"
VERIFIED = SimpleNamespace(
    site="lichess",
    username="bob",
    last_synced_at=None,
    auto_sync_until=None,
    verified_at=datetime(2026, 12, 11, tzinfo=UTC),
)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def lichess() -> Iterator[SiteServer]:
    with site_server() as server:
        server.routes = {
            "/api/token": lambda h: (
                json_reply({"token_type": "Bearer", "access_token": TOKEN})(h)
                if h.command == "POST"
                else reply(204, b"")(h)
            ),
            "/api/account": json_reply({"id": "bob", "username": "Bob"}),
        }
        yield server


@pytest.fixture
def app(client: TestClient, lichess: SiteServer) -> FastAPI:
    app = cast(FastAPI, client.app)
    app.state.lichess_oauth = LichessOAuth("test-agent", lichess.url)
    return app


@pytest.fixture
def states(app: FastAPI) -> FakeVerifyStates:
    held = app.state.verify_states
    assert isinstance(held, FakeVerifyStates)
    return held


@pytest.fixture
def backoff(app: FastAPI) -> FakeBackoff:
    held = app.state.backoff
    assert isinstance(held, FakeBackoff)
    return held


@pytest.fixture
def stored(session: MagicMock) -> MagicMock:
    session.scalar.return_value = "bob"
    session.execute.return_value.scalar_one.return_value = True
    session.execute.return_value.one.return_value = VERIFIED
    return session


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    for secret in (TOKEN, CODE, STATE, VERIFIER, CANARY):
        assert secret not in response.text


def finish(client: TestClient, token: str, state: str = STATE) -> Any:
    return client.post(FINISH, json={"code": CODE, "state": state}, headers=auth(token))


def revoked(lichess: SiteServer) -> list[dict[str, Any]]:
    return [r for r in lichess.requests if r["method"] == "DELETE"]


def test_start_needs_a_linked_lichess_account(
    client: TestClient, token: str, session: MagicMock, states: FakeVerifyStates
) -> None:
    session.scalar.return_value = None

    response = client.post(START, headers=auth(token))

    assert_error(response, 409, "account_not_linked")
    assert states.held == {}


def test_start_returns_a_pkce_url_with_no_scope_and_keeps_the_state_for_the_user(
    client: TestClient, token: str, stored: MagicMock, states: FakeVerifyStates
) -> None:
    response = client.post(START, headers=auth(token))

    assert response.status_code == 200
    url = urllib.parse.urlsplit(response.json()["data"]["authorize_url"])
    query = dict(urllib.parse.parse_qsl(url.query, strict_parsing=True))
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://lichess.org/oauth"
    assert query.keys() == {
        "response_type",
        "client_id",
        "redirect_uri",
        "code_challenge_method",
        "code_challenge",
        "state",
    }
    assert query["response_type"] == "code"
    assert query["client_id"] == "chrainer.ai"
    assert query["code_challenge_method"] == "S256"
    assert query["redirect_uri"] == f"{WEB_ORIGIN}/settings/lichess"
    [(state, (owner, verifier))] = states.held.items()
    assert query["state"] == state
    assert owner == user_of(token)
    assert len(state) == 43
    digest = hashlib.sha256(verifier.encode()).digest()
    assert (
        query["code_challenge"]
        == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    )
    assert "bob" not in response.text


def test_every_start_makes_a_new_state_and_verifier(
    client: TestClient, token: str, stored: MagicMock, states: FakeVerifyStates
) -> None:
    client.post(START, headers=auth(token))
    client.post(START, headers=auth(token))

    assert len(states.held) == 2
    assert len({verifier for _, verifier in states.held.values()}) == 2


def test_start_is_refused_while_lichess_rests(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    backoff: FakeBackoff,
) -> None:
    backoff.resting.add("lichess")

    response = client.post(START, headers=auth(token))

    assert_error(response, 503, "site_busy")
    assert states.held == {}


def test_a_store_outage_is_a_503_on_start_and_on_finish(
    client: TestClient, token: str, stored: MagicMock, states: FakeVerifyStates
) -> None:
    states.failure = RedisConnectionError(CANARY)

    assert_error(client.post(START, headers=auth(token)), 503, "service_unavailable")
    assert_error(finish(client, token), 503, "service_unavailable")


def test_the_whole_flow_verifies_and_revokes_the_token(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    started = client.post(START, headers=auth(token))
    [(state, (_, verifier))] = states.held.items()
    assert started.status_code == 200

    response = finish(client, token, state)

    assert response.status_code == 200
    assert response.json()["data"]["verified_at"] == "2026-12-11T00:00:00Z"
    exchange, account, revoke = lichess.requests
    form = dict(urllib.parse.parse_qsl(exchange["body"]))
    assert exchange["method"] == "POST"
    assert form == {
        "grant_type": "authorization_code",
        "code": CODE,
        "code_verifier": verifier,
        "redirect_uri": f"{WEB_ORIGIN}/settings/lichess",
        "client_id": "chrainer.ai",
    }
    assert account["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert (revoke["method"], revoke["path"]) == ("DELETE", "/api/token")
    assert revoke["headers"]["Authorization"] == f"Bearer {TOKEN}"
    call = stored.execute.call_args_list[0]
    assert "verify_chess_account" in str(call.args[0])
    assert call.args[1] == {"site": "lichess", "username": "bob"}
    logged = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (TOKEN, CODE, state, verifier):
        assert secret not in logged
    assert "lichess verify result=ok" in logged


def test_a_state_works_once(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)

    assert finish(client, token).status_code == 200
    again = finish(client, token)

    assert_error(again, 400, "lichess_state_invalid")
    assert len(lichess.requests) == 3


def test_unknown_expired_and_foreign_states_get_one_answer_and_no_outbound_call(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[OTHER_STATE] = (uuid4(), VERIFIER)

    unknown = finish(client, token, STATE)
    theirs = finish(client, token, OTHER_STATE)

    assert_error(unknown, 400, "lichess_state_invalid")
    assert_error(theirs, 400, "lichess_state_invalid")
    assert unknown.json()["error"]["message"] == theirs.json()["error"]["message"]
    assert lichess.requests == []
    assert states.held == {}
    stored.execute.assert_not_called()


def test_a_state_is_gone_before_any_call_to_lichess(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    lichess.routes["/api/token"] = reply(400, b'{"error":"invalid_grant"}')

    response = finish(client, token)

    assert_error(response, 400, "lichess_state_invalid")
    assert states.held == {}
    assert revoked(lichess) == []


def test_a_different_lichess_account_is_a_409_and_the_token_is_revoked(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    lichess.routes["/api/account"] = json_reply({"id": "alice"})

    response = finish(client, token)

    assert_error(response, 409, "lichess_account_mismatch")
    assert "alice" not in response.text
    assert len(revoked(lichess)) == 1
    stored.execute.assert_not_called()


@pytest.mark.parametrize(
    "answer",
    [
        json_reply({"id": "BOB"}),
        json_reply({"id": "bob "}),
        json_reply({"id": 7}),
        json_reply({}),
        reply(200, b"not json"),
        reply(200, b"[]"),
    ],
)
def test_only_an_exact_id_match_verifies(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    answer: Any,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    lichess.routes["/api/account"] = answer

    response = finish(client, token)

    assert response.status_code in (409, 503)
    assert len(revoked(lichess)) == 1
    stored.execute.assert_not_called()


@pytest.mark.parametrize("status", [401, 403, 404, 500, 502])
def test_a_failing_account_call_still_revokes_the_token(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    status: int,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    lichess.routes["/api/account"] = reply(status)

    response = finish(client, token)

    assert response.status_code in (400, 503)
    assert len(revoked(lichess)) == 1
    stored.execute.assert_not_called()


def test_a_database_failure_still_revokes_the_token(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    stored.execute.side_effect = RuntimeError(CANARY)

    response = finish(client, token)

    assert response.status_code == 500
    assert CANARY not in response.text
    assert len(revoked(lichess)) == 1


def test_an_account_verified_by_someone_else_is_a_409_and_the_token_is_revoked(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    stored.execute.side_effect = ProgrammingError(
        "stmt", {}, Exception({"C": "23505", "M": CANARY})
    )

    response = finish(client, token)

    assert_error(response, 409, "account_claimed")
    assert len(revoked(lichess)) == 1


def test_an_account_unlinked_meanwhile_is_a_409(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    stored.execute.return_value.scalar_one.return_value = False

    response = finish(client, token)

    assert_error(response, 409, "account_not_linked")
    assert len(revoked(lichess)) == 1


def test_no_linked_account_is_a_409_before_any_call_to_lichess(
    client: TestClient,
    token: str,
    session: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    session.scalar.return_value = None

    response = finish(client, token)

    assert_error(response, 409, "account_not_linked")
    assert lichess.requests == []


def test_a_429_from_lichess_starts_the_shared_rest_and_nothing_is_verified(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    backoff: FakeBackoff,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    lichess.routes["/api/token"] = reply(429)

    response = finish(client, token)

    assert_error(response, 503, "site_busy")
    assert backoff.resting == {"lichess"}
    stored.execute.assert_not_called()


def test_finish_is_refused_while_lichess_rests_and_keeps_the_state(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    backoff: FakeBackoff,
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    backoff.resting.add("lichess")

    response = finish(client, token)

    assert_error(response, 503, "site_busy")
    assert STATE in states.held
    assert lichess.requests == []


@pytest.mark.parametrize(
    "body",
    [
        {"access_token": "short", "token_type": "Bearer"},
        {"access_token": "lip_has space1", "token_type": "Bearer"},
        {"access_token": "lip_has\nnewline", "token_type": "Bearer"},
        {"access_token": TOKEN, "token_type": "Basic"},
        {"access_token": 5, "token_type": "Bearer"},
        {"token_type": "Bearer"},
    ],
)
def test_a_malformed_token_answer_is_refused_before_the_account_call(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    body: dict[str, Any],
) -> None:
    states.held[STATE] = (user_of(token), VERIFIER)
    lichess.routes["/api/token"] = json_reply(body)

    response = finish(client, token)

    assert_error(response, 503, "site_unavailable")
    assert [r["path"] for r in lichess.requests] == ["/api/token"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"code": CODE},
        {"state": STATE},
        {"code": CODE, "state": STATE, "user_id": str(uuid4())},
        {"code": "", "state": STATE},
        {"code": CODE, "state": "short"},
        {"code": f"{CANARY} x", "state": STATE},
        {"code": CODE, "state": STATE + "A"},
        {"code": 5, "state": STATE},
        {"code": [CODE], "state": STATE},
        [CANARY],
        None,
    ],
)
def test_a_malformed_finish_body_is_a_422_and_never_reaches_lichess(
    client: TestClient,
    token: str,
    stored: MagicMock,
    states: FakeVerifyStates,
    lichess: SiteServer,
    body: Any,
) -> None:
    response = client.post(FINISH, json=body, headers=auth(token))

    assert response.status_code == 422
    assert CANARY not in response.text
    assert lichess.requests == []


@pytest.mark.parametrize("path", [START, FINISH])
def test_both_need_a_signed_in_user(client: TestClient, path: str) -> None:
    assert client.post(path, json={"code": CODE, "state": STATE}).status_code == 401


@pytest.mark.parametrize(("path", "step"), [(START, "start"), (FINISH, "finish")])
def test_each_step_is_limited_to_ten_an_hour_per_user(
    client: TestClient,
    token: str,
    stored: MagicMock,
    counter: FakeCounter,
    lichess: SiteServer,
    path: str,
    step: str,
) -> None:
    key = f"rl:user:{user_of(token)}:lichess-verify-{step}"
    counter.cells[key] = (10, time.monotonic() + 3000)

    response = client.post(
        path, json={"code": CODE, "state": STATE}, headers=auth(token)
    )

    assert_error(response, 429, "verify_limit_reached")
    assert response.headers["Retry-After"]
    assert lichess.requests == []


def test_the_limits_are_per_user(
    client: TestClient, token: str, stored: MagicMock, counter: FakeCounter
) -> None:
    other = uuid4()
    counter.cells[f"rl:user:{other}:lichess-verify-start"] = (
        10,
        time.monotonic() + 3000,
    )

    assert client.post(START, headers=auth(token)).status_code == 200


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}
        self.expiries: dict[str, int] = {}

    def set(self, key: str, value: str, ex: int) -> None:
        self.values[key] = value.encode()
        self.expiries[key] = ex

    def getdel(self, key: str) -> bytes | None:
        return self.values.pop(key, None)


def test_the_redis_store_keeps_the_state_for_ten_minutes_and_gives_it_once() -> None:
    redis = FakeRedis()
    store = RedisVerifyStates(redis)  # type: ignore[arg-type]
    owner = uuid4()

    store.put(STATE, owner, VERIFIER)

    assert list(redis.expiries.values()) == [600]
    assert store.take(STATE) == (owner, VERIFIER)
    assert store.take(STATE) is None


def test_a_damaged_stored_value_is_no_state() -> None:
    redis = FakeRedis()
    redis.values["lichess-verify:" + STATE] = b"not-a-uuid:" + VERIFIER.encode()

    assert RedisVerifyStates(redis).take(STATE) is None  # type: ignore[arg-type]
