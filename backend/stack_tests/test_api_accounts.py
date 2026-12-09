from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, func, insert, select

from app.db import Database
from stack_tests.api import ApiProcess
from stack_tests.data import FIRST_SITE, SECOND_SITE, seed, table
from stack_tests.people import Person, call, count, counts, wipe

pytestmark = pytest.mark.usefixtures("clean_limits")
PARALLEL = 8
LINK = "/chess-accounts/lichess"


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


def start_sync(
    admin_engine: Engine, person: Person, site: str, status: str, age_minutes: int
) -> None:
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("sync_jobs")).values(
                user_id=person.user_id,
                site=site,
                status=status,
                updated_at=func.now() - timedelta(minutes=age_minutes),
            )
        )


def test_linking_can_be_repeated_in_any_letter_case_but_not_with_another_name(
    api: ApiProcess, person_a: Person, admin_engine: Engine
) -> None:
    sent = [
        call(api, "PUT", LINK, person_a.token, json={"username": name})
        for name in ("Knight_K", "knight_k", "KNIGHT_K")
    ]
    other = call(api, "PUT", LINK, person_a.token, json={"username": "someone_else"})

    assert [r.status_code for r in sent] == [200, 200, 200]
    assert {r.json()["data"]["username"] for r in sent} == {"knight_k"}
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "different_username_linked"
    listed = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    assert [(a["site"], a["username"]) for a in listed] == [("lichess", "knight_k")]
    assert count(admin_engine, "chess_accounts", person_a.user_id) == 1


def test_each_site_has_its_own_link_and_the_list_is_in_site_order(
    api: ApiProcess, person_a: Person
) -> None:
    call(api, "PUT", "/chess-accounts/lichess", person_a.token, json={"username": "x1"})
    call(
        api, "PUT", "/chess-accounts/chesscom", person_a.token, json={"username": "x2"}
    )

    listed = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]

    assert listed == [
        {"site": "chesscom", "username": "x2", "last_synced_at": None},
        {"site": "lichess", "username": "x1", "last_synced_at": None},
    ]


def test_user_b_cannot_read_change_or_remove_user_as_link(
    api: ApiProcess, person_a: Person, person_b: Person
) -> None:
    call(api, "PUT", LINK, person_a.token, json={"username": "owner_a"})

    assert call(api, "GET", "/chess-accounts", person_b.token).json()["data"] == []
    removed = call(api, "DELETE", LINK, person_b.token)
    assert removed.status_code == 404
    assert removed.json()["error"]["code"] == "not_found"
    own = call(api, "PUT", LINK, person_b.token, json={"username": "owner_b"})
    assert own.status_code == 200
    mine = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    theirs = call(api, "GET", "/chess-accounts", person_b.token).json()["data"]
    assert [a["username"] for a in mine] == ["owner_a"]
    assert [a["username"] for a in theirs] == ["owner_b"]
    assert call(api, "DELETE", LINK, person_b.token).status_code == 200
    kept = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    assert [a["username"] for a in kept] == ["owner_a"]


def test_unlinking_removes_that_sites_games_and_reviews_and_nothing_else(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
) -> None:
    for person in (person_a, person_b):
        seed(database, person.user_id, FIRST_SITE)
        seed(database, person.user_id, SECOND_SITE)
    bystander = counts(admin_engine, person_b.user_id)

    removed = call(api, "DELETE", "/chess-accounts/chesscom", person_a.token)

    assert removed.status_code == 200
    assert removed.json()["data"] is None
    assert counts(admin_engine, person_a.user_id) == {
        "chess_accounts": 1,
        "rating_goals": 2,
        "games": 2,
        "analyses": 1,
        "sync_jobs": 2,
    }
    games = table("games")
    with admin_engine.connect() as connection:
        sites = set(
            connection.execute(
                select(games.c.site).where(games.c.user_id == person_a.user_id)
            ).scalars()
        )
    assert sites == {SECOND_SITE}
    assert counts(admin_engine, person_b.user_id) == bystander
    again = call(api, "DELETE", "/chess-accounts/chesscom", person_a.token)
    assert again.status_code == 404


