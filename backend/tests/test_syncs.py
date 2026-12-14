import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.envelope import ApiError
from app.syncs import SYNCS_KEPT, begin_sync
from tests.support import FakeCounter, FakeDatabase, FakeQueue, user_of

CANARY = "canary-8c14d"
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
SYNC_ID = uuid4()
ROW = SimpleNamespace(
    id=SYNC_ID,
    site="lichess",
    status="queued",
    imported_count=0,
    skipped_count=0,
    error_code=None,
    created_at=NOW,
    updated_at=NOW,
)
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
BAD_BODIES: list[Any] = [
    {},
    {"site": None},
    {"site": 5},
    {"site": True},
    {"site": [CANARY]},
    {"site": "chess.com"},
    {"site": "CHESSCOM"},
    {"site": "lichess "},
    {"site": CANARY},
    {"site": "lichess", "id": CANARY},
    {"site": "lichess", "user_id": str(uuid4())},
    {"site": "lichess", "status": "done"},
    {"site": "lichess", "username": "bob"},
    {"site": "lichess", CANARY: 1},
    [CANARY],
    CANARY,
    None,
    5,
]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> dict[str, Any]:
    return dict(statement.compile(dialect=DIALECT).params)


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert CANARY not in response.text


@pytest.fixture
def events() -> list[str]:
    return []


@pytest.fixture
def queue(client: TestClient, events: list[str]) -> FakeQueue:
    fake = cast(FastAPI, client.app).state.sync_queue
    assert isinstance(fake, FakeQueue)
    fake.events = events
    return fake


@pytest.fixture
def database(client: TestClient, session: MagicMock, events: list[str]) -> FakeDatabase:
    fake = FakeDatabase(session, events)
    cast(FastAPI, client.app).state.database = fake
    return fake


def starts_cleanly(session: MagicMock, linked: object = "account") -> MagicMock:
    inserted = MagicMock()
    inserted.one_or_none.return_value = ROW
    session.execute.side_effect = [MagicMock(), inserted, MagicMock()]
    session.scalar.return_value = linked
    return inserted


def post(client: TestClient, token: str, body: Any = None) -> Any:
    return client.post(
        "/syncs",
        json={"site": "lichess"} if body is None else body,
        headers=auth(token),
    )


def test_a_sync_is_saved_then_queued_and_answered_with_202(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
    events: list[str],
) -> None:
    starts_cleanly(session)

    response = post(client, token)

    assert response.status_code == 202
    assert response.json()["success"] is True
    assert response.json()["data"] == {
        "id": str(SYNC_ID),
        "site": "lichess",
        "status": "queued",
        "imported_count": 0,
        "skipped_count": 0,
        "error_code": None,
        "created_at": "2026-12-08T12:00:00Z",
        "updated_at": "2026-12-08T12:00:00Z",
    }
    assert queue.queued == [(SYNC_ID, user_of(token))]
    assert events == ["open", "close", "enqueue"]
    assert database.opened_for == [user_of(token)]


def test_the_row_is_for_this_user_and_site_and_queued_and_never_from_the_client(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token, {"site": "chesscom"})

    insert = session.execute.call_args_list[1].args[0]
    text = sql(insert)
    assert text.startswith("INSERT INTO sync_jobs")
    assert text.count("ON CONFLICT DO NOTHING") == 1
    bound = params(insert)
    assert bound["user_id"] == user_of(token)
    assert bound["site"] == "chesscom"
    assert bound["status"] == "queued"
    assert set(bound) == {"user_id", "site", "status"}
    linked = session.scalar.call_args.args[0]
    assert {user_of(token), "chesscom"} <= set(params(linked).values())


def test_an_unverified_lichess_account_is_a_409_and_nothing_is_inserted_or_queued(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    queue: FakeQueue,
) -> None:
    starts_cleanly(session, linked=False)

    response = post(client, token)

    assert_error(response, 409, "account_not_verified")
    assert queue.queued == []
    assert session.execute.call_count == 1


