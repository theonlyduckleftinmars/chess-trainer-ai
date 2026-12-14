from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.exc import DBAPIError

from app.db import Database
from stack_tests.data import (
    DELETABLE,
    FIRST_SITE,
    FOREIGN_KEY_VIOLATION,
    GAME_KEYED,
    INSUFFICIENT_PRIVILEGE,
    SECOND_SITE,
    SOME_DAY,
    TABLES,
    UPDATABLE_COLUMNS,
    World,
    key_column,
    pg_error,
    seed,
    table,
    valid_values,
)

CHANGES: dict[str, dict[str, Any]] = {
    "chess_accounts": {"last_synced_at": SOME_DAY, "auto_sync_until": SOME_DAY},
    "account_ratings": {"rating": 2000},
    "rating_goals": {"goal_rating": 2000},
    "games": {
        "analysis_status": "failed",
        "analysis_error": "engine_error",
        "opening_name": "Changed by B",
    },
    "puzzle_progress": {"step": 4, "last_result": "missed"},
    "board_vision_progress": {"state": "mastered", "run": 3, "run_days": 3},
    "sync_jobs": {"imported_count": 7},
    "bot_games": {"error_code": "changed_by_b"},
}
NEW_ROW_FOR_A: dict[str, dict[str, Any]] = {
    "chess_accounts": {"site": SECOND_SITE},
    "account_ratings": {"time_class": "rapid"},
    "rating_goals": {"time_class": "rapid"},
    "games": {},
    "analyses": {},
    "explanations": {},
    "puzzle_progress": {},
    "board_vision_progress": {"item": "a1"},
    "sync_jobs": {},
    "bot_games": {},
}
NO_UPDATE_ATTEMPT = {
    "analyses": {"engine": "Other 1"},
    "explanations": {"text": "Other"},
}
CHANGING = {"rating", "provisional", "updated_at"}
UPDATABLE = [name for name in TABLES if UPDATABLE_COLUMNS[name]]
NOT_UPDATABLE = [name for name in TABLES if not UPDATABLE_COLUMNS[name]]
NOT_DELETABLE = [name for name in TABLES if name not in DELETABLE]


def rows_as(database: Database, user_id: UUID, name: str) -> list[tuple[Any, ...]]:
    with database.transaction(user_id) as session:
        found = session.execute(select(table(name))).all()
    return sorted((tuple(row) for row in found), key=repr)


@pytest.mark.parametrize("name", TABLES)
def test_user_b_reads_only_their_own_rows(
    database: Database, world: World, name: str
) -> None:
    owner = table(name).c.user_id
    with database.transaction(world.b.user_id) as session:
        seen_by_b = set(session.execute(select(owner)).scalars())
        a_rows_seen_by_b = session.execute(
            select(table(name)).where(owner == world.a.user_id)
        ).all()
    with database.transaction(world.a.user_id) as session:
        seen_by_a = set(session.execute(select(owner)).scalars())

    assert seen_by_a == {world.a.user_id}, "User A should see their own rows"
    assert seen_by_b == {world.b.user_id}
    assert a_rows_seen_by_b == []


@pytest.mark.parametrize("name", TABLES)
def test_user_b_cannot_insert_a_row_for_user_a(
    database: Database, world: World, name: str
) -> None:
    extra = {**NEW_ROW_FOR_A[name]}
    if name in GAME_KEYED:
        extra["game_id"] = world.a.spare_game_id
    before = rows_as(database, world.a.user_id, name)

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.b.user_id) as session,
    ):
        session.execute(
            insert(table(name))
            .values(**valid_values(name, world.a.user_id, **extra))
            .inline()
        )

    error = pg_error(caught.value)
    assert error["C"] == INSUFFICIENT_PRIVILEGE
    assert "row-level security" in error["M"]
    assert rows_as(database, world.a.user_id, name) == before


