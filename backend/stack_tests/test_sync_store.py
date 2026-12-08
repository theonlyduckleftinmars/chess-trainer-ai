from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import Engine, insert, select

from app.db import Database
from app.game_check import ImportedGame
from app.sync_store import AccountGone, SyncGone, SyncStore
from app.vocab import Site
from stack_tests.data import table
from stack_tests.sync_helpers import (
    add_sync,
    games_of,
    imported_game,
    seed_games,
    sync_row,
)

SITE: Site = "lichess"
START = datetime(2026, 6, 1, tzinfo=UTC)


@pytest.fixture
def store(database: Database) -> SyncStore:
    return SyncStore(database)


@pytest.fixture
def user(new_user: Callable[[], UUID], admin_engine: Engine) -> UUID:
    user_id = new_user()
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("chess_accounts")).values(
                user_id=user_id, site=SITE, username="some_player"
            )
        )
    return user_id


def new_games(
    count: int, first: datetime = START, number: int = 0
) -> list[ImportedGame]:
    return [
        imported_game(number + n, first + timedelta(minutes=n)) for n in range(count)
    ]


def test_a_queued_sync_is_claimed_once_and_only_by_its_owner(
    store: SyncStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "queued")
    stranger = new_user()

    assert store.claim(stranger, sync_id) is None
    assert sync_row(admin_engine, sync_id)["status"] == "queued"
    assert store.claim(user, sync_id) == SITE
    assert sync_row(admin_engine, sync_id)["status"] == "running"
    assert store.claim(user, sync_id) is None


@pytest.mark.parametrize("status", ["running", "done", "failed"])
def test_a_sync_that_is_not_queued_is_not_claimed(
    store: SyncStore, user: UUID, admin_engine: Engine, status: str
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, status)

    assert store.claim(user, sync_id) is None
    assert sync_row(admin_engine, sync_id)["status"] == status


@pytest.mark.parametrize(("age_minutes", "claimed"), [(14, True), (16, False)])
def test_a_queued_sync_that_has_waited_past_the_dead_line_is_not_claimed(
    store: SyncStore,
    user: UUID,
    admin_engine: Engine,
    age_minutes: int,
    claimed: bool,
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "queued", age_minutes)
    before = sync_row(admin_engine, sync_id)

    assert store.claim(user, sync_id) == (SITE if claimed else None)

    after = sync_row(admin_engine, sync_id)
    assert after["status"] == ("running" if claimed else "queued")
    assert claimed or after["updated_at"] == before["updated_at"]


def test_the_username_is_the_users_own_link(
    store: SyncStore, user: UUID, new_user: Callable[[], UUID]
) -> None:
    assert store.username(user, SITE) == "some_player"
    assert store.username(user, "chesscom") is None
    assert store.username(new_user(), SITE) is None


