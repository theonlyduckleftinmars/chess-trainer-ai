from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, insert, select

from stack_tests.api import ApiProcess
from stack_tests.data import table, valid_values
from stack_tests.people import Person, call, count, wipe
from stack_tests.sync_helpers import link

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
        "rating_synced_at": None,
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
        {"site": "chesscom", "time_class": "rapid", **SETTING, "rating_synced_at": None}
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


SYNCED = {"current_rating": 900, "goal_rating": 1100}
RATING = 1234


def sync_a_rating(
    api: ApiProcess,
    admin_engine: Engine,
    person: Person,
    site: str = "chesscom",
    time_class: str = "rapid",
    rating: int = RATING,
) -> None:
    if not count(admin_engine, "chess_accounts", person.user_id):
        link(api, person, site, f"synced_{site}")
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("account_ratings")).values(
                **valid_values(
                    "account_ratings",
                    person.user_id,
                    site=site,
                    time_class=time_class,
                    rating=rating,
                )
            )
        )


def test_a_goal_without_a_synced_rating_keeps_the_one_sent_and_says_it_was_never_synced(
    api: ApiProcess, person_a: Person
) -> None:
    put = call(api, "PUT", GOAL, person_a.token, json=SYNCED)

    assert put.json()["data"] == {
        "site": "chesscom",
        "time_class": "rapid",
        **SYNCED,
        "rating_synced_at": None,
    }
    assert goals_of(api, person_a) == [put.json()["data"]]


def test_a_synced_rating_is_stored_instead_of_the_one_sent_and_the_answer_says_so(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sync_a_rating(api, admin_engine, person_a)

    put = call(api, "PUT", GOAL, person_a.token, json=SYNCED)

    stored = put.json()["data"]
    assert put.status_code == 200
    assert (stored["current_rating"], stored["goal_rating"]) == (RATING, 1100)
    assert stored["rating_synced_at"] is not None
    assert goals_of(api, person_a) == [stored]
    goals = table("rating_goals")
    with admin_engine.connect() as connection:
        row = connection.execute(
            select(goals.c.current_rating).where(goals.c.user_id == person_a.user_id)
        ).scalar_one()
    assert row == RATING


def test_setting_the_goal_again_still_takes_the_synced_rating_and_a_newer_one_wins(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sync_a_rating(api, admin_engine, person_a)
    call(api, "PUT", GOAL, person_a.token, json=SYNCED)
    ratings = table("account_ratings")
    with admin_engine.begin() as connection:
        connection.execute(
            ratings.update()
            .where(ratings.c.user_id == person_a.user_id)
            .values(rating=1300)
        )

    again = call(
        api,
        "PUT",
        GOAL,
        person_a.token,
        json={"current_rating": 1000, "goal_rating": 1500},
    )

    assert again.json()["data"]["current_rating"] == 1300
    assert [g["current_rating"] for g in goals_of(api, person_a)] == [1300]


@pytest.mark.parametrize(("synced", "goal"), [(1500, 1500), (1700, 1500), (3500, 100)])
def test_a_synced_rating_at_or_above_the_goal_is_stored_with_the_goal_as_sent(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    synced: int,
    goal: int,
) -> None:
    sync_a_rating(api, admin_engine, person_a, rating=synced)

    put = call(
        api,
        "PUT",
        GOAL,
        person_a.token,
        json={"current_rating": 900, "goal_rating": goal},
    )

    assert put.status_code == 200
    assert (
        put.json()["data"]["current_rating"],
        put.json()["data"]["goal_rating"],
    ) == (
        synced,
        goal,
    )
    assert goals_of(api, person_a)[0]["current_rating"] == synced


def test_only_the_goal_of_the_synced_site_and_time_control_takes_the_synced_rating(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sync_a_rating(api, admin_engine, person_a)

    others = [
        call(api, "PUT", path, person_a.token, json=SYNCED).json()["data"]
        for path in ("/goals/chesscom/blitz", "/goals/lichess/rapid")
    ]

    assert [g["current_rating"] for g in others] == [900, 900]
    assert [g["rating_synced_at"] for g in others] == [None, None]


def test_the_listing_says_when_each_rating_was_synced(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sync_a_rating(api, admin_engine, person_a)
    for path in (GOAL, "/goals/chesscom/blitz"):
        call(api, "PUT", path, person_a.token, json=SYNCED)

    listed = {g["time_class"]: g for g in goals_of(api, person_a)}

    assert listed["rapid"]["rating_synced_at"] is not None
    assert listed["rapid"]["current_rating"] == RATING
    assert listed["blitz"]["rating_synced_at"] is None
    assert listed["blitz"]["current_rating"] == 900


def test_user_bs_synced_rating_is_never_used_for_user_a(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    sync_a_rating(api, admin_engine, person_b, rating=2222)

    put = call(api, "PUT", GOAL, person_a.token, json=SYNCED)
    theirs = call(api, "PUT", GOAL, person_b.token, json=SYNCED)

    assert put.json()["data"]["current_rating"] == 900
    assert put.json()["data"]["rating_synced_at"] is None
    assert theirs.json()["data"]["current_rating"] == 2222
    assert [g["current_rating"] for g in goals_of(api, person_a)] == [900]


def test_unlinking_keeps_the_last_rating_on_the_goal_and_lets_it_be_set_by_hand_again(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sync_a_rating(api, admin_engine, person_a)
    call(api, "PUT", GOAL, person_a.token, json=SYNCED)

    unlinked = call(api, "DELETE", "/chess-accounts/chesscom", person_a.token)

    assert unlinked.status_code == 200
    assert count(admin_engine, "account_ratings", person_a.user_id) == 0
    [kept] = goals_of(api, person_a)
    assert (kept["current_rating"], kept["rating_synced_at"]) == (RATING, None)
    by_hand = call(
        api,
        "PUT",
        GOAL,
        person_a.token,
        json={"current_rating": 1000, "goal_rating": 1500},
    )
    assert by_hand.json()["data"]["current_rating"] == 1000
    assert [g["current_rating"] for g in goals_of(api, person_a)] == [1000]


def test_a_simultaneous_sync_of_the_rating_and_sets_of_the_goal_leave_one_good_row(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sync_a_rating(api, admin_engine, person_a)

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
    assert {r.json()["data"]["current_rating"] for r in sent} == {RATING}
    assert [g["current_rating"] for g in goals_of(api, person_a)] == [RATING]
