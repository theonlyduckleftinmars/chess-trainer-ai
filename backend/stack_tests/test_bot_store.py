from collections.abc import Callable
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, delete

from app import bot_job
from app.bot_games import StartBotGame
from app.bot_games import _begin as begin_bot_game
from app.bot_store import BotGameGone, BotStore, Claimed
from app.db import Database
from app.envelope import ApiError
from app.goals import Goal
from stack_tests.bot_helpers import add_game, game_ids, game_row, set_status
from stack_tests.data import table

FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]
CLAIMED = Claimed("blitz", "chesscom", "white", 1450, 1600, 7)


@pytest.fixture
def store(database: Database) -> BotStore:
    return BotStore(database)


@pytest.fixture
def user(new_user: Callable[[], UUID]) -> UUID:
    return new_user()


@pytest.mark.parametrize(
    ("status", "age", "claimed"),
    [
        ("queued", 0, True),
        ("queued", 14, True),
        ("queued", 16, False),
        ("running", 0, False),
        ("running", 16, False),
        ("done", 0, False),
        ("failed", 0, False),
    ],
)
def test_only_a_queued_game_that_is_not_dead_is_claimed(
    store: BotStore,
    admin_engine: Engine,
    user: UUID,
    status: str,
    age: int,
    claimed: bool,
) -> None:
    game = add_game(admin_engine, user, status, age)

    found = store.claim(user, game)

    assert (found is not None) is claimed
    if claimed:
        assert found == CLAIMED
        assert game_row(admin_engine, game)["status"] == "running"
    else:
        assert game_row(admin_engine, game)["status"] == status


def test_a_game_is_claimed_once(
    store: BotStore, admin_engine: Engine, user: UUID
) -> None:
    game = add_game(admin_engine, user, "queued")

    assert store.claim(user, game) is not None
    assert store.claim(user, game) is None


def test_claiming_moves_the_clock_so_a_running_game_gets_its_full_time(
    store: BotStore, admin_engine: Engine, user: UUID
) -> None:
    game = add_game(admin_engine, user, "queued", age_minutes=10)
    before = game_row(admin_engine, game)["updated_at"]

    store.claim(user, game)

    assert game_row(admin_engine, game)["updated_at"] - before >= timedelta(minutes=9)


def test_saving_stores_the_game_and_clears_nothing_else(
    store: BotStore, admin_engine: Engine, user: UUID
) -> None:
    game = add_game(admin_engine, user, "queued")
    store.claim(user, game)

    store.save(user, game, " ".join(FOOLS_MATE), "black", "checkmate")

    row = game_row(admin_engine, game)
    assert (row["status"], row["moves"], row["result"], row["ending"]) == (
        "done",
        "f2f3 e7e5 g2g4 d8h4",
        "black",
        "checkmate",
    )
    assert row["error_code"] is None
    assert (row["seed"], row["your_rating"], row["goal_rating"]) == (7, 1450, 1600)


@pytest.mark.parametrize("status", ["queued", "done", "failed"])
def test_only_a_running_game_can_be_saved(
    store: BotStore, admin_engine: Engine, user: UUID, status: str
) -> None:
    game = add_game(admin_engine, user, status)

    with pytest.raises(BotGameGone):
        store.save(user, game, "f2f3", "draw", "move_cap")

    assert game_row(admin_engine, game)["moves"] != "f2f3"


def test_a_game_deleted_while_it_runs_cannot_be_saved(
    store: BotStore, admin_engine: Engine, user: UUID
) -> None:
    game = add_game(admin_engine, user, "queued")
    store.claim(user, game)
    games = table("bot_games")
    with admin_engine.begin() as connection:
        connection.execute(delete(games).where(games.c.id == game))

    with pytest.raises(BotGameGone):
        store.save(user, game, "f2f3", "draw", "move_cap")


