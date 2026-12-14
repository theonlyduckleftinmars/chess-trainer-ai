from collections.abc import Callable
from uuid import UUID

import pytest
from sqlalchemy import Engine, delete, func, insert, select, text
from sqlalchemy.exc import DBAPIError

from app.db import Database
from stack_tests.data import (
    FIRST_SITE,
    FOREIGN_KEY_VIOLATION,
    GAME_KEYED,
    INSUFFICIENT_PRIVILEGE,
    SECOND_SITE,
    TABLES,
    Seeded,
    pg_error,
    seed,
    table,
    valid_values,
)

DELETE_ACCOUNT = text("select private.delete_my_account()")


def seed_both_sites(database: Database, user_id: UUID) -> tuple[Seeded, Seeded]:
    return (
        seed(database, user_id, FIRST_SITE),
        seed(database, user_id, SECOND_SITE),
    )


def count(engine: Engine, name: str, user_id: UUID) -> int:
    with engine.connect() as connection:
        return connection.execute(
            select(func.count())
            .select_from(table(name))
            .where(table(name).c.user_id == user_id)
        ).scalar_one()


def users_in_auth(admin_engine: Engine, user_id: UUID) -> int:
    with admin_engine.connect() as connection:
        found = connection.execute(
            text("select count(*) from auth.users where id = :id"), {"id": user_id}
        ).scalar_one()
    return int(found)


def test_unlinking_an_account_removes_that_sites_games_and_reviews_only(
    database: Database, admin_engine: Engine, new_user: Callable[[], UUID]
) -> None:
    user_id, bystander = new_user(), new_user()
    first, second = seed_both_sites(database, user_id)
    seed_both_sites(database, bystander)
    bystander_before = {name: count(admin_engine, name, bystander) for name in TABLES}
    games, analyses = table("games"), table("analyses")
    explanations, puzzles = table("explanations"), table("puzzle_progress")
    ratings = table("account_ratings")

    with database.transaction(user_id) as session:
        removed = session.execute(
            delete(table("chess_accounts"))
            .where(table("chess_accounts").c.site == FIRST_SITE)
            .returning(table("chess_accounts").c.id)
        ).all()

    assert len(removed) == 1
    with admin_engine.connect() as connection:
        game_ids = set(
            connection.execute(
                select(games.c.id).where(games.c.user_id == user_id)
            ).scalars()
        )
        analysis_ids = set(
            connection.execute(
                select(analyses.c.game_id).where(analyses.c.user_id == user_id)
            ).scalars()
        )
        explanation_ids = set(
            connection.execute(
                select(explanations.c.game_id).where(explanations.c.user_id == user_id)
            ).scalars()
        )
        puzzle_ids = set(
            connection.execute(
                select(puzzles.c.game_id).where(puzzles.c.user_id == user_id)
            ).scalars()
        )
    with admin_engine.connect() as connection:
        rated_sites = set(
            connection.execute(
                select(ratings.c.site).where(ratings.c.user_id == user_id)
            ).scalars()
        )
    assert rated_sites == {SECOND_SITE}
    assert game_ids == {second.game_id, second.spare_game_id}
    assert analysis_ids == explanation_ids == puzzle_ids == {second.game_id}
    assert first.game_id not in game_ids | analysis_ids | explanation_ids | puzzle_ids
    assert count(admin_engine, "board_vision_progress", user_id) == 2
    bystander_after = {name: count(admin_engine, name, bystander) for name in TABLES}
    assert bystander_after == bystander_before


def test_deleting_a_game_removes_its_puzzle_rows_and_only_those(
    database: Database, admin_engine: Engine, new_user: Callable[[], UUID]
) -> None:
    user_id, bystander = new_user(), new_user()
    seeded = seed(database, user_id)
    seed(database, bystander)
    puzzles = table("puzzle_progress")
    with database.transaction(user_id) as session:
        session.execute(
            insert(puzzles).values(
                **valid_values("puzzle_progress", user_id, game_id=seeded.spare_game_id)
            )
        )
    assert count(admin_engine, "puzzle_progress", user_id) == 2
    bystander_before = count(admin_engine, "puzzle_progress", bystander)

    with database.transaction(user_id) as session:
        deleted = session.execute(
            delete(table("games"))
            .where(table("games").c.id == seeded.game_id)
            .returning(table("games").c.id)
        ).all()

    assert len(deleted) == 1
    with admin_engine.connect() as connection:
        left = set(
            connection.execute(
                select(puzzles.c.game_id).where(puzzles.c.user_id == user_id)
            ).scalars()
        )
    assert left == {seeded.spare_game_id}
    assert count(admin_engine, "puzzle_progress", bystander) == bystander_before == 1


