import contextlib
import logging
import time
from itertools import cycle
from typing import Any, cast
from unittest.mock import MagicMock, call
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError, InternalError, OperationalError, ProgrammingError

from app.db import DEADLOCK, DEADLOCK_RETRIES, retry_deadlocks
from app.envelope import ApiError
from app.logs import sqlstate
from tests.support import FakeCounter, FakeDatabase, JwksServer, user_of

TRIES = DEADLOCK_RETRIES + 1
KINDS = [DBAPIError, OperationalError, ProgrammingError, InternalError]
DELETE_ACCOUNT = "/account"
UNLINK = "/chess-accounts/lichess"


def failure(code: str | None, kind: type[DBAPIError] = DBAPIError) -> DBAPIError:
    fields = {} if code is None else {"C": code}
    return kind("select 1", None, Exception(fields))


def retry_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        f"{r.levelname} {r.getMessage()}"
        for r in caplog.records
        if r.name == "app.problems"
    ]


def opened(client: TestClient) -> list[Any]:
    database = cast(FakeDatabase, cast(FastAPI, client.app).state.database)
    return database.opened_for


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_work_that_succeeds_runs_once_in_one_transaction() -> None:
    database = FakeDatabase(MagicMock())
    work = MagicMock(return_value="done")

    assert retry_deadlocks(cast(Any, database), uuid4(), work) == "done"

    assert work.call_count == 1
    assert len(database.opened_for) == 1


@pytest.mark.parametrize("kind", KINDS)
def test_a_deadlock_is_retried_in_a_new_transaction_with_the_same_user(
    kind: type[DBAPIError],
) -> None:
    session = MagicMock()
    database = FakeDatabase(session)
    user_id = uuid4()
    work = MagicMock(side_effect=[failure(DEADLOCK, kind), "done"])

    assert retry_deadlocks(cast(Any, database), user_id, work) == "done"

    assert database.opened_for == [user_id, user_id]
    assert work.call_args_list == [call(session), call(session)]


def test_a_deadlock_that_keeps_coming_is_raised_after_a_fixed_number_of_tries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "sleep", MagicMock(side_effect=AssertionError("slept")))
    database = FakeDatabase(MagicMock())
    work = MagicMock(side_effect=failure(DEADLOCK))

    with pytest.raises(DBAPIError) as caught:
        retry_deadlocks(cast(Any, database), uuid4(), work)

    assert sqlstate(caught.value) == DEADLOCK
    assert work.call_count == TRIES == len(database.opened_for)


def test_each_retry_leaves_one_warning_with_only_the_sqlstate_and_the_try_number(
    caplog: pytest.LogCaptureFixture,
) -> None:
    leaky = DBAPIError(
        "select canary-5b7e",
        {"x": "canary-5b7e"},
        Exception({"C": DEADLOCK, "M": "canary-5b7e"}),
    )
    database = FakeDatabase(MagicMock())
    work = MagicMock(side_effect=leaky)

    with caplog.at_level(logging.INFO), pytest.raises(DBAPIError):
        retry_deadlocks(cast(Any, database), uuid4(), work)

    assert retry_lines(caplog) == [
        f"WARNING deadlock retried sqlstate={DEADLOCK} try={n}"
        for n in range(1, DEADLOCK_RETRIES + 1)
    ]


@pytest.mark.parametrize("code", [None, "40001", "23503"])
def test_work_that_is_not_retried_leaves_no_retry_warning(
    caplog: pytest.LogCaptureFixture, code: str | None
) -> None:
    database = FakeDatabase(MagicMock())
    work = MagicMock(side_effect=[failure(code)] if code else ["done"])

    with caplog.at_level(logging.INFO), contextlib.suppress(DBAPIError):
        retry_deadlocks(cast(Any, database), uuid4(), work)

    assert retry_lines(caplog) == []


@pytest.mark.parametrize("code", ["40001", "23503", "57014", "55P03", "XX000", None])
def test_any_other_database_error_is_raised_at_once(code: str | None) -> None:
    database = FakeDatabase(MagicMock())
    work = MagicMock(side_effect=failure(code))

    with pytest.raises(DBAPIError):
        retry_deadlocks(cast(Any, database), uuid4(), work)

    assert work.call_count == 1
    assert len(database.opened_for) == 1


def test_an_answer_for_the_caller_is_raised_at_once_and_not_retried() -> None:
    database = FakeDatabase(MagicMock())
    work = MagicMock(side_effect=ApiError(409))

    with pytest.raises(ApiError):
        retry_deadlocks(cast(Any, database), uuid4(), work)

    assert work.call_count == 1


def test_a_deadlock_when_deleting_the_account_is_retried_and_the_user_never_sees_it(
    client: TestClient,
    jwks: JwksServer,
    counter: FakeCounter,
    token: str,
    session: MagicMock,
) -> None:
    session.execute.side_effect = [failure(DEADLOCK), MagicMock()]

    response = client.delete(DELETE_ACCOUNT, headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] is None
    assert opened(client) == [user_of(token)] * 2
    assert len(jwks.user_calls) == 1
    assert counter.cells[f"rl:user:{user_of(token)}:write"][0] == 1


def test_deleting_the_account_gives_up_with_a_plain_500_and_checks_the_session_once(
    client: TestClient,
    jwks: JwksServer,
    counter: FakeCounter,
    token: str,
    session: MagicMock,
) -> None:
    session.execute.side_effect = failure(DEADLOCK)

    response = client.delete(DELETE_ACCOUNT, headers=auth(token))

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert DEADLOCK not in response.text
    assert len(opened(client)) == TRIES
    assert len(jwks.user_calls) == 1
    assert counter.cells[f"rl:user:{user_of(token)}:write"][0] == 1


def test_a_deadlock_when_unlinking_is_retried_from_the_first_statement(
    client: TestClient, counter: FakeCounter, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [uuid4(), None, uuid4(), None]
    session.execute.side_effect = [failure(DEADLOCK), MagicMock()]

    response = client.delete(UNLINK, headers=auth(token))

    assert response.status_code == 200
    assert session.scalar.call_count == 4
    assert opened(client) == [user_of(token)] * 2
    assert counter.cells[f"rl:user:{user_of(token)}:write"][0] == 1


def test_unlinking_gives_up_with_a_plain_500(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = cycle([uuid4(), None])
    session.execute.side_effect = failure(DEADLOCK)

    response = client.delete(UNLINK, headers=auth(token))

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert len(opened(client)) == TRIES


def test_an_answer_when_unlinking_is_not_retried(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [uuid4(), uuid4()]

    response = client.delete(UNLINK, headers=auth(token))

    assert response.status_code == 409
    assert len(opened(client)) == 1
