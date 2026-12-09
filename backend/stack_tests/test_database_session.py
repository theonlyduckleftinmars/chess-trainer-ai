import json
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import Connection, Engine, event, select, text
from sqlalchemy.exc import DBAPIError, InvalidRequestError

from app.db import Database
from stack_tests.data import (
    INSUFFICIENT_PRIVILEGE,
    QUERY_CANCELED,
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
    left_behind = json.dumps({"sub": str(world.a.user_id), "role": "service_role"})
    with raw_connection(fresh_database) as connection, connection.begin():
        connection.execute(
            text(
                "select set_config('request.jwt.claim.sub', :sub, false), "
                "set_config('request.jwt.claim.role', 'service_role', false), "
                "set_config('request.jwt.claims', :claims, false)"
            ),
            {"sub": str(world.a.user_id), "claims": left_behind},
        )
        connection.execute(text("set role authenticated"))
        stale = connection.execute(WHO_AND_ROLE).one()
    assert stale[0] == str(world.a.user_id), "The left-behind user was not in effect"
    assert stale[1] == "service_role", "The left-behind role was not in effect"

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


CURRENT_ROLE = text("select current_user, session_user, pg_backend_pid()")
SET_ROLE_LOCALLY = text("select set_config('role', :role, true)")


@pytest.mark.parametrize("finish", ["commit", "rollback"])
def test_a_role_set_with_set_config_ends_with_the_transaction_like_set_local_role(
    fresh_database: Database, finish: str
) -> None:
    with raw_connection(fresh_database) as connection:
        with connection.begin():
            connection.execute(SET_ROLE_LOCALLY, {"role": "authenticated"})
            inside = connection.execute(CURRENT_ROLE).one()
            if finish == "rollback":
                connection.rollback()
        with connection.begin():
            after = connection.execute(CURRENT_ROLE).one()

    assert inside[:2] == ("authenticated", "app_api")
    assert after[:2] == ("app_api", "app_api")
    assert after[2] == inside[2], (
        "A different connection was used, so nothing was proven"
    )


@pytest.mark.parametrize("role", ["anon", "service_role", "postgres", "supabase_admin"])
def test_set_config_cannot_switch_to_a_role_app_api_may_not_use(
    database: Database, world: World, role: str
) -> None:
    with pytest.raises(DBAPIError) as caught, raw_connection(database) as connection:
        connection.execute(SET_ROLE_LOCALLY, {"role": role})

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


def test_each_transaction_has_a_statement_timeout_that_ends_with_it(
    fresh_database: Database, world: World
) -> None:
    with raw_connection(fresh_database) as connection, connection.begin():
        before = connection.execute(text("show statement_timeout")).scalar_one()
        pid = connection.execute(text("select pg_backend_pid()")).scalar_one()

    with fresh_database.transaction(world.a.user_id) as session:
        inside = session.execute(text("show statement_timeout")).scalar_one()
    with raw_connection(fresh_database) as connection, connection.begin():
        after = connection.execute(text("show statement_timeout")).scalar_one()
        same_connection = connection.execute(
            text("select pg_backend_pid()")
        ).scalar_one()

    assert same_connection == pid, (
        "A different connection was used, so nothing was proven"
    )
    assert inside == "10s"
    assert after == before


def test_a_statement_that_runs_too_long_is_cancelled(
    fresh_database: Database, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.db.STATEMENT_TIMEOUT_MS", 300)
    started = time.monotonic()

    with (
        pytest.raises(DBAPIError) as caught,
        fresh_database.transaction(world.a.user_id) as session,
    ):
        session.execute(text("select pg_sleep(5)"))

    assert pg_error(caught.value)["C"] == QUERY_CANCELED
    assert time.monotonic() - started < 3


def test_a_connection_the_server_closed_is_replaced_instead_of_failing_a_request(
    fresh_database: Database, world: World, admin_engine: Engine
) -> None:
    with fresh_database.transaction(world.a.user_id) as session:
        old_pid = session.execute(text("select pg_backend_pid()")).scalar_one()
    with admin_engine.begin() as admin:
        admin.execute(text("select pg_terminate_backend(:pid)"), {"pid": old_pid})

    with fresh_database.transaction(world.a.user_id) as session:
        new_pid = session.execute(text("select pg_backend_pid()")).scalar_one()
        owners = set(session.scalars(select(table("games").c.user_id)))

    assert new_pid != old_pid
    assert owners == {world.a.user_id}


def setups_run(database: Database) -> list[str]:
    seen: list[str] = []

    def record(
        _connection: Connection, _cursor: object, statement: str, *_rest: object
    ) -> None:
        if "set_config('role'" in statement:
            seen.append(statement)

    event.listen(database._engine, "before_cursor_execute", record)
    return seen


def kill(admin_engine: Engine, pid: int) -> None:
    with admin_engine.begin() as admin:
        admin.execute(text("select pg_terminate_backend(:pid)"), {"pid": pid})


def test_a_closed_connection_is_found_by_the_first_statement_and_retried_once(
    fresh_database: Database, world: World, admin_engine: Engine
) -> None:
    setups = setups_run(fresh_database)
    with fresh_database.transaction(world.a.user_id) as session:
        old_pid = session.execute(text("select pg_backend_pid()")).scalar_one()
    kill(admin_engine, old_pid)

    with fresh_database.transaction(world.a.user_id) as session:
        new_pid = session.execute(text("select pg_backend_pid()")).scalar_one()

    assert new_pid != old_pid
    assert len(setups) == 3


def test_a_connection_closed_after_the_work_began_is_not_retried(
    fresh_database: Database, world: World, admin_engine: Engine
) -> None:
    setups = setups_run(fresh_database)
    with (
        pytest.raises(DBAPIError),
        fresh_database.transaction(world.a.user_id) as session,
    ):
        pid = session.execute(text("select pg_backend_pid()")).scalar_one()
        kill(admin_engine, pid)
        session.execute(text("select 1"))

    assert len(setups) == 1
    with fresh_database.transaction(world.a.user_id) as session:
        assert session.execute(text("select auth.uid()::text")).scalar_one() == str(
            world.a.user_id
        )


def test_sqlalchemy_logs_no_parameter_values_even_when_its_logging_is_on(
    fresh_database: Database, world: World, caplog: pytest.LogCaptureFixture
) -> None:
    canary = "canary-0d47b"
    engine_logger = logging.getLogger("sqlalchemy.engine")
    previous = engine_logger.level
    engine_logger.setLevel(logging.INFO)
    try:
        with caplog.at_level(logging.INFO, logger="sqlalchemy.engine"):
            with fresh_database.transaction(world.a.user_id) as session:
                session.execute(text("select cast(:value as text)"), {"value": canary})
    finally:
        engine_logger.setLevel(previous)

    assert "select cast(" in caplog.text, (
        "SQLAlchemy logged nothing, so nothing was proven"
    )
    assert canary not in caplog.text
    assert str(world.a.user_id) not in caplog.text
