from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any, cast
from uuid import UUID

import pytest
from sqlalchemy import CursorResult, Engine, Executable, func, insert, text, update
from sqlalchemy.exc import DBAPIError

from app.db import Database
from stack_tests.data import (
    FIRST_SITE,
    INSUFFICIENT_PRIVILEGE,
    SECOND_SITE,
    World,
    pg_error,
    table,
    valid_values,
)
from stack_tests.people import wipe

DUE = text("select user_id, site from sched.due_auto_syncs(cast(:max_rows as integer))")
MAX_ROWS = 50
OTHER_ROLES = ("authenticated", "anon", "service_role")
Users = Callable[[int], list[UUID]]


@pytest.fixture
def users(admin_engine: Engine, new_user: Callable[[], UUID]) -> Iterator[Users]:
    made: list[UUID] = []

    def make(count: int) -> list[UUID]:
        fresh = [new_user() for _ in range(count)]
        made.extend(fresh)
        return fresh

    yield make
    wipe(admin_engine, *made)


def link(
    admin_engine: Engine,
    user_id: UUID,
    site: str = FIRST_SITE,
    *,
    days_left: float | None = 10,
    synced_days_ago: float | None = None,
) -> None:
    ahead = None if days_left is None else func.now() + timedelta(days=days_left)
    behind = (
        None
        if synced_days_ago is None
        else func.now() - timedelta(days=synced_days_ago)
    )
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("chess_accounts")).values(
                **valid_values(
                    "chess_accounts",
                    user_id,
                    site=site,
                    auto_sync_until=ahead,
                    last_synced_at=behind,
                )
            )
        )


def sync(
    admin_engine: Engine,
    user_id: UUID,
    site: str = FIRST_SITE,
    *,
    created_hours_ago: float,
    updated_hours_ago: float | None = None,
    status: str = "done",
) -> None:
    updated = created_hours_ago if updated_hours_ago is None else updated_hours_ago
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("sync_jobs")).values(
                user_id=user_id,
                site=site,
                status=status,
                created_at=func.now() - timedelta(hours=created_hours_ago),
                updated_at=func.now() - timedelta(hours=updated),
            )
        )


def due(database: Database, max_rows: int | None = MAX_ROWS) -> list[tuple[UUID, str]]:
    with database._engine.connect() as connection:
        return [
            (row.user_id, row.site)
            for row in connection.execute(DUE, {"max_rows": max_rows})
        ]


def due_of(
    database: Database, mine: list[UUID], max_rows: int | None = MAX_ROWS
) -> list[tuple[UUID, str]]:
    return [row for row in due(database, max_rows) if row[0] in mine]


