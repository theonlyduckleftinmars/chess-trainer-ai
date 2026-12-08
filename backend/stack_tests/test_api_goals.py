from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, select

from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call, count, wipe

pytestmark = pytest.mark.usefixtures("clean_limits")
PARALLEL = 8
GOAL = "/goals/chesscom/rapid"
SETTING = {"current_rating": 900, "goal_rating": 1100}


@pytest.fixture(autouse=True)
def clean_rows(
    admin_engine: Engine, person_a: Person, person_b: Person
) -> Iterator[None]:
    wipe(admin_engine, person_a.user_id, person_b.user_id)
    yield
    wipe(admin_engine, person_a.user_id, person_b.user_id)


def in_parallel(send: Callable[[int], Any]) -> list[Any]:
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        return list(pool.map(send, range(PARALLEL)))


def goals_of(api: ApiProcess, person: Person) -> list[dict[str, Any]]:
    listed: list[dict[str, Any]] = call(api, "GET", "/goals", person.token).json()[
        "data"
    ]
    return listed


def test_setting_a_goal_again_changes_it_and_leaves_one_row(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    first = call(api, "PUT", GOAL, person_a.token, json=SETTING)
    second = call(
        api,
        "PUT",
        GOAL,
        person_a.token,
        json={"current_rating": 950, "goal_rating": 1200},
    )

    assert first.status_code == second.status_code == 200
    assert second.json()["data"] == {
        "site": "chesscom",
        "time_class": "rapid",
        "current_rating": 950,
        "goal_rating": 1200,
    }
    assert goals_of(api, person_a) == [second.json()["data"]]
    assert count(admin_engine, "rating_goals", person_a.user_id) == 1


def test_a_site_and_time_class_each_have_their_own_goal_listed_in_order(
    api: ApiProcess, person_a: Person
) -> None:
    for path in (
        "/goals/lichess/blitz",
        "/goals/chesscom/rapid",
        "/goals/chesscom/blitz",
    ):
        assert call(api, "PUT", path, person_a.token, json=SETTING).status_code == 200

    assert [(g["site"], g["time_class"]) for g in goals_of(api, person_a)] == [
        ("chesscom", "blitz"),
        ("chesscom", "rapid"),
        ("lichess", "blitz"),
    ]


def test_user_b_cannot_read_change_or_remove_user_as_goal(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    call(api, "PUT", GOAL, person_a.token, json=SETTING)

    assert goals_of(api, person_b) == []
    removed = call(api, "DELETE", GOAL, person_b.token)
    assert removed.status_code == 404
    assert removed.json()["error"]["code"] == "not_found"
    own = call(
        api,
        "PUT",
        GOAL,
        person_b.token,
        json={"current_rating": 2000, "goal_rating": 2200},
    )
    assert own.status_code == 200
    assert goals_of(api, person_a) == [
        {"site": "chesscom", "time_class": "rapid", **SETTING}
    ]
    assert call(api, "DELETE", GOAL, person_b.token).status_code == 200
    assert len(goals_of(api, person_a)) == 1
    assert count(admin_engine, "rating_goals", person_b.user_id) == 0


def test_removing_a_goal_removes_only_that_one(
    api: ApiProcess, person_a: Person
) -> None:
    for path in (GOAL, "/goals/chesscom/blitz"):
        call(api, "PUT", path, person_a.token, json=SETTING)

    removed = call(api, "DELETE", GOAL, person_a.token)
    again = call(api, "DELETE", GOAL, person_a.token)

    assert removed.status_code == 200
    assert removed.json()["data"] is None
    assert again.status_code == 404
    assert [g["time_class"] for g in goals_of(api, person_a)] == ["blitz"]


def test_simultaneous_sets_of_one_goal_all_succeed_and_leave_one_row(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sent = in_parallel(
        lambda i: call(
            api,
            "PUT",
            GOAL,
            person_a.token,
            json={"current_rating": 1000 + i, "goal_rating": 1500},
        )
    )

    assert Counter(r.status_code for r in sent) == {200: PARALLEL}
    goals = table("rating_goals")
    with admin_engine.connect() as connection:
        ratings = (
            connection.execute(
                select(goals.c.current_rating).where(
                    goals.c.user_id == person_a.user_id
                )
            )
            .scalars()
            .all()
        )
    assert len(ratings) == 1
    assert ratings[0] in {1000 + i for i in range(PARALLEL)}


@pytest.mark.parametrize("rating", [100, 3500])
def test_the_rating_limits_are_accepted(
    api: ApiProcess, person_a: Person, rating: int
) -> None:
    body = {"current_rating": rating, "goal_rating": rating}

    assert call(api, "PUT", GOAL, person_a.token, json=body).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"current_rating": 900},
        {"current_rating": 99, "goal_rating": 1100},
        {"current_rating": 900, "goal_rating": 3501},
        {"current_rating": "900", "goal_rating": 1100},
        {"current_rating": 900.0, "goal_rating": 1100},
        {"current_rating": True, "goal_rating": 1100},
        {**SETTING, "id": str(uuid4())},
        {**SETTING, "user_id": str(uuid4())},
        [900, 1100],
        None,
    ],
)
def test_bad_input_is_a_422_and_nothing_is_written(
    api: ApiProcess, admin_engine: Engine, person_a: Person, body: Any
) -> None:
    response = call(api, "PUT", GOAL, person_a.token, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert count(admin_engine, "rating_goals", person_a.user_id) == 0


@pytest.mark.parametrize(
    "path", ["chess.com/rapid", "chesscom/hourly", "CHESSCOM/rapid", "chesscom/Rapid"]
)
def test_an_unknown_site_or_time_class_is_a_422(
    api: ApiProcess, person_a: Person, path: str
) -> None:
    put = call(api, "PUT", f"/goals/{path}", person_a.token, json=SETTING)
    delete = call(api, "DELETE", f"/goals/{path}", person_a.token)

    assert (put.status_code, delete.status_code) == (422, 422)


def test_without_a_valid_token_every_endpoint_is_a_401(api: ApiProcess) -> None:
    for token in (None, "not.a.token"):
        for method, path in (("GET", "/goals"), ("PUT", GOAL), ("DELETE", GOAL)):
            response = call(api, method, path, token, json=None)
            assert response.status_code == 401, (method, path)
