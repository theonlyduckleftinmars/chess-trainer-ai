from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from tests.support import FakeCounter, user_of

CANARY = "canary-2b9d6"
GOAL = SimpleNamespace(
    site="lichess", time_class="rapid", current_rating=1200, goal_rating=1500
)
OK_BODY = {"current_rating": 1200, "goal_rating": 1500}
BAD_BODIES: list[Any] = [
    {},
    {"current_rating": 1200},
    {"goal_rating": 1500},
    {"current_rating": None, "goal_rating": 1500},
    {"current_rating": 1200, "goal_rating": None},
    {"current_rating": "1200", "goal_rating": 1500},
    {"current_rating": 1200, "goal_rating": CANARY},
    {"current_rating": 1200.0, "goal_rating": 1500},
    {"current_rating": 1200.5, "goal_rating": 1500},
    {"current_rating": True, "goal_rating": 1500},
    {"current_rating": [1200], "goal_rating": 1500},
    {"current_rating": 99, "goal_rating": 1500},
    {"current_rating": 0, "goal_rating": 1500},
    {"current_rating": -1200, "goal_rating": 1500},
    {"current_rating": 1200, "goal_rating": 3501},
    {"current_rating": 1200, "goal_rating": 10**30},
    {**OK_BODY, "id": CANARY},
    {**OK_BODY, "user_id": str(uuid4())},
    {**OK_BODY, "site": "lichess"},
    {**OK_BODY, "time_class": "rapid"},
    {**OK_BODY, CANARY: 1},
    [CANARY],
    CANARY,
    None,
    5,
]
BAD_PATHS = [
    "chess.com/rapid",
    "CHESSCOM/rapid",
    "chesscom/Rapid",
    "chesscom/daily",
    "chesscom/hourly",
    "chesscom/ultrabullet",
    f"{CANARY}/rapid",
    f"chesscom/{CANARY}",
]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def statements(session: MagicMock, method: str) -> list[Any]:
    return [call.args[0] for call in getattr(session, method).call_args_list]


def bound(statement: Any) -> dict[str, Any]:
    return dict(statement.compile().params)


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert CANARY not in response.text


def assert_untouched(session: MagicMock) -> None:
    session.execute.assert_not_called()
    session.scalar.assert_not_called()


def test_setting_a_goal_gives_back_the_goal_and_nothing_internal(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one.return_value = GOAL

    response = client.put("/goals/lichess/rapid", json=OK_BODY, headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] == {
        "site": "lichess",
        "time_class": "rapid",
        "current_rating": 1200,
        "goal_rating": 1500,
    }


@pytest.mark.parametrize("rating", [100, 3500])
def test_the_user_site_time_class_and_ratings_are_bound_from_the_request(
    client: TestClient, token: str, session: MagicMock, rating: int
) -> None:
    session.execute.return_value.one.return_value = GOAL

    response = client.put(
        "/goals/chesscom/blitz",
        json={"current_rating": rating, "goal_rating": rating},
        headers=auth(token),
    )

    assert response.status_code == 200
    [statement] = statements(session, "execute")
    assert bound(statement) == {
        "user_id": user_of(token),
        "site": "chesscom",
        "time_class": "blitz",
        "current_rating": rating,
        "goal_rating": rating,
    }


@pytest.mark.parametrize("body", BAD_BODIES)
def test_bad_input_is_a_422_that_never_reaches_the_database_or_repeats_itself(
    client: TestClient, token: str, session: MagicMock, body: Any
) -> None:
    response = client.put("/goals/lichess/rapid", json=body, headers=auth(token))

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


def test_a_body_that_is_not_json_is_a_422(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = client.put(
        "/goals/lichess/rapid",
        content=f"{{not json {CANARY}",
        headers={**auth(token), "content-type": "application/json"},
    )

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


def test_a_nan_rating_is_a_422(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = client.put(
        "/goals/lichess/rapid",
        content='{"current_rating": NaN, "goal_rating": 1500}',
        headers={**auth(token), "content-type": "application/json"},
    )

    assert_error(response, 422, "invalid_request")
    assert_untouched(session)


@pytest.mark.parametrize("path", BAD_PATHS)
def test_an_unknown_site_or_time_class_is_a_422_for_setting_and_removing(
    client: TestClient, token: str, session: MagicMock, path: str
) -> None:
    setting = client.put(f"/goals/{path}", json=OK_BODY, headers=auth(token))
    removing = client.delete(f"/goals/{path}", headers=auth(token))

    assert_error(setting, 422, "invalid_request")
    assert_error(removing, 422, "invalid_request")
    assert_untouched(session)


def test_a_missing_token_is_a_401_before_the_body_is_looked_at(
    client: TestClient, session: MagicMock
) -> None:
    assert client.put("/goals/lichess/rapid", json={}).status_code == 401
    assert client.put("/goals/nope/nope", json={}).status_code == 401
    assert client.delete("/goals/nope/nope").status_code == 401
    assert client.get("/goals").status_code == 401
    assert_untouched(session)


@pytest.mark.parametrize("kind", [IntegrityError, ProgrammingError, DBAPIError])
def test_a_deleted_users_token_cannot_set_a_goal(
    client: TestClient, token: str, session: MagicMock, kind: type[DBAPIError]
) -> None:
    session.execute.side_effect = kind("insert", None, Exception({"C": "23503"}))

    response = client.put("/goals/lichess/rapid", json=OK_BODY, headers=auth(token))

    assert_error(response, 401, "unauthorized")
    assert response.headers["www-authenticate"] == "Bearer"


def test_listing_gives_the_users_goals_filtered_by_the_user(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = [GOAL]

    response = client.get("/goals", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] == [
        {
            "site": "lichess",
            "time_class": "rapid",
            "current_rating": 1200,
            "goal_rating": 1500,
        }
    ]
    [statement] = statements(session, "execute")
    assert "rating_goals.user_id =" in str(statement)
    assert user_of(token) in bound(statement).values()


def test_removing_a_goal_deletes_that_users_row_for_that_site_and_time_class_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.first.return_value = (uuid4(),)

    response = client.delete("/goals/lichess/rapid", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] is None
    [statement] = statements(session, "execute")
    assert str(statement).startswith("DELETE FROM rating_goals")
    assert {user_of(token), "lichess", "rapid"} <= set(bound(statement).values())


def test_removing_a_goal_that_is_not_set_is_a_404(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.first.return_value = None

    response = client.delete("/goals/lichess/rapid", headers=auth(token))

    assert_error(response, 404, "not_found")


def test_reads_count_as_reads_and_writes_as_writes(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    user = user_of(token)
    session.execute.return_value.all.return_value = []
    client.get("/goals", headers=auth(token))
    assert f"rl:user:{user}:write" not in counter.cells

    session.execute.return_value.one.return_value = GOAL
    client.put("/goals/lichess/rapid", json=OK_BODY, headers=auth(token))
    session.execute.return_value.first.return_value = None
    client.delete("/goals/lichess/rapid", headers=auth(token))

    assert counter.cells[f"rl:user:{user}:write"][0] == 2
    assert counter.cells[f"rl:user:{user}:read"][0] == 1
