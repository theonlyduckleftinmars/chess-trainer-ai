import json
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import Connection, select, text
from sqlalchemy.exc import DBAPIError, InvalidRequestError

from app.db import Database
from stack_tests.data import (
    INSUFFICIENT_PRIVILEGE,
    TABLES,
    World,
    pg_error,
    table,
)

IDENTITY = text(
    "select current_user, session_user, auth.uid()::text, "
    "current_setting('request.jwt.claims', true), pg_backend_pid()"
)
WHO_AND_ROLE = text("select auth.uid()::text, auth.role(), pg_backend_pid()")
RAW_IDENTITY = text(
    "select current_user, session_user, "
    "current_setting('request.jwt.claims', true), pg_backend_pid()"
)


class MarkerError(Exception):
    pass


@pytest.fixture
def fresh_database(database_url: str) -> Iterator[Database]:
    database = Database(database_url)
    yield database
    database.dispose()


@contextmanager
def raw_connection(database: Database) -> Iterator[Connection]:
    with database._engine.connect() as connection:
        yield connection


def assert_no_role_and_no_user(database: Database, expected_pid: int) -> None:
    with raw_connection(database) as connection:
        with connection.begin():
            current, session, claims, pid = connection.execute(RAW_IDENTITY).one()
        with connection.begin():
            connection.execute(text("set local role authenticated"))
            user = connection.execute(text("select auth.uid()")).scalar_one()

    assert pid == expected_pid, "A different connection was used, so nothing was proven"
    assert (current, session) == ("app_api", "app_api")
    assert claims in (None, "")
    assert user is None


@pytest.mark.parametrize("name", TABLES)
def test_a_query_as_app_api_with_no_role_set_fails(
    database: Database, world: World, name: str
) -> None:
    with pytest.raises(DBAPIError) as caught, raw_connection(database) as connection:
        connection.execute(select(table(name)))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


@pytest.mark.parametrize("name", TABLES)
def test_with_the_role_set_and_no_user_a_query_returns_no_rows(
    database: Database, world: World, name: str
) -> None:
    with raw_connection(database) as connection, connection.begin():
        connection.execute(text("set local role authenticated"))
        rows = connection.execute(select(table(name))).all()

    assert rows == []


def test_a_transaction_runs_as_the_user_with_only_sub_and_role_in_the_claims(
    database: Database, world: World
) -> None:
    with database.transaction(world.a.user_id) as session:
        current, session_user, user, claims, _pid = session.execute(IDENTITY).one()

    assert (current, session_user) == ("authenticated", "app_api")
    assert user == str(world.a.user_id)
    assert json.loads(claims) == {"sub": str(world.a.user_id), "role": "authenticated"}


def test_the_next_transaction_on_the_same_connection_has_no_role_and_no_user(
    fresh_database: Database, world: World
) -> None:
    with fresh_database.transaction(world.a.user_id) as session:
        pid = session.execute(IDENTITY).one()[4]

    assert_no_role_and_no_user(fresh_database, pid)


def test_a_transaction_ignores_user_settings_left_on_the_pooled_connection(
    fresh_database: Database, world: World
) -> None:
    left_behind = json.dumps({"sub": str(world.a.user_id), "role": "authenticated"})
    with raw_connection(fresh_database) as connection, connection.begin():
        connection.execute(
            text(
                "select set_config('request.jwt.claim.sub', :sub, false), "
                "set_config('request.jwt.claim.role', 'authenticated', false), "
                "set_config('request.jwt.claims', :claims, false)"
            ),
            {"sub": str(world.a.user_id), "claims": left_behind},
        )
        connection.execute(text("set role authenticated"))
        stale = connection.execute(WHO_AND_ROLE).one()
    assert stale[0] == str(world.a.user_id), "The left-behind user was not in effect"

    with fresh_database.transaction(world.b.user_id) as session:
        user, role, pid = session.execute(WHO_AND_ROLE).one()
        game_owners = set(session.scalars(select(table("games").c.user_id)))

    assert pid == stale[2], "A different connection was used, so nothing was proven"
    assert (user, role) == (str(world.b.user_id), "authenticated")
    assert game_owners == {world.b.user_id}


def test_the_next_transaction_is_clean_after_a_python_error(
    fresh_database: Database, world: World
) -> None:
    pids: list[int] = []
    with (
        pytest.raises(MarkerError),
        fresh_database.transaction(world.a.user_id) as session,
    ):
        pids.append(session.execute(IDENTITY).one()[4])
        raise MarkerError

    assert_no_role_and_no_user(fresh_database, pids[0])


def test_the_next_transaction_is_clean_after_a_database_error(
    fresh_database: Database, world: World
) -> None:
    pids: list[int] = []
    with (
        pytest.raises(DBAPIError),
        fresh_database.transaction(world.a.user_id) as session,
    ):
        pids.append(session.execute(IDENTITY).one()[4])
        session.execute(text("select 1 / 0"))

    assert_no_role_and_no_user(fresh_database, pids[0])


def test_committing_inside_the_block_stops_further_statements(
    fresh_database: Database, world: World
) -> None:
    pids: list[int] = []
    with (
        pytest.raises(InvalidRequestError),
        fresh_database.transaction(world.a.user_id) as session,
    ):
        pids.append(session.execute(IDENTITY).one()[4])
        session.commit()
        session.execute(text("select * from public.games"))

    assert_no_role_and_no_user(fresh_database, pids[0])


@pytest.mark.parametrize("role", ["anon", "service_role", "postgres", "supabase_admin"])
def test_a_user_transaction_cannot_switch_to_another_role(
    database: Database, world: World, role: str
) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(text(f"set local role {role}"))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE
