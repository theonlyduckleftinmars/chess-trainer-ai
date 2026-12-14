import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, select, text, update

from app.db import Database
from app.ratelimit import USER_WRITE_LIMIT
from stack_tests.api import ApiProcess
from stack_tests.data import (
    FIRST_SITE,
    SECOND_SITE,
    SHARED_KEYS,
    TABLES,
    key_column,
    seed,
    table,
)
from stack_tests.people import Person, call, counts, wipe
from stack_tests.stack import Stack

pytestmark = pytest.mark.usefixtures("clean_limits")
EXPORT = "/account/export"
FILE_NAME = re.compile(
    r'^attachment; filename="chess-coach-export-\d{4}-\d{2}-\d{2}\.json"$'
)
NOTHING = dict.fromkeys(TABLES, 0)


@pytest.fixture(autouse=True)
def clean_rows(
    admin_engine: Engine, person_a: Person, person_b: Person
) -> Iterator[None]:
    wipe(admin_engine, person_a.user_id, person_b.user_id)
    yield
    wipe(admin_engine, person_a.user_id, person_b.user_id)


def seed_both_sites(database: Database, person: Person) -> None:
    seed(database, person.user_id, FIRST_SITE)
    seed(database, person.user_id, SECOND_SITE)


def keys_in_database(admin_engine: Engine, name: str, user_id: UUID) -> set[str]:
    column = key_column(name)
    with admin_engine.connect() as connection:
        return {
            str(value)
            for value in connection.execute(
                select(column).where(table(name).c.user_id == user_id)
            ).scalars()
        }


def users_in_auth(admin_engine: Engine, user_id: UUID) -> int:
    with admin_engine.connect() as connection:
        found = connection.execute(
            text("select count(*) from auth.users where id = :id"), {"id": user_id}
        ).scalar_one()
    return int(found)


def exported(api: ApiProcess, person: Person) -> dict[str, list[dict[str, object]]]:
    response = call(api, "GET", EXPORT, person.token)
    assert response.status_code == 200
    data: dict[str, list[dict[str, object]]] = response.json()["data"]
    return data


def test_the_export_holds_all_of_one_users_data_and_nothing_of_anyone_elses(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
) -> None:
    seed_both_sites(database, person_a)
    seed_both_sites(database, person_b)

    response = call(api, "GET", EXPORT, person_a.token)

    assert response.status_code == 200
    assert FILE_NAME.match(response.headers["content-disposition"])
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["success"], body["error"], body["meta"]) == (True, None, None)
    with admin_engine.connect() as connection:
        public = set(
            connection.execute(
                text(
                    "select table_name from information_schema.tables "
                    "where table_schema = 'public' and table_type = 'BASE TABLE'"
                )
            ).scalars()
        )
    assert set(body["data"]) == public == set(TABLES)
    for name in TABLES:
        rows = body["data"][name]
        expected = keys_in_database(admin_engine, name, person_a.user_id)
        assert {row[key_column(name).name] for row in rows} == expected
        assert len(rows) == len(expected) > 0
        assert all(
            set(row) == {c.name for c in table(name).c if c.name != "user_id"}
            for row in rows
        )
    for name in sorted(set(TABLES) - SHARED_KEYS):
        for other in keys_in_database(admin_engine, name, person_b.user_id):
            assert other not in response.text
    assert str(person_b.user_id) not in response.text
    assert str(person_a.user_id) not in response.text


def test_the_export_holds_each_rating_of_the_user_and_no_one_elses(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
) -> None:
    seed_both_sites(database, person_a)
    seed_both_sites(database, person_b)
    ratings = table("account_ratings")
    with admin_engine.begin() as connection:
        for person, value in ((person_a, 1111), (person_b, 2999)):
            connection.execute(
                update(ratings)
                .where(ratings.c.user_id == person.user_id)
                .values(rating=value)
            )
        connection.execute(
            update(ratings)
            .where(
                ratings.c.user_id == person_a.user_id,
                ratings.c.site == SECOND_SITE,
            )
            .values(provisional=True)
        )

    rows = exported(api, person_a)["account_ratings"]

    assert sorted(
        (r["site"], r["time_class"], r["rating"], r["provisional"]) for r in rows
    ) == [
        (FIRST_SITE, "blitz", 1111, False),
        (SECOND_SITE, "blitz", 1111, True),
    ]
    assert all(
        set(r) == {"site", "time_class", "rating", "provisional", "updated_at"}
        for r in rows
    )
    assert all(r["updated_at"] for r in rows)
    assert 2999 not in [r["rating"] for r in rows]
    assert [r["rating"] for r in exported(api, person_b)["account_ratings"]] == [
        2999,
        2999,
    ]


def test_each_users_export_is_their_own(
    api: ApiProcess, database: Database, person_a: Person, person_b: Person
) -> None:
    seed_both_sites(database, person_a)

    assert all(rows == [] for rows in exported(api, person_b).values())
    assert len(exported(api, person_a)["games"]) == 4


def test_a_signed_out_token_is_refused_for_export_and_deletion(
    api: ApiProcess,
    stack: Stack,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
) -> None:
    person = new_person()
    seed_both_sites(database, person)
    before = counts(admin_engine, person.user_id)
    other_session = str(
        stack.sign_in(person.email, person.password).body["access_token"]
    )
    assert call(api, "GET", EXPORT, other_session).status_code == 200

    assert stack.sign_out(other_session).status in (200, 204)

    for method, path in (("GET", EXPORT), ("DELETE", "/account")):
        refused = call(api, method, path, other_session)
        assert refused.status_code == 401, (method, path)
        assert refused.headers["www-authenticate"] == "Bearer"
    assert counts(admin_engine, person.user_id) == before
    assert users_in_auth(admin_engine, person.user_id) == 1
    assert call(api, "GET", EXPORT, person.token).status_code == 200


def test_deleting_an_account_removes_all_of_its_rows_and_nobody_elses(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
    person_b: Person,
) -> None:
    leaving = new_person()
    seed_both_sites(database, leaving)
    seed_both_sites(database, person_b)
    staying = counts(admin_engine, person_b.user_id)
    assert all(counts(admin_engine, leaving.user_id).values())

    response = call(api, "DELETE", "/account", leaving.token)

    assert response.status_code == 200
    assert response.json()["data"] is None
    assert counts(admin_engine, leaving.user_id) == NOTHING
    assert users_in_auth(admin_engine, leaving.user_id) == 0
    assert counts(admin_engine, person_b.user_id) == staying
    assert users_in_auth(admin_engine, person_b.user_id) == 1


def test_the_deleted_users_unexpired_token_creates_nothing_and_opens_nothing(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
) -> None:
    gone = new_person()
    seed(database, gone.user_id)
    assert call(api, "DELETE", "/account", gone.token).status_code == 200

    attempts = (
        call(
            api, "PUT", "/chess-accounts/lichess", gone.token, json={"username": "x1"}
        ),
        call(
            api,
            "PUT",
            "/goals/lichess/rapid",
            gone.token,
            json={"current_rating": 900, "goal_rating": 1100},
        ),
        call(api, "GET", EXPORT, gone.token),
        call(api, "DELETE", "/account", gone.token),
    )

    assert [r.status_code for r in attempts] == [401, 401, 401, 401]
    assert counts(admin_engine, gone.user_id) == NOTHING
    assert users_in_auth(admin_engine, gone.user_id) == 0
    assert call(api, "GET", "/chess-accounts", gone.token).json()["data"] == []


def test_two_simultaneous_deletions_leave_nothing_and_neither_is_a_server_error(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
) -> None:
    leaving = new_person()
    seed_both_sites(database, leaving)

    with ThreadPoolExecutor(max_workers=2) as pool:
        sent = list(
            pool.map(
                lambda _: call(api, "DELETE", "/account", leaving.token).status_code,
                range(2),
            )
        )

    assert set(sent) <= {200, 401}
    assert 200 in sent
    assert counts(admin_engine, leaving.user_id) == NOTHING
    assert users_in_auth(admin_engine, leaving.user_id) == 0


def test_the_export_counts_against_the_write_limit_not_the_read_limit(
    api: ApiProcess, person_a: Person, redis_client: Redis
) -> None:
    statuses = [
        call(api, "GET", EXPORT, person_a.token).status_code
        for _ in range(USER_WRITE_LIMIT + 1)
    ]

    assert statuses == [200] * USER_WRITE_LIMIT + [429]
    assert (
        redis_client.get(f"rl:user:{person_a.user_id}:write")
        == str(USER_WRITE_LIMIT + 1).encode()
    )
    assert redis_client.get(f"rl:user:{person_a.user_id}:read") is None


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_without_a_valid_token_export_and_deletion_are_a_401(
    api: ApiProcess, method: str
) -> None:
    path = EXPORT if method == "GET" else "/account"

    for token in (None, "not.a.token"):
        assert call(api, method, path, token).status_code == 401