def test_an_unverified_chesscom_account_still_syncs(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    queue: FakeQueue,
) -> None:
    starts_cleanly(session, linked=False)

    response = post(client, token, {"site": "chesscom"})

    assert response.status_code == 202
    assert len(queue.queued) == 1


@pytest.mark.parametrize("scheduled", [False, True])
def test_a_scheduled_begin_of_an_unverified_lichess_account_is_refused(
    session: MagicMock, scheduled: bool
) -> None:
    starts_cleanly(session, linked=False)
    queue = FakeQueue()

    with pytest.raises(ApiError) as refused:
        begin_sync(FakeDatabase(session), queue, uuid4(), "lichess", scheduled)  # type: ignore[arg-type]

    assert refused.value.code == "account_not_verified"
    assert queue.queued == []


def test_a_dead_row_is_marked_failed_before_a_new_sync_starts(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token)

    dead = session.execute.call_args_list[0].args[0]
    text = sql(dead)
    assert text.startswith("UPDATE sync_jobs SET status=")
    assert "sync_jobs.updated_at < now() - %(now_1)s" in text
    assert "sync_jobs.status IN (" in text
    bound = params(dead)
    assert bound["status"] == "failed"
    assert bound["error_code"] == "sync_timed_out"
    assert bound["user_id_1"] == user_of(token)
    assert sorted(bound["status_1"]) == ["queued", "running"]
    assert bound["now_1"].total_seconds() == 15 * 60


def test_old_rows_of_this_user_beyond_the_newest_five_are_deleted_last(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token)

    prune = session.execute.call_args_list[2].args[0]
    text = sql(prune)
    assert text.startswith("DELETE FROM sync_jobs WHERE sync_jobs.user_id =")
    assert "sync_jobs.id NOT IN (SELECT sync_jobs.id FROM sync_jobs" in text
    assert "ORDER BY sync_jobs.created_at DESC, sync_jobs.id DESC" in text
    assert "LIMIT %(param_1)s" in text
    bound = params(prune)
    assert bound["user_id_1"] == user_of(token)
    assert bound["user_id_2"] == user_of(token)
    assert bound["param_1"] == SYNCS_KEPT == 5
    assert [call[0] for call in session.method_calls][-1] == "execute"


def test_nothing_is_deleted_when_the_sync_is_refused(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
) -> None:
    inserted = starts_cleanly(session)
    inserted.one_or_none.return_value = None

    post(client, token)

    assert session.execute.call_count == 2


def test_a_running_sync_is_a_409_and_nothing_is_queued(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
) -> None:
    inserted = starts_cleanly(session)
    inserted.one_or_none.return_value = None

    response = post(client, token)

    assert_error(response, 409, "sync_already_running")
    assert queue.queued == []


def test_the_account_row_is_locked_after_the_insert_with_a_key_share_lock(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token)

    assert [call[0] for call in session.method_calls] == [
        "execute",
        "scalar",
        "execute",
        "scalar",
        "execute",
    ]
    checked, locked = session.scalar.call_args_list
    assert "FOR" not in sql(checked.args[0])
    assert sql(locked.args[0]).endswith("FOR KEY SHARE")
    assert {user_of(token), "lichess"} <= set(params(locked.args[0]).values())


def test_an_account_unlinked_while_the_sync_starts_is_a_409_and_nothing_is_queued(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session)
    session.scalar.side_effect = ["account", None]

    response = post(client, token)

    assert_error(response, 409, "account_not_linked")
    assert queue.queued == []


def test_a_site_with_no_linked_account_is_a_409_and_nothing_is_inserted(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session, linked=None)

    response = post(client, token)

    assert_error(response, 409, "account_not_linked")
    assert queue.queued == []
    assert session.execute.call_count == 1


@pytest.mark.parametrize("body", BAD_BODIES)
def test_bad_input_is_a_422_that_touches_neither_the_limit_nor_the_database(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    queue: FakeQueue,
    database: FakeDatabase,
    body: Any,
) -> None:
    response = client.post("/syncs", json=body, headers=auth(token))

    assert_error(response, 422, "invalid_request")
    session.execute.assert_not_called()
    assert queue.queued == []
    assert not [key for key in counter.calls if key.endswith(":sync")]


def test_the_sixth_sync_in_an_hour_is_a_429_with_its_own_code_and_a_wait(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    queue: FakeQueue,
    database: FakeDatabase,
) -> None:
    sync_key = f"rl:user:{user_of(token)}:sync"
    results = []
    for _ in range(6):
        starts_cleanly(session)
        results.append(post(client, token))

    assert [r.status_code for r in results] == [202] * 5 + [429]
    assert_error(results[5], 429, "sync_limit_reached")
    assert 0 < int(results[5].headers["retry-after"]) <= 3600
    assert len(queue.queued) == 5
    assert counter.cells[sync_key][0] == 6
    assert session.execute.call_count == 15


def test_the_limit_is_counted_per_user_in_an_hour_window(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session)

    post(client, token)

    key = f"rl:user:{user_of(token)}:sync"
    remaining = counter.cells[key][1] - counter.now()
    assert 3590 < remaining <= 3600


def test_when_the_limiter_is_down_starting_a_sync_is_a_503_and_touches_nothing(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    queue: FakeQueue,
    database: FakeDatabase,
) -> None:
    counter.failure = ConnectionError("redis is down")
    counter.failing_prefix = f"rl:user:{user_of(token)}:sync"

    response = post(client, token)

    assert_error(response, 503, "service_unavailable")
    session.execute.assert_not_called()
    assert queue.queued == []