def test_deleting_an_account_removes_all_of_its_rows_and_nobody_elses(
    database: Database, admin_engine: Engine, new_user: Callable[[], UUID]
) -> None:
    leaving, staying = new_user(), new_user()
    seed_both_sites(database, leaving)
    seed_both_sites(database, staying)
    before = {name: count(admin_engine, name, staying) for name in TABLES}
    assert all(count(admin_engine, name, leaving) > 0 for name in TABLES)

    with database.transaction(leaving) as session:
        session.execute(DELETE_ACCOUNT)

    assert {
        name: count(admin_engine, name, leaving) for name in TABLES
    } == dict.fromkeys(TABLES, 0)
    assert users_in_auth(admin_engine, leaving) == 0
    assert {name: count(admin_engine, name, staying) for name in TABLES} == before
    assert users_in_auth(admin_engine, staying) == 1


def test_the_deleted_users_unexpired_identity_cannot_create_rows(
    database: Database, admin_engine: Engine, new_user: Callable[[], UUID]
) -> None:
    user_id = new_user()
    seeded = seed(database, user_id)
    with database.transaction(user_id) as session:
        session.execute(DELETE_ACCOUNT)

    for name in TABLES:
        extra = {"game_id": seeded.game_id} if name in GAME_KEYED else {}
        with (
            pytest.raises(DBAPIError) as caught,
            database.transaction(user_id) as session,
        ):
            session.execute(
                insert(table(name)).values(**valid_values(name, user_id, **extra))
            )

        assert pg_error(caught.value)["C"] == FOREIGN_KEY_VIOLATION, name
        assert count(admin_engine, name, user_id) == 0, name


def test_deleting_an_account_that_is_already_gone_changes_nothing(
    database: Database, admin_engine: Engine, new_user: Callable[[], UUID]
) -> None:
    gone, staying = new_user(), new_user()
    seed(database, staying)
    with database.transaction(gone) as session:
        session.execute(DELETE_ACCOUNT)
    before = count(admin_engine, "games", staying)

    with database.transaction(gone) as session:
        session.execute(DELETE_ACCOUNT)

    assert count(admin_engine, "games", staying) == before
    assert users_in_auth(admin_engine, staying) == 1


def test_with_no_user_the_deletion_function_deletes_nobody(
    database: Database, admin_engine: Engine
) -> None:
    with admin_engine.connect() as connection:
        before = connection.execute(
            text("select count(*) from auth.users")
        ).scalar_one()

    with database._engine.connect() as connection, connection.begin():
        connection.execute(text("set local role authenticated"))
        connection.execute(DELETE_ACCOUNT)

    with admin_engine.connect() as connection:
        after = connection.execute(text("select count(*) from auth.users")).scalar_one()
    assert after == before


def test_app_api_cannot_run_the_deletion_function_without_the_user_role(
    database: Database,
) -> None:
    with pytest.raises(DBAPIError) as caught, database._engine.connect() as connection:
        connection.execute(DELETE_ACCOUNT)

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


def test_the_other_sites_goals_and_syncs_stay_when_an_account_is_unlinked(
    database: Database, admin_engine: Engine, new_user: Callable[[], UUID]
) -> None:
    user_id = new_user()
    seed_both_sites(database, user_id)

    with database.transaction(user_id) as session:
        session.execute(
            delete(table("chess_accounts")).where(
                table("chess_accounts").c.site == SECOND_SITE
            )
        )

    assert count(admin_engine, "rating_goals", user_id) == 2
    assert count(admin_engine, "sync_jobs", user_id) == 2
    assert count(admin_engine, "games", user_id) == 2
