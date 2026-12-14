from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, func, insert, select, update

from app.db import Database
from stack_tests.api import ApiProcess
from stack_tests.data import FIRST_SITE, SECOND_SITE, seed, table
from stack_tests.people import Person, call, count, counts, wipe

pytestmark = pytest.mark.usefixtures("clean_limits")
PARALLEL = 8
LINK = "/chess-accounts/lichess"
AUTO_SYNC = f"{LINK}/auto-sync"
MONTH = timedelta(days=30)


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


def auto_sync_until(
    admin_engine: Engine, person: Person, site: str = "lichess"
) -> datetime | None:
    accounts = table("chess_accounts")
    with admin_engine.connect() as connection:
        until: datetime | None = connection.execute(
            select(accounts.c.auto_sync_until).where(
                accounts.c.user_id == person.user_id, accounts.c.site == site
            )
        ).scalar_one()
    return until


def set_auto_sync_until(
    admin_engine: Engine, person: Person, days_left: float | None, site: str = "lichess"
) -> None:
    accounts = table("chess_accounts")
    value = None if days_left is None else func.now() + timedelta(days=days_left)
    with admin_engine.begin() as connection:
        connection.execute(
            update(accounts)
            .where(accounts.c.user_id == person.user_id, accounts.c.site == site)
            .values(auto_sync_until=value)
        )


def link(api: ApiProcess, person: Person, site: str = "lichess") -> None:
    sent = call(
        api,
        "PUT",
        f"/chess-accounts/{site}",
        person.token,
        json={"username": f"name_{person.user_id.hex[:10]}"},
    )
    assert sent.status_code == 200