@pytest.mark.parametrize("name", UPDATABLE)
def test_user_b_cannot_change_user_a_rows(
    database: Database, world: World, name: str
) -> None:
    before = rows_as(database, world.a.user_id, name)

    with database.transaction(world.b.user_id) as session:
        changed = [
            len(
                session.execute(
                    update(table(name))
                    .where(condition)
                    .values(**CHANGES[name])
                    .returning(key_column(name))
                ).all()
            )
            for condition in (
                key_column(name) == world.a.ids()[name],
                table(name).c.user_id == world.a.user_id,
            )
        ]

    assert changed == [0, 0]
    assert rows_as(database, world.a.user_id, name) == before


@pytest.mark.parametrize("name", NOT_UPDATABLE)
def test_nobody_can_change_rows_of_a_table_with_no_update_grant(
    database: Database, world: World, name: str
) -> None:
    before = rows_as(database, world.a.user_id, name)

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(update(table(name)).values(**NO_UPDATE_ATTEMPT[name]))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE
    assert rows_as(database, world.a.user_id, name) == before


@pytest.mark.parametrize("name", sorted(DELETABLE))
def test_user_b_cannot_delete_user_a_rows(
    database: Database, world: World, name: str
) -> None:
    before = rows_as(database, world.a.user_id, name)

    with database.transaction(world.b.user_id) as session:
        deleted = [
            len(
                session.execute(
                    delete(table(name)).where(condition).returning(key_column(name))
                ).all()
            )
            for condition in (
                key_column(name) == world.a.ids()[name],
                table(name).c.user_id == world.a.user_id,
            )
        ]

    assert deleted == [0, 0]
    assert rows_as(database, world.a.user_id, name) == before


@pytest.mark.parametrize("name", sorted(DELETABLE))
def test_a_user_can_delete_their_own_rows(
    database: Database, new_user: Callable[[], UUID], name: str
) -> None:
    seeded = seed(database, new_user())

    with database.transaction(seeded.user_id) as session:
        deleted = session.execute(
            delete(table(name))
            .where(key_column(name) == seeded.ids()[name])
            .returning(key_column(name))
        ).all()

    assert len(deleted) == 1


@pytest.mark.parametrize("name", NOT_DELETABLE)
def test_nobody_can_delete_rows_of_a_table_with_no_delete_grant(
    database: Database, world: World, name: str
) -> None:
    before = rows_as(database, world.a.user_id, name)

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.a.user_id) as session,
    ):
        session.execute(delete(table(name)))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE
    assert rows_as(database, world.a.user_id, name) == before


@pytest.mark.parametrize("name", GAME_KEYED)
def test_user_b_cannot_attach_a_row_to_user_a_game(
    database: Database, world: World, name: str
) -> None:
    before = rows_as(database, world.a.user_id, name)

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.b.user_id) as session,
    ):
        session.execute(
            insert(table(name)).values(
                **valid_values(name, world.b.user_id, game_id=world.a.spare_game_id)
            )
        )

    error = pg_error(caught.value)
    assert error["C"] == FOREIGN_KEY_VIOLATION
    assert error["n"] == f"{name}_game_id_user_id_fkey"
    assert rows_as(database, world.a.user_id, name) == before


def test_user_b_cannot_attach_a_game_to_user_a_chess_account(
    database: Database, world: World
) -> None:
    assert (world.a.site, world.b.site) == (FIRST_SITE, SECOND_SITE)
    before = rows_as(database, world.a.user_id, "games")

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.b.user_id) as session,
    ):
        session.execute(
            insert(table("games")).values(
                **valid_values("games", world.b.user_id, site=world.a.site)
            )
        )

    error = pg_error(caught.value)
    assert error["C"] == FOREIGN_KEY_VIOLATION
    assert error["n"] == "games_user_id_site_fkey"
    assert rows_as(database, world.a.user_id, "games") == before


def test_user_b_cannot_attach_a_rating_to_user_a_chess_account(
    database: Database, world: World
) -> None:
    before = rows_as(database, world.a.user_id, "account_ratings")

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.b.user_id) as session,
    ):
        session.execute(
            insert(table("account_ratings")).values(
                **valid_values("account_ratings", world.b.user_id, site=world.a.site)
            )
        )

    error = pg_error(caught.value)
    assert error["C"] == FOREIGN_KEY_VIOLATION
    assert error["n"] == "account_ratings_user_id_site_fkey"
    assert rows_as(database, world.a.user_id, "account_ratings") == before


