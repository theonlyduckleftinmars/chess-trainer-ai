from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from tests.support import FakeCounter, user_of

CANARY = "canary-7a41c"
LINKED = SimpleNamespace(
    site="lichess",
    username="bob",
    last_synced_at=None,
    auto_sync_until=None,
    verified_at=None,
)
JSON = {"content-type": "application/json"}
AUTO_SYNC = "/chess-accounts/lichess/auto-sync"
BAD_BODIES: list[Any] = [
    {},
    {"username": None},
    {"username": 5},
    {"username": True},
    {"username": [CANARY]},
    {"username": {CANARY: 1}},
    {"username": ""},
    {"username": "a"},
    {"username": "a" * 31},
    {"username": f" {CANARY}"},
    {"username": f"{CANARY} "},
    {"username": f"{CANARY}\n"},
    {"username": f"{CANARY} {CANARY}"},
    {"username": f"{CANARY}/../x"},
    {"username": f"{CANARY}%2f"},
    {"username": f"{CANARY}é"},
    {"username": "ｂｏｂ"},
    {"username": f"{CANARY}\x00"},
    {"username": "bob", "id": CANARY},
    {"username": "bob", "user_id": str(uuid4())},
    {"username": "bob", "site": "lichess"},
    {"username": "bob", "last_synced_at": "2024-01-01T00:00:00Z"},
    {"username": "bob", CANARY: 1},
    [CANARY],
    CANARY,
    None,
    5,
]
BAD_SWITCHES: list[Any] = [
    {},
    {"on": None},
    {"on": "true"},
    {"on": "false"},
    {"on": 1},
    {"on": 0},
    {"on": [True]},
    {"on": {CANARY: 1}},
    {"on": True, "user_id": str(uuid4())},
    {"on": True, "site": "chesscom"},
    {"on": True, "auto_sync_until": "2099-01-01T00:00:00Z"},
    {"on": True, CANARY: 1},
    [True],
    True,
    None,
    CANARY,
]
BAD_SITES = ["chess.com", "CHESSCOM", "Lichess", "chesscom ", "%20", CANARY]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def statements(session: MagicMock, method: str) -> list[Any]:
    return [call.args[0] for call in getattr(session, method).call_args_list]


def bound(statement: Any) -> list[Any]:
    return list(statement.compile().params.values())


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert CANARY not in response.text


def assert_untouched(session: MagicMock) -> None:
    session.execute.assert_not_called()
    session.scalar.assert_not_called()