def test_saving_stores_the_games_and_adds_to_the_counts(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")
    before = sync_row(admin_engine, sync_id)

    store.save(user, sync_id, SITE, new_games(3), 2)
    store.save(user, sync_id, SITE, new_games(5, START + timedelta(days=1), 3), 1)

    after = sync_row(admin_engine, sync_id)
    assert (after["imported_count"], after["skipped_count"]) == (8, 3)
    assert after["updated_at"] > before["updated_at"]
    stored = games_of(admin_engine, user)
    assert len(stored) == 8
    sample = next(g for g in stored if g["external_id"] == "made-0")
    assert (sample["site"], sample["time_class"], sample["user_color"]) == (
        SITE,
        "rapid",
        "black",
    )
    assert (sample["result"], sample["user_rating"], sample["moves"]) == (
        "loss",
        1200,
        "e2e4 e7e5 g1f3",
    )
    assert sample["analysis_status"] == "none"


def test_a_game_that_is_already_stored_is_not_stored_or_counted_again(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    first = add_sync(admin_engine, user, SITE, "running")
    store.save(user, first, SITE, new_games(4), 0)
    store.finish(user, first, SITE)
    second = add_sync(admin_engine, user, SITE, "running")

    store.save(user, second, SITE, new_games(6), 0)

    assert sync_row(admin_engine, second)["imported_count"] == 2
    assert len(games_of(admin_engine, user)) == 6


def test_the_same_game_twice_in_one_save_is_stored_once(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")
    games = new_games(2)

    store.save(user, sync_id, SITE, [*games, *games], 0)

    assert sync_row(admin_engine, sync_id)["imported_count"] == 2
    assert len(games_of(admin_engine, user)) == 2


def test_a_page_with_no_valid_games_only_adds_to_the_skipped_count(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.save(user, sync_id, SITE, [], 7)

    row = sync_row(admin_engine, sync_id)
    assert (row["imported_count"], row["skipped_count"]) == (0, 7)
    assert games_of(admin_engine, user) == []


def test_only_500_games_are_kept_and_the_oldest_go_first(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_games(admin_engine, user, SITE, 498, START - timedelta(days=30))
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.save(user, sync_id, SITE, new_games(5), 0)

    kept = games_of(admin_engine, user)
    ids = {g["external_id"] for g in kept}
    assert len(kept) == 500
    assert {f"made-{n}" for n in range(5)} <= ids
    assert {"seed-0", "seed-1", "seed-2"}.isdisjoint(ids)
    assert "seed-3" in ids
    assert sync_row(admin_engine, sync_id)["imported_count"] == 5


def test_games_older_than_the_500_kept_are_dropped_and_not_counted(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_games(admin_engine, user, SITE, 500, START + timedelta(days=30))
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.save(user, sync_id, SITE, new_games(3), 0)

    kept = games_of(admin_engine, user)
    assert len(kept) == 500
    assert all(g["external_id"].startswith("seed-") for g in kept)
    assert sync_row(admin_engine, sync_id)["imported_count"] == 0


def test_the_limit_is_per_user(
    store: SyncStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    other = new_user()
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("chess_accounts")).values(
                user_id=other, site=SITE, username="someone_else"
            )
        )
    seed_games(admin_engine, other, SITE, 500, START - timedelta(days=30))
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.save(user, sync_id, SITE, new_games(3), 0)

    assert len(games_of(admin_engine, other)) == 500
    assert len(games_of(admin_engine, user)) == 3


@pytest.mark.parametrize("status", ["queued", "done", "failed"])
def test_a_sync_that_is_not_running_stops_the_save_and_stores_nothing(
    store: SyncStore, user: UUID, admin_engine: Engine, status: str
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, status)

    with pytest.raises(SyncGone):
        store.save(user, sync_id, SITE, new_games(3), 1)

    assert games_of(admin_engine, user) == []
    assert sync_row(admin_engine, sync_id)["skipped_count"] == 0


def test_a_save_for_someone_elses_sync_stops_and_stores_nothing(
    store: SyncStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    stranger = new_user()
    sync_id = add_sync(admin_engine, user, SITE, "running")

    with pytest.raises((SyncGone, AccountGone)):
        store.save(stranger, sync_id, SITE, new_games(3), 1)

    assert games_of(admin_engine, user) == []
    assert games_of(admin_engine, stranger) == []
    assert sync_row(admin_engine, sync_id)["skipped_count"] == 0


def test_a_save_after_the_account_was_unlinked_says_so_and_stores_nothing(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        connection.execute(accounts.delete().where(accounts.c.user_id == user))

    with pytest.raises(AccountGone):
        store.save(user, sync_id, SITE, new_games(3), 1)

    assert games_of(admin_engine, user) == []
    assert sync_row(admin_engine, sync_id)["imported_count"] == 0


def test_finishing_marks_the_sync_done_and_stamps_the_account(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.finish(user, sync_id, SITE)

    assert sync_row(admin_engine, sync_id)["status"] == "done"
    accounts = table("chess_accounts")
    with admin_engine.connect() as connection:
        stamped = connection.execute(
            select(accounts.c.last_synced_at).where(accounts.c.user_id == user)
        ).scalar_one()
    assert stamped is not None
    with pytest.raises(SyncGone):
        store.finish(user, sync_id, SITE)


def test_failing_records_the_code_and_leaves_a_finished_sync_alone(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    running = add_sync(admin_engine, user, SITE, "running")
    done = add_sync(admin_engine, user, SITE, "done")

    store.fail(user, running, "site_busy")
    store.fail(user, done, "site_busy")

    failed = sync_row(admin_engine, running)
    assert (failed["status"], failed["error_code"]) == ("failed", "site_busy")
    untouched = sync_row(admin_engine, done)
    assert (untouched["status"], untouched["error_code"]) == ("done", None)


def test_failing_someone_elses_sync_does_nothing(
    store: SyncStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.fail(new_user(), sync_id, "site_busy")

    assert sync_row(admin_engine, sync_id)["status"] == "running"