@pytest.mark.parametrize("status", ["queued", "running"])
def test_failing_marks_an_active_game_with_the_code(
    store: BotStore, admin_engine: Engine, user: UUID, status: str
) -> None:
    game = add_game(admin_engine, user, status)

    store.fail(user, game, "internal_error")

    row = game_row(admin_engine, game)
    assert (row["status"], row["error_code"]) == ("failed", "internal_error")


@pytest.mark.parametrize("status", ["done", "failed"])
def test_a_game_that_is_over_is_left_alone_by_a_late_failure(
    store: BotStore, admin_engine: Engine, user: UUID, status: str
) -> None:
    game = add_game(admin_engine, user, status)
    before = game_row(admin_engine, game)

    store.fail(user, game, "internal_error")

    assert game_row(admin_engine, game) == before


def test_user_b_cannot_claim_save_or_fail_user_as_game(
    store: BotStore,
    admin_engine: Engine,
    new_user: Callable[[], UUID],
) -> None:
    first, second, other = new_user(), new_user(), new_user()
    waiting = add_game(admin_engine, first, "queued")
    running = add_game(admin_engine, second, "running")
    before = (game_row(admin_engine, waiting), game_row(admin_engine, running))

    assert store.claim(other, waiting) is None
    with pytest.raises(BotGameGone):
        store.save(other, running, "f2f3", "draw", "move_cap")
    store.fail(other, waiting, "internal_error")
    store.fail(other, running, "internal_error")

    assert (game_row(admin_engine, waiting), game_row(admin_engine, running)) == before


def test_a_whole_job_plays_replays_and_saves_one_game_as_the_user(
    store: BotStore, admin_engine: Engine, user: UUID
) -> None:
    game = add_game(admin_engine, user, "queued")
    seen: list[Claimed] = []

    def play(claimed: Claimed) -> list[str]:
        seen.append(claimed)
        return FOOLS_MATE

    bot_job.run(game, user, store, play)

    assert seen == [CLAIMED]
    row = game_row(admin_engine, game)
    assert (row["status"], row["result"], row["ending"]) == (
        "done",
        "black",
        "checkmate",
    )


def test_a_job_whose_moves_do_not_replay_stores_no_moves_and_fails_the_game(
    store: BotStore, admin_engine: Engine, user: UUID
) -> None:
    game = add_game(admin_engine, user, "queued")

    bot_job.run(game, user, store, lambda claimed: ["e2e4", "e2e4"])

    row = game_row(admin_engine, game)
    assert (row["status"], row["error_code"], row["moves"]) == (
        "failed",
        "internal_error",
        None,
    )


def test_a_job_for_a_game_that_does_not_exist_does_nothing(store: BotStore) -> None:
    def never(claimed: Claimed) -> list[str]:
        raise AssertionError("played")

    bot_job.run(uuid4(), uuid4(), store, never)


class PlayedBeforeItFails:
    """A queue that takes the job too late: a worker has already played the game."""

    def __init__(self, admin_engine: Engine) -> None:
        self.admin_engine = admin_engine

    def enqueue(self, bot_game_id: UUID, user_id: UUID) -> None:
        set_status(self.admin_engine, bot_game_id, "done")
        raise ConnectionError


def test_a_game_a_worker_finished_is_not_marked_failed_when_the_queue_says_it_failed(
    database: Database, admin_engine: Engine, user: UUID
) -> None:
    body = StartBotGame(site="chesscom", time_class="blitz", your_color="white")
    goal = Goal(
        site="chesscom", time_class="blitz", current_rating=1450, goal_rating=1600
    )

    with pytest.raises(ApiError) as refused:
        begin_bot_game(database, PlayedBeforeItFails(admin_engine), user, body, goal)

    assert refused.value.status_code == 503
    [game_id] = game_ids(admin_engine, user)
    row = game_row(admin_engine, game_id)
    assert (row["status"], row["error_code"], row["ending"]) == (
        "done",
        None,
        "move_cap",
    )