def is_a_month_from_now(value: datetime | None) -> bool:
    return value is not None and abs(value - datetime.now(UTC) - MONTH) < timedelta(
        minutes=5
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
        {
            "site": "chesscom",
            "username": "x2",
            "last_synced_at": None,
            "auto_sync_until": None,
            "verified_at": None,
        },
        {
            "site": "lichess",
            "username": "x1",
            "last_synced_at": None,
            "auto_sync_until": None,
            "verified_at": None,
        },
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
        "account_ratings": 1,
        "rating_goals": 2,
        "games": 2,
        "analyses": 1,
        "explanations": 1,
        "puzzle_progress": 1,
        "board_vision_progress": 2,
        "sync_jobs": 2,
        "bot_games": 2,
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
    switch = call(api, "PUT", f"{path}/auto-sync", person_a.token, json={"on": True})

    assert (put.status_code, delete.status_code, switch.status_code) == (422,) * 3


def test_without_a_valid_token_every_endpoint_is_a_401(api: ApiProcess) -> None:
    for token in (None, "not.a.token"):
        for method, path in (
            ("GET", "/chess-accounts"),
            ("PUT", LINK),
            ("PUT", AUTO_SYNC),
            ("DELETE", LINK),
        ):
            response = call(api, method, path, token, json=None)
            assert response.status_code == 401, (method, path)
            assert response.headers["www-authenticate"] == "Bearer"


def test_auto_sync_is_off_when_linked_switches_on_for_30_days_and_off_again(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a)
    assert (
        call(api, "GET", "/chess-accounts", person_a.token).json()["data"][0][
            "auto_sync_until"
        ]
        is None
    )

    on = call(api, "PUT", AUTO_SYNC, person_a.token, json={"on": True})

    assert on.status_code == 200
    shown = datetime.fromisoformat(on.json()["data"]["auto_sync_until"])
    assert is_a_month_from_now(shown)
    assert auto_sync_until(admin_engine, person_a) == shown
    listed = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    assert datetime.fromisoformat(listed[0]["auto_sync_until"]) == shown

    off = call(api, "PUT", AUTO_SYNC, person_a.token, json={"on": False})

    assert off.status_code == 200
    assert off.json()["data"]["auto_sync_until"] is None
    assert auto_sync_until(admin_engine, person_a) is None


def test_switching_it_on_again_starts_the_30_days_over(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a)
    set_auto_sync_until(admin_engine, person_a, -5)

    again = call(api, "PUT", AUTO_SYNC, person_a.token, json={"on": True})

    assert again.status_code == 200
    assert is_a_month_from_now(auto_sync_until(admin_engine, person_a))


def test_switching_it_on_for_a_site_that_is_not_linked_is_a_404_and_writes_nothing(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom")

    sent = call(api, "PUT", AUTO_SYNC, person_a.token, json={"on": True})

    assert sent.status_code == 404
    assert sent.json()["error"]["code"] == "not_found"
    assert auto_sync_until(admin_engine, person_a, "chesscom") is None
    assert count(admin_engine, "chess_accounts", person_a.user_id) == 1


def test_user_b_can_neither_read_nor_change_user_as_auto_sync(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a)
    call(api, "PUT", AUTO_SYNC, person_a.token, json={"on": True})
    before = auto_sync_until(admin_engine, person_a)

    unlinked = [
        call(api, "PUT", AUTO_SYNC, person_b.token, json={"on": on})
        for on in (True, False)
    ]
    seen = call(api, "GET", "/chess-accounts", person_b.token).json()["data"]
    link(api, person_b)
    own_off = call(api, "PUT", AUTO_SYNC, person_b.token, json={"on": False})
    seen_after = call(api, "GET", "/chess-accounts", person_b.token).json()["data"]

    assert [r.status_code for r in unlinked] == [404, 404]
    assert seen == []
    assert own_off.status_code == 200
    assert [a["auto_sync_until"] for a in seen_after] == [None]
    assert str(person_a.user_id) not in str(seen_after)
    assert auto_sync_until(admin_engine, person_a) == before
    assert auto_sync_until(admin_engine, person_b) is None


def test_user_bs_listing_renews_nothing_of_user_as(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a)
    link(api, person_b)
    set_auto_sync_until(admin_engine, person_a, 10)
    set_auto_sync_until(admin_engine, person_b, 10)
    before = auto_sync_until(admin_engine, person_a)

    call(api, "GET", "/chess-accounts", person_b.token)

    assert auto_sync_until(admin_engine, person_a) == before
    assert is_a_month_from_now(auto_sync_until(admin_engine, person_b))


@pytest.mark.parametrize(
    ("days_left", "renewed"),
    [
        (0.001, True),
        (10, True),
        (22.9, True),
        (23.1, False),
        (29, False),
        (-1, False),
        (None, False),
    ],
)
def test_the_listing_renews_only_an_account_that_is_on_with_under_23_days_left(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    days_left: float | None,
    renewed: bool,
) -> None:
    link(api, person_a)
    set_auto_sync_until(admin_engine, person_a, days_left)
    before = auto_sync_until(admin_engine, person_a)

    shown = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]

    after = auto_sync_until(admin_engine, person_a)
    if renewed:
        assert is_a_month_from_now(after)
    else:
        assert after == before
    expected = None if after is None else after.isoformat().replace("+00:00", "Z")
    assert [a["auto_sync_until"] for a in shown] == [expected]


def test_unlinking_drops_auto_sync_and_linking_again_starts_it_off(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a)
    call(api, "PUT", AUTO_SYNC, person_a.token, json={"on": True})

    assert call(api, "DELETE", LINK, person_a.token).status_code == 200
    link(api, person_a)

    assert auto_sync_until(admin_engine, person_a) is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"on": None},
        {"on": "true"},
        {"on": 1},
        {"on": True, "auto_sync_until": "2099-01-01T00:00:00Z"},
        {"on": True, "user_id": str(uuid4())},
        [True],
        "on",
        None,
    ],
)
def test_bad_auto_sync_input_is_a_422_and_nothing_is_written(
    api: ApiProcess, admin_engine: Engine, person_a: Person, body: Any
) -> None:
    link(api, person_a)

    response = call(api, "PUT", AUTO_SYNC, person_a.token, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert auto_sync_until(admin_engine, person_a) is None