def test_linking_gives_back_the_account_and_nothing_internal(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = LINKED

    response = client.put(
        "/chess-accounts/lichess", json={"username": "bob"}, headers=auth(token)
    )

    assert response.status_code == 200
    assert response.json()["data"] == {
        "site": "lichess",
        "username": "bob",
        "last_synced_at": None,
        "auto_sync_until": None,
        "verified_at": None,
    }


@pytest.mark.parametrize(
    "name", ["ab", "a" * 30, "Bob", "KNIGHT_K", "a-b_9", "--", "__", "99"]
)
def test_the_user_site_and_lowercased_name_are_bound_from_the_request(
    client: TestClient, token: str, session: MagicMock, name: str
) -> None:
    session.execute.return_value.one_or_none.return_value = LINKED

    response = client.put(
        "/chess-accounts/chesscom", json={"username": name}, headers=auth(token)
    )

    assert response.status_code == 200
    [statement] = statements(session, "execute")
    bound = statement.compile().params
    assert bound["user_id"] == user_of(token)
    assert bound["site"] == "chesscom"
    assert bound["username"] == name.lower()
    assert set(bound) == {"user_id", "site", "username"}


def test_a_different_username_for_the_same_site_is_a_409_with_its_own_code(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    response = client.put(
        "/chess-accounts/lichess", json={"username": "alice"}, headers=auth(token)
    )

    assert_error(response, 409, "different_username_linked")
    assert "alice" not in response.text


@pytest.mark.parametrize("body", BAD_BODIES)
def test_bad_input_is_a_422_that_never_reaches_the_database_or_repeats_itself(
    client: TestClient, token: str, session: MagicMock, body: Any
) -> None:
    response = client.put("/chess-accounts/lichess", json=body, headers=auth(token))

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


@pytest.mark.parametrize(
    "content", [f"{{not json {CANARY}", f'{{"username": "bob", "x": {CANARY}', ""]
)
def test_a_body_that_is_not_json_is_a_422(
    client: TestClient, token: str, session: MagicMock, content: str
) -> None:
    response = client.put(
        "/chess-accounts/lichess",
        content=content,
        headers={**auth(token), **JSON},
    )

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


def test_a_body_that_is_not_declared_as_json_is_a_422(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = client.put(
        "/chess-accounts/lichess",
        content='{"username": "bob"}',
        headers={**auth(token), "content-type": "text/plain"},
    )

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


@pytest.mark.parametrize("site", BAD_SITES)
def test_an_unknown_site_is_a_422_for_linking_and_unlinking(
    client: TestClient, token: str, session: MagicMock, site: str
) -> None:
    linking = client.put(
        f"/chess-accounts/{site}", json={"username": "bob"}, headers=auth(token)
    )
    unlinking = client.delete(f"/chess-accounts/{site}", headers=auth(token))

    assert_error(linking, 422, "invalid_request")
    assert_error(unlinking, 422, "invalid_request")
    assert_untouched(session)


def test_a_missing_token_is_a_401_before_the_body_is_looked_at(
    client: TestClient, session: MagicMock
) -> None:
    assert client.put("/chess-accounts/lichess", json={}).status_code == 401
    assert client.put("/chess-accounts/nope", json={}).status_code == 401
    assert client.delete("/chess-accounts/nope").status_code == 401
    assert client.put(AUTO_SYNC, json={"on": True}).status_code == 401
    assert client.get("/chess-accounts").status_code == 401
    assert_untouched(session)


@pytest.mark.parametrize("kind", [IntegrityError, ProgrammingError, DBAPIError])
def test_a_deleted_users_token_cannot_link_an_account(
    client: TestClient, token: str, session: MagicMock, kind: type[DBAPIError]
) -> None:
    session.execute.side_effect = kind("insert", None, Exception({"C": "23503"}))

    response = client.put(
        "/chess-accounts/lichess", json={"username": "bob"}, headers=auth(token)
    )

    assert_error(response, 401, "unauthorized")
    assert response.headers["www-authenticate"] == "Bearer"


def test_listing_gives_the_users_accounts_filtered_by_the_user(
    client: TestClient, token: str, session: MagicMock
) -> None:
    other = SimpleNamespace(
        site="chesscom",
        username="rob",
        last_synced_at=None,
        auto_sync_until=None,
        verified_at=None,
    )
    session.execute.return_value.all.return_value = [other, LINKED]

    response = client.get("/chess-accounts", headers=auth(token))

    assert response.status_code == 200
    assert [a["site"] for a in response.json()["data"]] == ["chesscom", "lichess"]
    [_, statement] = statements(session, "execute")
    assert "chess_accounts.user_id =" in str(statement)
    assert user_of(token) in bound(statement)


def test_listing_renews_only_this_users_accounts_that_are_on_with_under_23_days_left(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = []

    client.get("/chess-accounts", headers=auth(token))

    [renewal, listing] = statements(session, "execute")
    text = str(renewal)
    assert text.startswith("UPDATE chess_accounts SET auto_sync_until=(now() + ")
    assert "chess_accounts.user_id =" in text
    assert "chess_accounts.auto_sync_until > now()" in text
    assert "chess_accounts.auto_sync_until < now() + " in text
    assert user_of(token) in bound(renewal)
    assert sorted(b for b in bound(renewal) if isinstance(b, timedelta)) == [
        timedelta(days=23),
        timedelta(days=30),
    ]
    assert str(listing).startswith("SELECT")


def test_the_listing_shows_when_auto_sync_ends(
    client: TestClient, token: str, session: MagicMock
) -> None:
    on = SimpleNamespace(
        site="lichess",
        username="bob",
        last_synced_at=None,
        auto_sync_until=datetime(2026, 1, 9, tzinfo=UTC),
        verified_at=None,
    )
    session.execute.return_value.all.return_value = [on]

    response = client.get("/chess-accounts", headers=auth(token))

    [account] = response.json()["data"]
    assert account["auto_sync_until"] == "2026-01-09T00:00:00Z"


def test_listing_with_nothing_linked_is_an_empty_list(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = []

    response = client.get("/chess-accounts", headers=auth(token))

    assert response.json()["data"] == []


def test_unlinking_deletes_that_users_row_for_that_site_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [uuid4(), None]

    response = client.delete("/chess-accounts/lichess", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] is None
    [found, syncing] = statements(session, "scalar")
    [delete] = statements(session, "execute")
    assert str(delete).startswith("DELETE FROM chess_accounts")
    for query in (found, syncing, delete):
        assert user_of(token) in bound(query)
        assert "lichess" in bound(query)


def test_unlinking_locks_the_account_row_before_it_looks_for_a_sync(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [uuid4(), None]

    client.delete("/chess-accounts/lichess", headers=auth(token))

    [found, syncing] = statements(session, "scalar")
    assert str(found).endswith("FOR UPDATE")
    assert "FOR UPDATE" not in str(syncing)


def test_unlinking_an_account_that_is_not_linked_is_a_404(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [None]

    response = client.delete("/chess-accounts/lichess", headers=auth(token))

    assert_error(response, 404, "not_found")
    session.execute.assert_not_called()


def test_unlinking_during_a_sync_is_a_409_with_its_own_code_and_deletes_nothing(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [uuid4(), uuid4()]

    response = client.delete("/chess-accounts/lichess", headers=auth(token))

    assert_error(response, 409, "sync_in_progress")
    session.execute.assert_not_called()


def test_only_a_sync_that_changed_in_the_last_15_minutes_blocks_unlinking(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.scalar.side_effect = [uuid4(), None]

    client.delete("/chess-accounts/lichess", headers=auth(token))

    syncing = statements(session, "scalar")[1]
    text = str(syncing)
    assert "sync_jobs.status IN" in text
    assert "sync_jobs.updated_at > now() -" in text
    assert ["queued", "running"] in bound(syncing)
    assert timedelta(minutes=15) in bound(syncing)


def test_reads_count_as_reads_and_writes_as_writes(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    user = user_of(token)
    session.execute.return_value.all.return_value = []
    client.get("/chess-accounts", headers=auth(token))
    assert f"rl:user:{user}:write" not in counter.cells

    session.execute.return_value.one_or_none.return_value = LINKED
    client.put("/chess-accounts/lichess", json={"username": "bob"}, headers=auth(token))
    session.scalar.side_effect = [None]
    client.delete("/chess-accounts/lichess", headers=auth(token))

    assert counter.cells[f"rl:user:{user}:write"][0] == 2
    assert counter.cells[f"rl:user:{user}:read"][0] == 1


def test_switching_auto_sync_on_sets_30_days_from_now_for_that_users_site_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    until = datetime(2026, 1, 9, tzinfo=UTC)
    session.execute.return_value.one_or_none.return_value = SimpleNamespace(
        site="lichess",
        username="bob",
        last_synced_at=None,
        auto_sync_until=until,
        verified_at=None,
    )

    response = client.put(AUTO_SYNC, json={"on": True}, headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] == {
        "site": "lichess",
        "username": "bob",
        "last_synced_at": None,
        "auto_sync_until": "2026-01-09T00:00:00Z",
        "verified_at": None,
    }
    [statement] = statements(session, "execute")
    assert str(statement).startswith(
        "UPDATE chess_accounts SET auto_sync_until=(now() + "
    )
    assert "chess_accounts.user_id =" in str(statement)
    assert "chess_accounts.site =" in str(statement)
    assert sorted(map(str, bound(statement))) == sorted(
        map(str, [user_of(token), "lichess", timedelta(days=30)])
    )


def test_switching_auto_sync_off_clears_it(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = LINKED

    response = client.put(AUTO_SYNC, json={"on": False}, headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"]["auto_sync_until"] is None
    [statement] = statements(session, "execute")
    assert str(statement).startswith("UPDATE chess_accounts SET auto_sync_until=")
    assert "now()" not in str(statement).split(" WHERE ")[0]
    assert timedelta(days=30) not in bound(statement)
    assert None in bound(statement)


def test_switching_auto_sync_for_a_site_that_is_not_linked_is_a_404(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    response = client.put(AUTO_SYNC, json={"on": True}, headers=auth(token))

    assert_error(response, 404, "not_found")


@pytest.mark.parametrize("body", BAD_SWITCHES)
def test_a_bad_auto_sync_body_is_a_422_that_never_reaches_the_database(
    client: TestClient, token: str, session: MagicMock, body: Any
) -> None:
    response = client.put(AUTO_SYNC, json=body, headers=auth(token))

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


@pytest.mark.parametrize("site", BAD_SITES)
def test_auto_sync_for_an_unknown_site_is_a_422(
    client: TestClient, token: str, session: MagicMock, site: str
) -> None:
    response = client.put(
        f"/chess-accounts/{site}/auto-sync", json={"on": True}, headers=auth(token)
    )

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


def test_switching_auto_sync_counts_as_a_write(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.return_value.one_or_none.return_value = LINKED

    client.put(AUTO_SYNC, json={"on": True}, headers=auth(token))

    user = user_of(token)
    assert counter.cells[f"rl:user:{user}:write"][0] == 1
    assert f"rl:user:{user}:read" not in counter.cells


def test_the_listing_counts_as_a_read_even_though_it_may_renew(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.return_value.all.return_value = []

    client.get("/chess-accounts", headers=auth(token))

    user = user_of(token)
    assert counter.cells[f"rl:user:{user}:read"][0] == 1
    assert f"rl:user:{user}:write" not in counter.cells
