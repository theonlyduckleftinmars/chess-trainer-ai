import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.db import Database
from app.models import Base
from stack_tests.data import (
    INSUFFICIENT_PRIVILEGE,
    TABLES,
    UPDATABLE_COLUMNS,
    World,
    key_column,
    pg_error,
    table,
)

UNGRANTED_COLUMNS = [
    (t.name, c.name)
    for t in Base.metadata.sorted_tables
    for c in t.columns
    if c.name not in UPDATABLE_COLUMNS[t.name]
]
GRANTED_COLUMNS = [
    (name, column) for name in TABLES for column in sorted(UPDATABLE_COLUMNS[name])
]
FORBIDDEN_STATEMENTS = [
    "create table public.evil (id integer)",
    "drop table public.games",
    "alter table public.games disable row level security",
    "alter table public.games add column evil text",
    "create policy evil on public.games using (true)",
    "select * from auth.users",
    "insert into auth.users (id) values (gen_random_uuid())",
    "delete from auth.users",
    "update auth.users set email = 'evil@example.com'",
]


@pytest.mark.parametrize(("name", "column"), UNGRANTED_COLUMNS)
def test_a_user_cannot_update_a_column_that_is_not_granted(
    database: Database, world: World, name: str, column: str
) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(
            update(table(name))
            .where(key_column(name) == world.a.ids()[name])
            .values({column: table(name).c[column]})
        )

    error = pg_error(caught.value)
    assert error["C"] == INSUFFICIENT_PRIVILEGE
    assert "permission denied for table" in error["M"]


@pytest.mark.parametrize(("name", "column"), GRANTED_COLUMNS)
def test_a_user_can_update_a_granted_column_of_their_own_row(
    database: Database, world: World, name: str, column: str
) -> None:
    with database.transaction(world.a.user_id) as session:
        updated = session.execute(
            update(table(name))
            .where(key_column(name) == world.a.ids()[name])
            .values({column: table(name).c[column]})
            .returning(key_column(name))
        ).all()

    assert len(updated) == 1


@pytest.mark.parametrize("name", TABLES)
def test_a_user_cannot_truncate_a_table(
    database: Database, world: World, name: str
) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(text(f"truncate table public.{name}"))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE
    with database.transaction(world.a.user_id) as session:
        assert session.execute(select(table(name))).all()


@pytest.mark.parametrize("name", TABLES)
def test_app_api_cannot_truncate_a_table_without_the_user_role(
    database: Database, world: World, name: str
) -> None:
    with pytest.raises(DBAPIError) as caught, database._engine.connect() as connection:
        connection.execute(text(f"truncate table public.{name}"))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


@pytest.mark.parametrize("statement", FORBIDDEN_STATEMENTS)
def test_a_user_cannot_change_the_schema_or_touch_the_auth_tables(
    database: Database, world: World, statement: str
) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(text(statement))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


def test_a_user_cannot_pass_on_a_privilege(database: Database, world: World) -> None:
    with database.transaction(world.a.user_id) as session:
        session.execute(text("grant select on public.games to anon"))
        anon_can_read = session.execute(
            text("select has_table_privilege('anon', 'public.games', 'select')")
        ).scalar_one()

    assert anon_can_read is False
