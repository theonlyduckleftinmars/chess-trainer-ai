import logging
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.sql.elements import ClauseElement

from app import live_session
from tests.support import (
    FakeCounter,
    JwksServer,
    Signer,
    build_app,
    jwks_server,
    settings_for,
    user_of,
)

CANARY_KEY = "canary-5d5d5"
EXPORT = ("GET", "/account/export")
DELETE = ("DELETE", "/account")
BOTH = [EXPORT, DELETE]
TABLES = {
    "chess_accounts",
    "account_ratings",
    "rating_goals",
    "games",
    "analyses",
    "explanations",
    "puzzle_progress",
    "board_vision_progress",
    "sync_jobs",
    "bot_games",
}
FILE_NAME = re.compile(
    r'^attachment; filename="chess-coach-export-\d{4}-\d{2}-\d{2}\.json"$'
)
STOP = threading.Event()


class RecordingDatabase:
    def __init__(self) -> None:
        self.users: list[UUID] = []
        self.session = MagicMock()

    @contextmanager
    def transaction(self, user_id: UUID) -> Iterator[MagicMock]:
        self.users.append(user_id)
        yield self.session

    def statements(self) -> list[ClauseElement]:
        return [call.args[0] for call in self.session.execute.call_args_list]


@pytest.fixture
def database(client: TestClient) -> RecordingDatabase:
    recording = RecordingDatabase()
    cast(FastAPI, client.app).state.database = recording
    return recording


@pytest.fixture(autouse=True)
def release_slow_servers() -> Iterator[None]:
    STOP.clear()
    yield
    STOP.set()


@contextmanager
def own_app(
    signer: Signer, counter: FakeCounter, **env: str
) -> Iterator[tuple[TestClient, str, JwksServer]]:
    with jwks_server(signer) as server:
        token = signer.token(server.url)
        app = build_app(settings_for(server.url, **env), counter)
        app.state.database = RecordingDatabase()
        with TestClient(app, raise_server_exceptions=False) as client:
            warm = client.get(
                "/test/whoami", headers={"Authorization": f"Bearer {token}"}
            )
            assert warm.status_code == 200
            yield client, token, server


def send(client: TestClient, request: tuple[str, str], token: str) -> Any:
    return client.request(
        request[0], request[1], headers={"Authorization": f"Bearer {token}"}
    )


def assert_refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def hang(handler: BaseHTTPRequestHandler) -> None:
    STOP.wait(5)


def junk(handler: BaseHTTPRequestHandler) -> None:
    handler.wfile.write(b"this is not http\r\n\r\n")


@pytest.mark.parametrize("request_", BOTH)
def test_a_live_session_reaches_the_database_as_that_user(
    client: TestClient,
    token: str,
    database: RecordingDatabase,
    request_: tuple[str, str],
) -> None:
    response = send(client, request_, token)

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert database.users == [user_of(token)]


@pytest.mark.parametrize("request_", BOTH)
@pytest.mark.parametrize("status", [400, 401, 403, 404, 302, 204])
def test_any_answer_but_200_from_the_auth_server_is_a_plain_401(
    client: TestClient,
    jwks: JwksServer,
    token: str,
    database: RecordingDatabase,
    request_: tuple[str, str],
    status: int,
) -> None:
    jwks.user_status = status

    response = send(client, request_, token)

    assert_refused(response, 401, "unauthorized")
    assert response.headers["www-authenticate"] == "Bearer"
    assert database.users == []


@pytest.mark.parametrize("request_", BOTH)
@pytest.mark.parametrize("status", [429, 500, 502, 503])
def test_a_429_or_a_server_error_from_the_auth_server_is_a_503_not_a_401(
    client: TestClient,
    jwks: JwksServer,
    token: str,
    database: RecordingDatabase,
    request_: tuple[str, str],
    status: int,
) -> None:
    jwks.user_status = status

    response = send(client, request_, token)

    assert_refused(response, 503, "service_unavailable")
    assert "www-authenticate" not in response.headers
    assert database.users == []


@pytest.mark.parametrize("request_", BOTH)
@pytest.mark.parametrize("script", [hang, junk])
def test_no_answer_from_the_auth_server_is_a_503(
    client: TestClient,
    jwks: JwksServer,
    token: str,
    database: RecordingDatabase,
    monkeypatch: pytest.MonkeyPatch,
    request_: tuple[str, str],
    script: Callable[[BaseHTTPRequestHandler], None],
) -> None:
    monkeypatch.setattr(live_session, "TOTAL_SECONDS", 0.3)
    jwks.user_script = script

    response = send(client, request_, token)

    assert_refused(response, 503, "service_unavailable")
    assert "www-authenticate" not in response.headers
    assert database.users == []


@pytest.mark.parametrize("request_", BOTH)
def test_an_auth_server_that_refuses_the_connection_is_a_503(
    signer: Signer, counter: FakeCounter, request_: tuple[str, str]
) -> None:
    with own_app(signer, counter) as (client, token, server):
        server.stop()

        response = send(client, request_, token)

    assert_refused(response, 503, "service_unavailable")


@pytest.mark.parametrize("request_", BOTH)
def test_without_a_valid_token_the_auth_server_is_never_asked(
    client: TestClient,
    jwks: JwksServer,
    signer: Signer,
    database: RecordingDatabase,
    request_: tuple[str, str],
) -> None:
    forged = Signer(signer.kid).token(jwks.url)

    assert_refused(send(client, request_, forged), 401, "unauthorized")
    assert_refused(client.request(request_[0], request_[1]), 401, "unauthorized")
    assert jwks.user_calls == []
    assert database.users == []


@pytest.mark.parametrize("request_", BOTH)
def test_the_auth_server_gets_the_callers_token_and_the_publishable_key(
    client: TestClient,
    jwks: JwksServer,
    token: str,
    database: RecordingDatabase,
    request_: tuple[str, str],
) -> None:
    send(client, request_, token)

    [call] = jwks.user_calls
    assert call["authorization"] == f"Bearer {token}"
    assert call["apikey"] == "not-a-real-key"


@pytest.mark.parametrize("request_", BOTH)
def test_both_count_against_the_write_limit_and_the_limit_comes_before_the_check(
    client: TestClient,
    jwks: JwksServer,
    counter: FakeCounter,
    token: str,
    request_: tuple[str, str],
) -> None:
    jwks.user_status = 401
    user = user_of(token)

    statuses = [send(client, request_, token).status_code for _ in range(11)]

    assert statuses == [401] * 10 + [429]
    assert len(jwks.user_calls) == 10
    assert f"rl:user:{user}:write" in counter.cells
    assert f"rl:user:{user}:read" not in counter.cells


def test_exporting_does_not_use_up_the_read_budget(
    client: TestClient, jwks: JwksServer, counter: FakeCounter, token: str
) -> None:
    jwks.user_status = 401
    for _ in range(11):
        send(client, EXPORT, token)

    reads = [
        client.get("/test/whoami", headers={"Authorization": f"Bearer {token}"})
        for _ in range(5)
    ]

    assert {r.status_code for r in reads} == {200}


@pytest.mark.parametrize("request_", BOTH)
def test_with_redis_down_both_are_refused_with_a_503_before_the_check(
    client: TestClient,
    jwks: JwksServer,
    counter: FakeCounter,
    token: str,
    request_: tuple[str, str],
) -> None:
    counter.failure = ConnectionResetError("down")
    counter.failing_prefix = "rl:user:"

    assert_refused(send(client, request_, token), 503, "service_unavailable")
    assert jwks.user_calls == []


def test_the_export_is_one_download_with_every_table_and_no_user_id_column(
    client: TestClient, token: str, database: RecordingDatabase
) -> None:
    response = send(client, EXPORT, token)

    body = response.json()
    assert set(body) == {"success", "data", "error", "meta"}
    assert set(body["data"]) == TABLES
    assert FILE_NAME.match(response.headers["content-disposition"])
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"] == "application/json"
    columns = {
        str(column)
        for statement in database.statements()
        for column in cast(Any, statement).selected_columns
    }
    assert "games.moves" in columns
    assert "analyses.evals" in columns
    assert {"account_ratings.rating", "account_ratings.updated_at"} <= columns
    assert not [name for name in columns if name.endswith(".user_id")]


def test_every_export_query_is_filtered_by_the_user(
    client: TestClient, token: str, database: RecordingDatabase
) -> None:
    send(client, EXPORT, token)

    statements = database.statements()
    assert len(statements) == len(TABLES)
    for statement in statements:
        assert user_of(token) in statement.compile().params.values()
        assert "user_id =" in str(statement)


def test_deleting_runs_the_deletion_function_once_and_nothing_else(
    client: TestClient, token: str, database: RecordingDatabase
) -> None:
    response = send(client, DELETE, token)

    assert response.status_code == 200
    assert response.json()["data"] is None
    [statement] = database.statements()
    assert str(statement) == "select private.delete_my_account()"


@pytest.mark.parametrize("request_", BOTH)
@pytest.mark.parametrize("outcome", ["live", 401, 500, "silent", "junk", "down"])
def test_neither_the_token_nor_the_key_nor_the_server_text_reaches_the_log(
    signer: Signer,
    counter: FakeCounter,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    request_: tuple[str, str],
    outcome: object,
) -> None:
    monkeypatch.setattr(live_session, "TOTAL_SECONDS", 0.3)
    with (
        caplog.at_level(logging.DEBUG),
        own_app(signer, counter, SUPABASE_PUBLISHABLE_KEY=CANARY_KEY) as (
            client,
            token,
            server,
        ),
    ):
        if isinstance(outcome, int):
            server.user_status = outcome
        elif outcome == "silent":
            server.user_script = hang
        elif outcome == "junk":
            server.user_script = junk
        elif outcome == "down":
            server.stop()

        send(client, request_, token)

    for secret in (token, CANARY_KEY):
        assert secret not in caplog.text