def test_a_user_can_upsert_onto_their_own_rating_and_it_changes_only_the_three_columns(
    database: Database, new_user: Callable[[], UUID]
) -> None:
    seeded = seed(database, new_user())
    ratings = table("account_ratings")
    new = upsert(ratings).values(
        **valid_values("account_ratings", seeded.user_id, site=seeded.site, rating=1999)
    )

    def row() -> dict[str, Any]:
        with database.transaction(seeded.user_id) as session:
            return dict(session.execute(select(ratings)).mappings().one())

    before = row()
    with database.transaction(seeded.user_id) as session:
        session.execute(
            new.on_conflict_do_update(
                index_elements=[
                    ratings.c.user_id,
                    ratings.c.site,
                    ratings.c.time_class,
                ],
                set_={
                    "rating": new.excluded.rating,
                    "provisional": new.excluded.provisional,
                    "updated_at": func.now(),
                },
            )
        )

    after = row()
    assert after["rating"] == 1999
    assert after["updated_at"] > before["updated_at"]
    assert {k: v for k, v in after.items() if k not in CHANGING} == {
        k: v for k, v in before.items() if k not in CHANGING
    }


def test_user_b_cannot_upsert_onto_user_a_rating(
    database: Database, world: World
) -> None:
    before = rows_as(database, world.a.user_id, "account_ratings")
    ratings = table("account_ratings")
    new = upsert(ratings).values(
        **valid_values(
            "account_ratings", world.a.user_id, site=world.a.site, rating=100
        )
    )

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.b.user_id) as session,
    ):
        session.execute(
            new.on_conflict_do_update(
                index_elements=[
                    ratings.c.user_id,
                    ratings.c.site,
                    ratings.c.time_class,
                ],
                set_={"rating": new.excluded.rating},
            )
        )

    error = pg_error(caught.value)
    assert error["C"] == INSUFFICIENT_PRIVILEGE
    assert "row-level security" in error["M"]
    assert rows_as(database, world.a.user_id, "account_ratings") == before


def upsert_puzzle(user_id: UUID, game_id: UUID, filtered: bool, **changes: Any) -> Any:
    puzzles = table("puzzle_progress")
    return (
        upsert(puzzles)
        .values(**valid_values("puzzle_progress", user_id, game_id=game_id))
        .on_conflict_do_update(
            index_elements=[puzzles.c.game_id, puzzles.c.half_move],
            set_=changes,
            where=puzzles.c.user_id == user_id if filtered else None,
        )
    )


@pytest.mark.parametrize("filtered", [True, False])
def test_a_user_can_upsert_onto_their_own_puzzle_key_and_it_changes_only_the_schedule(
    database: Database, new_user: Callable[[], UUID], filtered: bool
) -> None:
    seeded = seed(database, new_user())
    puzzles = table("puzzle_progress")
    changes = {"step": 3, "due_at": SOME_DAY, "last_result": "missed"}

    def row() -> dict[str, Any]:
        with database.transaction(seeded.user_id) as session:
            return dict(session.execute(select(puzzles)).mappings().one())

    before = row()

    with database.transaction(seeded.user_id) as session:
        session.execute(
            upsert_puzzle(seeded.user_id, seeded.game_id, filtered, **changes)
        )

    after = row()
    assert after != before
    assert after == {**before, **changes}


@pytest.mark.parametrize("filtered", [True, False])
def test_user_b_cannot_upsert_onto_user_a_puzzle_key(
    database: Database, world: World, filtered: bool
) -> None:
    before = rows_as(database, world.a.user_id, "puzzle_progress")

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(world.b.user_id) as session,
    ):
        session.execute(
            upsert_puzzle(
                world.b.user_id,
                world.a.game_id,
                filtered,
                step=4,
                last_result="missed",
            )
        )

    error = pg_error(caught.value)
    assert error["C"] == INSUFFICIENT_PRIVILEGE
    assert "row-level security" in error["M"]
    assert rows_as(database, world.a.user_id, "puzzle_progress") == before