def test_only_an_account_that_is_on_unexpired_and_not_synced_lately_is_due(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    a, b, c, d = users(4)
    link(admin_engine, a, days_left=10)
    link(admin_engine, b, days_left=None)
    link(admin_engine, c, days_left=-0.001)
    link(admin_engine, d, days_left=10)
    sync(admin_engine, d, created_hours_ago=1)

    assert due_of(database, [a, b, c, d]) == [(a, FIRST_SITE)]


@pytest.mark.parametrize(
    ("status", "created_hours_ago", "updated_hours_ago", "other_site", "is_due"),
    [
        ("done", 22.9, None, False, False),
        ("done", 23.1, None, False, True),
        ("failed", 1, None, False, False),
        ("queued", 1, 0, False, False),
        ("running", 1, 3, False, False),
        ("running", 24, 24, False, True),
        ("queued", 100, 100, False, True),
        ("done", 1, None, True, True),
    ],
)
def test_a_sync_of_that_site_in_the_last_23_hours_makes_it_not_due_whatever_its_state(
    database: Database,
    admin_engine: Engine,
    users: Users,
    status: str,
    created_hours_ago: float,
    updated_hours_ago: float | None,
    other_site: bool,
    is_due: bool,
) -> None:
    [user] = users(1)
    link(admin_engine, user)
    sync(
        admin_engine,
        user,
        SECOND_SITE if other_site else FIRST_SITE,
        created_hours_ago=created_hours_ago,
        updated_hours_ago=updated_hours_ago,
        status=status,
    )

    assert due_of(database, [user]) == ([(user, FIRST_SITE)] if is_due else [])


def test_each_site_of_a_user_is_due_on_its_own(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    [user] = users(1)
    link(admin_engine, user, FIRST_SITE)
    link(admin_engine, user, SECOND_SITE)
    sync(admin_engine, user, FIRST_SITE, created_hours_ago=2)

    assert due_of(database, [user]) == [(user, SECOND_SITE)]


def test_accounts_never_synced_come_first_then_the_longest_ago(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    newest, oldest, never, middle = users(4)
    link(admin_engine, newest, synced_days_ago=1)
    link(admin_engine, oldest, synced_days_ago=9)
    link(admin_engine, never, synced_days_ago=None)
    link(admin_engine, middle, synced_days_ago=3)

    ordered = [user for user, _ in due_of(database, [newest, oldest, never, middle])]

    assert ordered == [never, oldest, middle, newest]


def test_it_returns_exactly_a_user_and_a_site_and_nothing_else(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    [user] = users(1)
    link(admin_engine, user)

    with database._engine.connect() as connection:
        result = connection.execute(DUE, {"max_rows": MAX_ROWS})
        keys = list(result.keys())
        rows = [tuple(row) for row in result]

    assert keys == ["user_id", "site"]
    assert (user, FIRST_SITE) in rows
    assert all(len(row) == 2 for row in rows)


@pytest.mark.parametrize("max_rows", [None, 0, -1, -50, -(2**31)])
def test_a_missing_zero_or_negative_limit_returns_nothing(
    database: Database, admin_engine: Engine, users: Users, max_rows: int | None
) -> None:
    [user] = users(1)
    link(admin_engine, user)

    assert due(database, max_rows) == []


@pytest.mark.parametrize(
    ("max_rows", "expected"),
    [(1, 1), (3, 3), (50, 50), (51, 50), (1000, 50), (2**31 - 1, 50)],
)
def test_at_most_50_rows_come_back_the_ones_synced_longest_ago_first(
    database: Database,
    admin_engine: Engine,
    users: Users,
    max_rows: int,
    expected: int,
) -> None:
    crowd = users(28)
    for number, user in enumerate(crowd):
        link(admin_engine, user, FIRST_SITE, synced_days_ago=100 - number)
        link(admin_engine, user, SECOND_SITE, synced_days_ago=100 - number)

    found = due(database, max_rows)
    mine = [user for user, _ in found if user in crowd]

    assert len(found) == expected
    assert mine == [user for user in crowd for _ in range(2)][: len(mine)]


def raises_permission_denied(caught: pytest.ExceptionInfo[DBAPIError]) -> None:
    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


def test_app_api_with_no_role_can_run_it_and_still_reads_nothing_else(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    [user] = users(1)
    link(admin_engine, user)

    assert (user, FIRST_SITE) in due(database)
    with pytest.raises(DBAPIError) as caught, database._engine.connect() as connection:
        connection.execute(text("select user_id from public.chess_accounts"))
    raises_permission_denied(caught)


@pytest.mark.parametrize("role", OTHER_ROLES)
def test_the_roles_that_reach_the_data_are_refused(
    admin_engine: Engine, role: str
) -> None:
    with pytest.raises(DBAPIError) as caught, admin_engine.connect() as connection:
        connection.execute(text(f"set local role {role}"))
        connection.execute(DUE, {"max_rows": 1})

    raises_permission_denied(caught)
    assert "permission denied for schema sched" in pg_error(caught.value)["M"]


def test_a_request_transaction_is_refused(database: Database, world: World) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(DUE, {"max_rows": 1})

    raises_permission_denied(caught)


def own_rows_as(database: Database, user_id: UUID, statement: Executable) -> int:
    with database.transaction(user_id) as session:
        return cast(CursorResult[Any], session.execute(statement)).rowcount


def test_nothing_user_b_does_makes_user_a_due_or_not_due(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    a, b = users(2)
    link(admin_engine, a)
    link(admin_engine, b)
    accounts, jobs = table("chess_accounts"), table("sync_jobs")
    a_account = accounts.c.user_id == a

    changed = [
        own_rows_as(
            database, b, update(accounts).where(a_account).values(auto_sync_until=None)
        ),
        own_rows_as(
            database,
            b,
            update(accounts)
            .where(a_account)
            .values(last_synced_at=func.now(), auto_sync_until=func.now()),
        ),
        own_rows_as(database, b, accounts.delete().where(a_account)),
    ]
    with pytest.raises(DBAPIError) as caught, database.transaction(b) as session:
        session.execute(
            insert(jobs).values(user_id=a, site=FIRST_SITE, status="done").inline()
        )
    own_rows_as(
        database,
        b,
        insert(jobs).values(user_id=b, site=FIRST_SITE, status="done").inline(),
    )

    assert changed == [0, 0, 0]
    raises_permission_denied(caught)
    assert due_of(database, [a, b]) == [(a, FIRST_SITE)]
