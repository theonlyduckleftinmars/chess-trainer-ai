"""A real API and the real database, for `GET /games?page=`. Nothing listens to the
`analysis` queue here, so a queued review stays queued.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from redis import Redis
from sqlalchemy import Engine

from stack_tests.api import ApiProcess
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import add_game, list_games
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")
LIMIT = 3


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine, redis_client: Redis, person_a: Person, person_b: Person
) -> Iterator[None]:
    def clean_up() -> None:
        forget_reviews(redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def newest_first(
    admin_engine: Engine, person: Person, count: int, **kw: Any
) -> list[str]:
    made = [
        str(add_game(admin_engine, person.user_id, number=n, **kw))
        for n in range(count)
    ]
    return made[::-1]


def page_of(
    api: ApiProcess, person: Person, page: int, extra: str = "", limit: int = LIMIT
) -> dict[str, Any]:
    response = list_games(api, person, f"?limit={limit}&page={page}{extra}")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def ids(body: dict[str, Any]) -> list[str]:
    return [game["id"] for game in body["data"]]


def test_each_page_holds_its_games_newest_first_and_the_last_page_is_short(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    expected = newest_first(admin_engine, person_a, 7)

    pages = [page_of(api, person_a, n) for n in (1, 2, 3)]

    assert [ids(p) for p in pages] == [expected[0:3], expected[3:6], expected[6:7]]
    for number, body in enumerate(pages, start=1):
        assert body["meta"] == {
            "limit": LIMIT,
            "page": number,
            "total": 7,
            "reviewing": 0,
        }


def test_a_page_past_the_last_is_empty_with_the_real_total_never_an_error(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    newest_first(admin_engine, person_a, 7)

    for number in (4, 5, 500):
        body = page_of(api, person_a, number)
        assert body["data"] == []
        assert body["meta"] == {
            "limit": LIMIT,
            "page": number,
            "total": 7,
            "reviewing": 0,
        }
    assert page_of(api, person_a, 500, limit=50)["data"] == []


def test_a_last_page_that_is_full_is_followed_by_an_empty_one(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    expected = newest_first(admin_engine, person_a, 6)

    assert ids(page_of(api, person_a, 2)) == expected[3:6]
    assert page_of(api, person_a, 3)["data"] == []
    assert page_of(api, person_a, 3)["meta"]["total"] == 6


def test_the_pages_hold_the_same_games_in_the_same_order_as_the_cursor_even_for_ties(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    same = datetime(2026, 6, 10, tzinfo=UTC)
    for n, hours in enumerate((0, 1, 2, 2, 2, 3, 4, 5)):
        add_game(
            admin_engine,
            person_a.user_id,
            number=n,
            played_at=same + timedelta(hours=hours),
        )
    walked: list[str] = []
    cursor = ""
    while True:
        body = list_games(api, person_a, f"?limit=3{cursor}").json()
        walked += ids(body)
        if body["meta"]["next_cursor"] is None:
            break
        cursor = f"&cursor={body['meta']['next_cursor']}"

    paged = [g for n in (1, 2, 3) for g in ids(page_of(api, person_a, n))]

    assert len(paged) == 8
    assert paged == walked


def test_an_account_with_no_games_has_a_total_of_zero_on_every_page(
    api: ApiProcess, person_a: Person
) -> None:
    for number in (1, 4):
        body = page_of(api, person_a, number)
        assert body["data"] == []
        assert body["meta"] == {
            "limit": LIMIT,
            "page": number,
            "total": 0,
            "reviewing": 0,
        }


def test_the_filters_narrow_the_rows_and_the_total_but_not_the_reviewing_count(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    black = [
        str(add_game(admin_engine, person_a.user_id, number=n, user_color="black"))
        for n in range(4)
    ]
    for n in range(4, 6):
        add_game(admin_engine, person_a.user_id, number=n, user_color="white")
    add_game(
        admin_engine,
        person_a.user_id,
        number=6,
        user_color="white",
        status="queued",
        age_minutes=1,
    )
    add_game(
        admin_engine, person_a.user_id, number=7, site="lichess", user_color="white"
    )

    first = page_of(api, person_a, 1, "&color=black")
    second = page_of(api, person_a, 2, "&color=black")
    sited = page_of(api, person_a, 1, "&site=lichess")
    empty = page_of(api, person_a, 1, "&time_class=bullet")

    assert ids(first) == black[::-1][:3]
    assert ids(second) == black[::-1][3:]
    assert first["meta"]["total"] == second["meta"]["total"] == 4
    assert sited["meta"]["total"] == 1
    assert (empty["data"], empty["meta"]["total"]) == ([], 0)
    for body in (first, second, sited, empty):
        assert body["meta"]["reviewing"] == 1


def test_reviewing_counts_waiting_and_running_games_of_the_whole_account(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    states = [
        ("none", None),
        ("done", None),
        ("failed", None),
        ("running", 19),
        ("queued", 21),
        ("running", 21),
        ("queued", 361),
        ("queued", 5),
    ]
    for n, (status, age) in enumerate(states):
        add_game(
            admin_engine, person_a.user_id, number=n, status=status, age_minutes=age
        )

    newest = page_of(api, person_a, 1, limit=1)
    oldest = page_of(api, person_a, 8, limit=1)

    assert newest["data"][0]["analysis_status"] == "queued"
    assert oldest["data"][0]["analysis_status"] == "none"
    assert newest["meta"]["reviewing"] == oldest["meta"]["reviewing"] == 3


def test_games_arriving_between_two_pages_shift_the_rows_and_lose_none(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    expected = newest_first(admin_engine, person_a, 6)
    first = page_of(api, person_a, 1, limit=2)
    newer = str(add_game(admin_engine, person_a.user_id, number=10))

    second = page_of(api, person_a, 2, limit=2)
    again = page_of(api, person_a, 1, limit=2)

    assert ids(first) == expected[0:2]
    assert ids(second) == [expected[1], expected[2]]
    assert ids(again) == [newer, expected[0]]
    assert second["meta"]["total"] == again["meta"]["total"] == 7


def test_user_b_never_sees_user_as_games_or_counts(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    theirs = newest_first(admin_engine, person_a, 5, status="queued", age_minutes=1)
    mine = [str(add_game(admin_engine, person_b.user_id, number=n)) for n in range(2)][
        ::-1
    ]

    first = page_of(api, person_b, 1, limit=1)
    second = page_of(api, person_b, 2, limit=1)
    third = page_of(api, person_b, 3, limit=1)
    filtered = page_of(api, person_b, 1, "&color=white")

    assert ids(first) + ids(second) == mine
    assert third["data"] == []
    for body in (first, second, third, filtered):
        assert body["meta"]["total"] == 2
        assert body["meta"]["reviewing"] == 0
    assert set(theirs).isdisjoint(ids(first) + ids(second) + ids(filtered))
    own = page_of(api, person_a, 1, limit=50)
    assert own["meta"]["total"] == own["meta"]["reviewing"] == 5


def test_a_user_with_no_games_sees_neither_the_rows_nor_the_counts_of_another(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    newest_first(admin_engine, person_a, 4, status="running", age_minutes=1)

    body = page_of(api, person_b, 1)

    assert body["data"] == []
    assert body["meta"] == {"limit": LIMIT, "page": 1, "total": 0, "reviewing": 0}


@pytest.mark.parametrize(
    "page", ["0", "-1", "501", "99999999999999999999", "x", "1.5", "", "null"]
)
def test_a_page_outside_one_to_five_hundred_is_a_422_that_does_not_repeat_it(
    api: ApiProcess, person_a: Person, page: str
) -> None:
    response = list_games(api, person_a, f"?page={page}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    if page:
        assert page not in response.json()["error"]["message"]


def test_a_page_and_a_cursor_together_are_a_422(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    newest_first(admin_engine, person_a, 4)
    cursor = list_games(api, person_a, "?limit=2").json()["meta"]["next_cursor"]

    response = list_games(api, person_a, f"?page=1&cursor={cursor}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "page_and_cursor"


def test_a_page_needs_a_token(api: ApiProcess) -> None:
    assert call(api, "GET", "/games?page=1").status_code == 401


def test_without_a_page_the_answer_keeps_its_cursor_and_gains_no_keys(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    expected = newest_first(admin_engine, person_a, 3)

    first = list_games(api, person_a, "?limit=2").json()
    second = list_games(
        api, person_a, f"?limit=2&cursor={first['meta']['next_cursor']}"
    ).json()
    paged = page_of(api, person_a, 1, limit=2)

    assert set(first["meta"]) == set(second["meta"]) == {"limit", "next_cursor"}
    assert first["meta"]["next_cursor"] is not None
    assert second["meta"] == {"limit": 2, "next_cursor": None}
    assert ids(first) + ids(second) == expected
    assert first["data"] == paged["data"]
    assert set(paged["meta"]) == {"limit", "page", "total", "reviewing"}
