from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Engine, func, insert, select, update
from sqlalchemy.exc import DBAPIError

from app.db import Database
from app.game_check import ImportedGame
from app.logs import FOREIGN_KEY_VIOLATION, sqlstate
from app.openings import tag_game
from app.ratings import SiteRating
from app.sync_store import AccountGone, AccountNotVerified, SyncGone, SyncStore
from app.vocab import Site
from stack_tests.data import table, valid_values
from stack_tests.people import wipe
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
def user(new_user: Callable[[], UUID], admin_engine: Engine) -> Iterator[UUID]:
    user_id = new_user()
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("chess_accounts")).values(
                user_id=user_id,
                site=SITE,
                username="some_player",
                verified_at=func.now(),
            )
        )
    yield user_id
    wipe(admin_engine, user_id)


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


def test_an_unverified_lichess_link_is_refused_and_an_unverified_chesscom_link_is_not(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        connection.execute(
            insert(accounts).values(
                user_id=user, site="chesscom", username="some_player"
            )
        )
        connection.execute(
            update(accounts)
            .where(accounts.c.user_id == user, accounts.c.site == SITE)
            .values(verified_at=None)
        )

    with pytest.raises(AccountNotVerified):
        store.username(user, SITE)
    assert store.username(user, "chesscom") == "some_player"


def test_the_last_sync_is_the_users_own_and_never_another_users(
    store: SyncStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    stranger = new_user()
    assert store.last_synced_at(user, SITE) is None
    when = datetime(2026, 12, 8, 9, 30, tzinfo=UTC)
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        connection.execute(
            update(accounts)
            .where(accounts.c.user_id == user)
            .values(last_synced_at=when)
        )

    assert store.last_synced_at(user, SITE) == when
    assert store.last_synced_at(user, "chesscom") is None
    assert store.last_synced_at(stranger, SITE) is None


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


def test_a_dropped_game_takes_its_puzzle_rows_and_a_kept_game_keeps_them(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_games(admin_engine, user, SITE, 498, START - timedelta(days=30))
    by_name = {g["external_id"]: g["id"] for g in games_of(admin_engine, user)}
    puzzles = table("puzzle_progress")
    with admin_engine.begin() as connection:
        connection.execute(
            insert(puzzles),
            [
                valid_values("puzzle_progress", user, game_id=by_name[name])
                for name in ("seed-0", "seed-3")
            ],
        )
    sync_id = add_sync(admin_engine, user, SITE, "running")

    store.save(user, sync_id, SITE, new_games(5), 0)

    with admin_engine.connect() as connection:
        kept = set(connection.execute(select(puzzles.c.game_id)).scalars())
    assert by_name["seed-3"] in kept
    assert by_name["seed-0"] not in kept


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


def switch_on(admin_engine: Engine, user_id: UUID) -> None:
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        connection.execute(
            update(accounts)
            .where(accounts.c.user_id == user_id)
            .values(auto_sync_until=datetime(2099, 1, 1, tzinfo=UTC))
        )


def auto_sync_of(admin_engine: Engine, user_id: UUID) -> datetime | None:
    accounts = table("chess_accounts")
    with admin_engine.connect() as connection:
        value: datetime | None = connection.execute(
            select(accounts.c.auto_sync_until).where(accounts.c.user_id == user_id)
        ).scalar_one()
    return value


def test_failing_with_a_site_switches_off_that_users_account_in_the_same_step(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    running = add_sync(admin_engine, user, SITE, "running")
    switch_on(admin_engine, user)

    store.fail(user, running, "unknown_username", SITE)

    failed = sync_row(admin_engine, running)
    assert (failed["status"], failed["error_code"]) == ("failed", "unknown_username")
    assert auto_sync_of(admin_engine, user) is None


def test_failing_without_a_site_leaves_auto_sync_on(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    running = add_sync(admin_engine, user, SITE, "running")
    switch_on(admin_engine, user)

    store.fail(user, running, "site_busy")

    assert auto_sync_of(admin_engine, user) is not None


def test_switching_off_in_the_name_of_another_user_changes_nobody_elses_account(
    store: SyncStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    stranger = new_user()
    running = add_sync(admin_engine, user, SITE, "running")
    switch_on(admin_engine, user)

    store.fail(stranger, running, "unknown_username", SITE)

    assert sync_row(admin_engine, running)["status"] == "running"
    assert auto_sync_of(admin_engine, user) is not None


TAG_COLUMNS = ("opening_eco", "opening_name", "book_exit_ply", "book_exit_by")


def tags_of(game: Any) -> dict[str, Any]:
    return {name: game[name] for name in TAG_COLUMNS}


def untagged_by(admin_engine: Engine, user_id: UUID) -> int:
    return sum(g["opening_name"] is None for g in games_of(admin_engine, user_id))


def test_each_game_is_saved_with_the_opening_and_book_exit_the_lookup_gives(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    sync_id = add_sync(admin_engine, user, SITE, "running")
    moves = ("e2e4 e7e5 g1f3 b8c6 f1b5 a7a6", "e2e4 b7b5", "g2g4")
    games = [
        replace(imported_game(n, START + timedelta(minutes=n)), moves=m)
        for n, m in enumerate(moves)
    ]

    store.save(user, sync_id, SITE, games, 0)

    stored = {g["moves"]: g for g in games_of(admin_engine, user)}
    assert len(stored) == 3
    for game in stored.values():
        assert tags_of(game) == tag_game(game["moves"], game["user_color"])._asdict()
    assert stored["e2e4 e7e5 g1f3 b8c6 f1b5 a7a6"]["opening_name"] == (
        "Ruy Lopez: Morphy Defense"
    )
    assert stored["e2e4 b7b5"]["book_exit_ply"] == 2
    assert stored["e2e4 b7b5"]["book_exit_by"] == "user"


def seed_untagged(
    admin_engine: Engine, user_id: UUID, count: int, prefix: str = "old"
) -> None:
    seed_games(admin_engine, user_id, SITE, count, START, prefix)


def test_tagging_labels_the_games_that_have_no_opening_and_no_others(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_untagged(admin_engine, user, 3)
    games = table("games")
    kept = {
        "opening_eco": "A00",
        "opening_name": "Kept as it was",
        "book_exit_ply": 3,
        "book_exit_by": "opponent",
    }
    with admin_engine.begin() as connection:
        connection.execute(
            update(games)
            .where(games.c.user_id == user, games.c.external_id == "old-0")
            .values(**kept)
        )

    store.tag_untagged(user)

    stored = {g["external_id"]: g for g in games_of(admin_engine, user)}
    assert tags_of(stored["old-0"]) == kept
    expected = tag_game(stored["old-1"]["moves"], stored["old-1"]["user_color"])
    for name in ("old-1", "old-2"):
        assert tags_of(stored[name]) == expected._asdict()
    assert untagged_by(admin_engine, user) == 0


def test_tagging_touches_only_the_users_own_games(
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
    seed_untagged(admin_engine, user, 2)
    seed_untagged(admin_engine, other, 2)

    store.tag_untagged(user)

    assert untagged_by(admin_engine, user) == 0
    assert untagged_by(admin_engine, other) == 2
    store.tag_untagged(other)
    assert untagged_by(admin_engine, other) == 0


def test_tagging_twice_changes_nothing_the_second_time(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_untagged(admin_engine, user, 4)
    store.tag_untagged(user)
    first = sorted(games_of(admin_engine, user), key=lambda g: g["external_id"])

    store.tag_untagged(user)

    second = sorted(games_of(admin_engine, user), key=lambda g: g["external_id"])
    assert second == first


def test_a_full_500_games_are_tagged_in_one_call(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_untagged(admin_engine, user, 500)

    store.tag_untagged(user)

    assert untagged_by(admin_engine, user) == 0
    assert len(games_of(admin_engine, user)) == 500


def test_a_stored_game_that_cannot_be_replayed_is_skipped_every_time_and_blocks_nothing(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    seed_untagged(admin_engine, user, 2)
    games = table("games")
    with admin_engine.begin() as connection:
        for name, moves in (("old-0", "e2e5"), ("old-1", "a1a1")):
            connection.execute(
                update(games)
                .where(games.c.user_id == user, games.c.external_id == name)
                .values(moves=moves)
            )
    seed_games(admin_engine, user, SITE, 2, START, "good")

    store.tag_untagged(user)
    store.tag_untagged(user)

    stored = {g["external_id"]: g for g in games_of(admin_engine, user)}
    assert stored["old-0"]["opening_name"] is None
    assert stored["old-1"]["opening_name"] is None
    assert stored["good-0"]["opening_name"] is not None
    assert stored["good-1"]["opening_name"] is not None


RATED = [
    SiteRating("bullet", 1411, False),
    SiteRating("blitz", 1522, True),
    SiteRating("rapid", 1633, False),
]


def stored_ratings(
    admin_engine: Engine, user_id: UUID
) -> dict[tuple[str, str], tuple[int, bool]]:
    ratings = table("account_ratings")
    with admin_engine.connect() as connection:
        return {
            (row.site, row.time_class): (row.rating, row.provisional)
            for row in connection.execute(
                select(ratings).where(ratings.c.user_id == user_id)
            )
        }


def add_goal(
    admin_engine: Engine, user_id: UUID, site: str, time_class: str, current: int
) -> None:
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("rating_goals")).values(
                **valid_values(
                    "rating_goals",
                    user_id,
                    site=site,
                    time_class=time_class,
                    current_rating=current,
                    goal_rating=3000,
                )
            )
        )


def current_ratings(admin_engine: Engine, user_id: UUID) -> dict[tuple[str, str], int]:
    goals = table("rating_goals")
    with admin_engine.connect() as connection:
        return {
            (row.site, row.time_class): row.current_rating
            for row in connection.execute(
                select(goals).where(goals.c.user_id == user_id)
            )
        }


def test_saved_ratings_are_the_users_own_and_one_row_for_each_time_control(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    store.save_ratings(user, SITE, RATED)

    assert stored_ratings(admin_engine, user) == {
        (SITE, "bullet"): (1411, False),
        (SITE, "blitz"): (1522, True),
        (SITE, "rapid"): (1633, False),
    }


def test_saving_again_changes_the_rating_and_the_time_and_adds_no_row(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    ratings = table("account_ratings")
    store.save_ratings(user, SITE, RATED)
    with admin_engine.begin() as connection:
        connection.execute(update(ratings).values(updated_at=START))

    store.save_ratings(
        user, SITE, [SiteRating("blitz", 1544, False), SiteRating("rapid", 1633, False)]
    )

    assert stored_ratings(admin_engine, user) == {
        (SITE, "bullet"): (1411, False),
        (SITE, "blitz"): (1544, False),
        (SITE, "rapid"): (1633, False),
    }
    with admin_engine.connect() as connection:
        touched = {
            row.time_class: row.updated_at > START
            for row in connection.execute(
                select(ratings).where(ratings.c.user_id == user)
            )
        }
    assert touched == {"bullet": False, "blitz": True, "rapid": True}


def test_saving_no_ratings_changes_nothing(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    store.save_ratings(user, SITE, RATED)

    store.save_ratings(user, SITE, [])

    assert len(stored_ratings(admin_engine, user)) == 3


def test_saving_changes_only_the_goals_of_that_site_and_time_control(
    store: SyncStore,
    user: UUID,
    admin_engine: Engine,
    new_user: Callable[[], UUID],
) -> None:
    stranger = new_user()
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("chess_accounts")).values(
                user_id=stranger, site=SITE, username="other_player"
            )
        )
        connection.execute(
            insert(table("chess_accounts")).values(
                user_id=user, site="chesscom", username="some_player"
            )
        )
    for who, site, time_class in (
        (user, SITE, "blitz"),
        (user, SITE, "classical"),
        (user, "chesscom", "blitz"),
        (stranger, SITE, "blitz"),
    ):
        add_goal(admin_engine, who, site, time_class, 900)

    store.save_ratings(user, SITE, RATED)

    assert current_ratings(admin_engine, user) == {
        (SITE, "blitz"): 1522,
        (SITE, "classical"): 900,
        ("chesscom", "blitz"): 900,
    }
    assert current_ratings(admin_engine, stranger) == {(SITE, "blitz"): 900}
    assert stored_ratings(admin_engine, stranger) == {}


def test_a_goal_set_by_hand_takes_the_synced_rating_again_at_the_next_save(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    add_goal(admin_engine, user, SITE, "rapid", 900)
    store.save_ratings(user, SITE, RATED)
    goals = table("rating_goals")
    with admin_engine.begin() as connection:
        connection.execute(update(goals).values(current_rating=1000))

    store.save_ratings(user, SITE, [SiteRating("rapid", 1700, False)])

    assert current_ratings(admin_engine, user) == {(SITE, "rapid"): 1700}


def test_a_synced_rating_at_or_above_the_goal_is_stored_like_any_other(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    add_goal(admin_engine, user, SITE, "rapid", 900)
    goals = table("rating_goals")
    with admin_engine.begin() as connection:
        connection.execute(update(goals).values(goal_rating=1633))

    store.save_ratings(user, SITE, RATED)

    assert current_ratings(admin_engine, user) == {(SITE, "rapid"): 1633}


def test_ratings_for_a_site_that_is_not_linked_are_refused_and_nothing_changes(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    add_goal(admin_engine, user, "chesscom", "blitz", 900)

    with pytest.raises(DBAPIError) as caught:
        store.save_ratings(user, "chesscom", RATED)

    assert sqlstate(caught.value) == FOREIGN_KEY_VIOLATION
    assert stored_ratings(admin_engine, user) == {}
    assert current_ratings(admin_engine, user) == {("chesscom", "blitz"): 900}


def test_ratings_saved_in_the_name_of_a_user_without_the_account_are_refused(
    store: SyncStore,
    user: UUID,
    admin_engine: Engine,
    new_user: Callable[[], UUID],
) -> None:
    stranger = new_user()

    with pytest.raises(DBAPIError):
        store.save_ratings(stranger, SITE, RATED)

    assert stored_ratings(admin_engine, stranger) == {}
    assert stored_ratings(admin_engine, user) == {}


def test_a_rating_out_of_range_is_refused_by_the_database_and_nothing_is_stored(
    store: SyncStore, user: UUID, admin_engine: Engine
) -> None:
    with pytest.raises(DBAPIError):
        store.save_ratings(user, SITE, [*RATED, SiteRating("classical", 3501, False)])

    assert stored_ratings(admin_engine, user) == {}