@pytest.mark.parametrize(
    ("status", "age_minutes", "blocked"),
    [
        ("queued", 0, True),
        ("running", 0, True),
        ("queued", 14, True),
        ("running", 14, True),
        ("queued", 16, False),
        ("running", 16, False),
        ("done", 0, False),
        ("failed", 0, False),
    ],
)
def test_only_a_live_sync_of_that_site_blocks_unlinking(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    status: str,
    age_minutes: int,
    blocked: bool,
) -> None:
    call(api, "PUT", LINK, person_a.token, json={"username": "syncing"})
    start_sync(admin_engine, person_a, "lichess", status, age_minutes)

    response = call(api, "DELETE", LINK, person_a.token)

    expected = 1 if blocked else 0
    assert response.status_code == (409 if blocked else 200)
    if blocked:
        assert response.json()["error"]["code"] == "sync_in_progress"
    assert count(admin_engine, "chess_accounts", person_a.user_id) == expected


def test_a_sync_of_the_other_site_or_the_other_user_does_not_block_unlinking(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    call(api, "PUT", LINK, person_a.token, json={"username": "free"})
    start_sync(admin_engine, person_b, "lichess", "running", 0)

    assert call(api, "DELETE", LINK, person_a.token).status_code == 200

    call(api, "PUT", LINK, person_a.token, json={"username": "free"})
    wipe(admin_engine, person_b.user_id)
    start_sync(admin_engine, person_a, "chesscom", "running", 0)

    assert call(api, "DELETE", LINK, person_a.token).status_code == 200


def test_simultaneous_links_of_one_username_all_succeed_and_leave_one_row(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    sent = in_parallel(
        lambda _: call(api, "PUT", LINK, person_a.token, json={"username": "same"})
    )

    assert Counter(r.status_code for r in sent) == {200: PARALLEL}
    assert count(admin_engine, "chess_accounts", person_a.user_id) == 1


def test_simultaneous_links_of_different_usernames_leave_exactly_one_winner(
    api: ApiProcess, admin_engine: Engine, person_b: Person
) -> None:
    sent = in_parallel(
        lambda i: call(api, "PUT", LINK, person_b.token, json={"username": f"n{i}"})
    )

    assert Counter(r.status_code for r in sent) == {200: 1, 409: PARALLEL - 1}
    assert {r.json()["error"]["code"] for r in sent if r.status_code == 409} == {
        "different_username_linked"
    }
    [winner] = [r.json()["data"]["username"] for r in sent if r.status_code == 200]
    listed = call(api, "GET", "/chess-accounts", person_b.token).json()["data"]
    assert [a["username"] for a in listed] == [winner]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"username": "x"},
        {"username": "a b"},
        {"username": "x" * 31},
        {"username": "bob", "id": str(uuid4())},
        {"username": "bob", "user_id": str(uuid4())},
        "bob",
        None,
    ],
)
def test_bad_input_is_a_422_and_nothing_is_written(
    api: ApiProcess, admin_engine: Engine, person_a: Person, body: Any
) -> None:
    response = call(api, "PUT", LINK, person_a.token, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert count(admin_engine, "chess_accounts", person_a.user_id) == 0


@pytest.mark.parametrize("site", ["chess.com", "CHESSCOM", "nope"])
def test_an_unknown_site_is_a_422(api: ApiProcess, person_a: Person, site: str) -> None:
    path = f"/chess-accounts/{site}"

    put = call(api, "PUT", path, person_a.token, json={"username": "bob"})
    delete = call(api, "DELETE", path, person_a.token)

    assert (put.status_code, delete.status_code) == (422, 422)


def test_without_a_valid_token_every_endpoint_is_a_401(api: ApiProcess) -> None:
    for token in (None, "not.a.token"):
        for method, path in (
            ("GET", "/chess-accounts"),
            ("PUT", LINK),
            ("DELETE", LINK),
        ):
            response = call(api, method, path, token, json=None)
            assert response.status_code == 401, (method, path)
            assert response.headers["www-authenticate"] == "Bearer"