def test_when_queueing_fails_the_row_is_marked_failed_and_the_answer_is_a_503(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
    events: list[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    inserted = MagicMock()
    inserted.one_or_none.return_value = ROW
    session.execute.side_effect = [MagicMock(), inserted, MagicMock(), MagicMock()]
    queue.failure = ConnectionError(f"redis://{CANARY}@example.com is down")

    with caplog.at_level(logging.DEBUG):
        response = post(client, token)

    assert_error(response, 503, "service_unavailable")
    assert events == ["open", "close", "enqueue", "open", "close"]
    mark = session.execute.call_args_list[3].args[0]
    assert sql(mark).startswith("UPDATE sync_jobs SET status=")
    bound = params(mark)
    assert bound["status"] == "failed"
    assert bound["error_code"] == "queue_unavailable"
    assert bound["id_1"] == SYNC_ID
    assert bound["user_id_1"] == user_of(token)
    assert CANARY not in caplog.text
    assert "ConnectionError" in caplog.text


@pytest.mark.parametrize("kind", [IntegrityError, ProgrammingError, DBAPIError])
def test_a_deleted_users_token_cannot_start_a_sync(
    client: TestClient,
    token: str,
    session: MagicMock,
    queue: FakeQueue,
    database: FakeDatabase,
    kind: type[DBAPIError],
) -> None:
    starts_cleanly(session)
    session.execute.side_effect = [
        MagicMock(),
        kind("insert", None, Exception({"C": "23503"})),
    ]

    response = post(client, token)

    assert_error(response, 401, "unauthorized")
    assert queue.queued == []


def test_a_missing_or_bad_token_is_a_401_before_anything_else(
    client: TestClient,
    session: MagicMock,
    counter: FakeCounter,
    database: FakeDatabase,
) -> None:
    assert client.post("/syncs", json={"site": "lichess"}).status_code == 401
    assert client.post("/syncs", json={}).status_code == 401
    assert client.get("/syncs/latest").status_code == 401
    assert client.get(f"/syncs/{uuid4()}").status_code == 401
    session.execute.assert_not_called()
    assert not [key for key in counter.calls if key.endswith(":sync")]


def test_starting_a_sync_counts_as_a_write(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session)

    post(client, token)

    assert f"rl:user:{user_of(token)}:write" in counter.calls
    assert f"rl:user:{user_of(token)}:sync" in counter.calls


def test_the_latest_sync_is_the_users_newest_with_dead_rows_shown_as_failed(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = ROW

    response = client.get("/syncs/latest", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"]["id"] == str(SYNC_ID)
    statement = session.execute.call_args.args[0]
    text = sql(statement)
    assert "CASE WHEN" in text
    assert "ORDER BY sync_jobs.created_at DESC, sync_jobs.id DESC" in text
    assert "LIMIT" in text
    bound = params(statement)
    assert bound["user_id_1"] == user_of(token)
    assert "sync_timed_out" in bound.values()
    assert "failed" in bound.values()


def test_with_no_sync_yet_the_latest_is_null(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    response = client.get("/syncs/latest", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["data"] is None


def test_one_sync_is_looked_up_by_id_and_user(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = ROW

    response = client.get(f"/syncs/{SYNC_ID}", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "queued"
    bound = params(session.execute.call_args.args[0])
    assert bound["id_1"] == SYNC_ID
    assert bound["user_id_1"] == user_of(token)


def test_another_users_sync_or_a_missing_one_is_a_404(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    response = client.get(f"/syncs/{uuid4()}", headers=auth(token))

    assert_error(response, 404, "not_found")


@pytest.mark.parametrize("sync_id", ["x", "latest2", "1234", CANARY, "../latest"])
def test_an_id_that_is_not_a_uuid_is_a_422(
    client: TestClient, token: str, session: MagicMock, sync_id: str
) -> None:
    response = client.get(f"/syncs/{sync_id}", headers=auth(token))

    assert response.status_code in (404, 422)
    assert CANARY not in response.text
    session.execute.assert_not_called()


def test_a_sync_answer_carries_no_user_or_internal_field(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = ROW

    data = client.get(f"/syncs/{SYNC_ID}", headers=auth(token)).json()["data"]

    assert set(data) == {
        "id",
        "site",
        "status",
        "imported_count",
        "skipped_count",
        "error_code",
        "created_at",
        "updated_at",
    }
    assert UUID(data["id"]) == SYNC_ID


CONSENT = "chess_accounts.auto_sync_until > now()"


def begin(session: MagicMock, scheduled: bool) -> FakeQueue:
    queue = FakeQueue()
    begin_sync(FakeDatabase(session), queue, uuid4(), "lichess", scheduled)  # type: ignore[arg-type]
    return queue


def test_a_scheduled_begin_checks_consent_both_before_and_after_the_row_is_inserted(
    session: MagicMock,
) -> None:
    starts_cleanly(session)

    queue = begin(session, scheduled=True)

    reads = [sql(call.args[0]) for call in session.scalar.call_args_list]
    assert len(reads) == 2
    assert all(CONSENT in read for read in reads)
    assert reads[1].endswith("FOR KEY SHARE")
    assert len(queue.queued) == 1


def test_a_manual_begin_does_not_look_at_auto_sync(session: MagicMock) -> None:
    starts_cleanly(session)

    begin(session, scheduled=False)

    reads = [sql(call.args[0]) for call in session.scalar.call_args_list]
    assert len(reads) == 2
    assert not any("auto_sync_until" in read for read in reads)


def test_a_scheduled_begin_for_a_switched_off_account_inserts_and_queues_nothing(
    session: MagicMock,
) -> None:
    starts_cleanly(session, linked=None)
    queue = FakeQueue()

    with pytest.raises(ApiError) as refused:
        begin_sync(FakeDatabase(session), queue, uuid4(), "lichess", True)  # type: ignore[arg-type]

    assert refused.value.code == "account_not_linked"
    assert session.execute.call_count == 1
    assert queue.queued == []
