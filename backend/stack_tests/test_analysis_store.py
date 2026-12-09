from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func

from app.analysis_store import AnalysisStore, Claimed, GameGone
from app.db import Database
from app.evals import Position
from app.human_moves import HUMAN_MOVES, HumanPly
from stack_tests.review_helpers import (
    DROP_OF_TWELVE,
    FOOLS_MATE,
    add_game,
    add_review,
    game_row,
    reviews_of,
    set_game,
)

LINES = [HumanPly(ply=1, buckets=[[("e2e4", 41), ("d2d4", 30)]] * 11)]
POSITIONS = [
    Position(cp=20, best="e2e4"),
    Position(cp=-30, best="e7e5"),
    Position(cp=10, best="g1f3"),
    Position(mate=-1, best="d8h4"),
    Position(end="checkmate"),
]


def claimed_game(drawn: bool = False) -> Claimed:
    return Claimed(FOOLS_MATE, drawn, "white", "chesscom", "rapid", 1000)


@pytest.fixture
def store(database: Database) -> AnalysisStore:
    return AnalysisStore(database)


@pytest.fixture
def user(new_user: Callable[[], UUID]) -> UUID:
    return new_user()


@pytest.mark.parametrize(
    ("status", "age", "claimed"),
    [
        ("queued", 0, True),
        ("queued", 21, True),
        ("queued", 359, True),
        ("queued", 361, False),
        ("running", 0, False),
        ("running", 21, False),
        ("done", None, False),
        ("failed", None, False),
        ("none", None, False),
    ],
)
def test_only_a_live_queued_game_is_claimed_and_it_gives_back_its_moves(
    store: AnalysisStore,
    user: UUID,
    admin_engine: Engine,
    status: str,
    age: int | None,
    claimed: bool,
) -> None:
    game_id = add_game(admin_engine, user, status=status, age_minutes=age)

    found = store.claim(user, game_id)

    assert found == (claimed_game() if claimed else None)
    row = game_row(admin_engine, game_id)
    assert row["analysis_status"] == ("running" if claimed else status)
    assert (row["analysis_started_at"] is not None) == (claimed or age is not None)


@pytest.mark.parametrize(
    ("result", "drawn"), [("win", False), ("loss", False), ("draw", True)]
)
def test_claiming_says_whether_the_games_result_was_a_draw(
    store: AnalysisStore,
    user: UUID,
    admin_engine: Engine,
    result: str,
    drawn: bool,
) -> None:
    game_id = add_game(
        admin_engine, user, status="queued", age_minutes=0, result=result
    )

    assert store.claim(user, game_id) == claimed_game(drawn)


def test_a_game_is_claimed_once_and_claiming_stamps_the_start(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, status="queued", age_minutes=300)
    before = game_row(admin_engine, game_id)["analysis_started_at"]

    assert store.claim(user, game_id) == claimed_game()
    assert store.claim(user, game_id) is None

    assert game_row(admin_engine, game_id)["analysis_started_at"] > before


def test_a_review_claimed_just_before_it_died_gets_a_fresh_twenty_minutes(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, status="queued", age_minutes=359)

    assert store.claim(user, game_id) == claimed_game()

    assert store.status(user, game_id) == ("running", False)
    set_game(
        admin_engine,
        game_id,
        analysis_started_at=func.now() - timedelta(minutes=21),
    )
    assert store.status(user, game_id) == ("failed", False)


def test_saving_stores_the_review_with_the_engine_and_node_limit_and_marks_done(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, status="queued", age_minutes=0)
    store.claim(user, game_id)

    store.save(user, game_id, POSITIONS, LINES)

    [review] = reviews_of(admin_engine, game_id)
    assert (review["engine"], review["node_limit"]) == ("Stockfish 19", 250_000)
    assert review["user_id"] == user
    assert review["evals"] == [p.model_dump(exclude_none=True) for p in POSITIONS]
    assert review["human_moves"] == HUMAN_MOVES.dump_python(LINES, mode="json")
    row = game_row(admin_engine, game_id)
    assert (row["analysis_status"], row["analysis_error"]) == ("done", None)


def test_saving_a_review_with_nothing_flagged_stores_an_empty_list(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, status="queued", age_minutes=0)
    store.claim(user, game_id)

    store.save(user, game_id, POSITIONS, [])

    [review] = reviews_of(admin_engine, game_id)
    assert review["human_moves"] == []
    assert store.status(user, game_id) == ("done", True)


def test_a_review_from_phase_one_has_no_lines_and_is_reserved_again(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, moves="f2f3")
    add_review(admin_engine, user, game_id, DROP_OF_TWELVE, human_moves=None)

    assert reviews_of(admin_engine, game_id)[0]["human_moves"] is None
    assert store.status(user, game_id) == ("done", False)
    assert store.reserve(user, game_id) is True


def test_saving_replaces_an_older_review_of_the_game(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, moves="f2f3")
    add_review(admin_engine, user, game_id, DROP_OF_TWELVE, engine="Stockfish 18")
    set_game(admin_engine, game_id, analysis_status="running")

    store.save(user, game_id, POSITIONS, LINES)

    [review] = reviews_of(admin_engine, game_id)
    assert review["engine"] == "Stockfish 19"
    assert len(review["evals"]) == 5


@pytest.mark.parametrize("status", ["none", "queued", "done", "failed"])
def test_a_game_that_is_not_running_stores_nothing_and_keeps_its_older_review(
    store: AnalysisStore, user: UUID, admin_engine: Engine, status: str
) -> None:
    game_id = add_game(admin_engine, user, moves="f2f3")
    add_review(admin_engine, user, game_id, DROP_OF_TWELVE, engine="Stockfish 18")
    set_game(admin_engine, game_id, analysis_status=status)
    older = reviews_of(admin_engine, game_id)

    with pytest.raises(GameGone):
        store.save(user, game_id, POSITIONS, LINES)

    assert reviews_of(admin_engine, game_id) == older
    assert game_row(admin_engine, game_id)["analysis_status"] == status


def test_a_late_second_job_for_a_game_leaves_the_review_the_first_one_stored(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user, status="queued", age_minutes=0)
    assert store.claim(user, game_id) is not None
    store.fail(user, game_id, "queue_unavailable")
    assert store.reserve(user, game_id)
    assert store.claim(user, game_id) is not None
    store.save(user, game_id, POSITIONS, LINES)
    [first] = reviews_of(admin_engine, game_id)

    with pytest.raises(GameGone):
        store.save(user, game_id, POSITIONS[:2], [])

    assert reviews_of(admin_engine, game_id) == [first]
    assert game_row(admin_engine, game_id)["analysis_status"] == "done"
    assert store.status(user, game_id) == ("done", True)


def test_a_game_that_is_gone_stores_nothing(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    with pytest.raises(GameGone):
        store.save(user, uuid4(), POSITIONS, LINES)


def test_failing_records_the_code_only_on_a_queued_or_running_game(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    queued = add_game(admin_engine, user, number=1, status="queued")
    running = add_game(admin_engine, user, number=2, status="running")
    done = add_game(admin_engine, user, number=3, status="done")

    for game_id in (queued, running, done):
        store.fail(user, game_id, "engine_failed")

    assert [
        (r["analysis_status"], r["analysis_error"])
        for r in (game_row(admin_engine, g) for g in (queued, running, done))
    ] == [
        ("failed", "engine_failed"),
        ("failed", "engine_failed"),
        ("done", None),
    ]


@pytest.mark.parametrize(
    ("status", "age", "reserved"),
    [
        ("none", None, True),
        ("failed", None, True),
        ("done", None, True),
        ("queued", 0, False),
        ("queued", 21, False),
        ("queued", 359, False),
        ("queued", 361, True),
        ("running", 19, False),
        ("running", 21, True),
        ("running", 361, True),
    ],
)
def test_reserving_queues_a_game_that_is_idle_failed_done_without_a_review_or_dead(
    store: AnalysisStore,
    user: UUID,
    admin_engine: Engine,
    status: str,
    age: int | None,
    reserved: bool,
) -> None:
    game_id = add_game(admin_engine, user, status=status, age_minutes=age)
    set_game(admin_engine, game_id, analysis_error="engine_failed")

    assert store.reserve(user, game_id) is reserved

    row = game_row(admin_engine, game_id)
    assert row["analysis_status"] == ("queued" if reserved else status)
    if reserved:
        assert row["analysis_error"] is None
        assert row["analysis_started_at"] is not None


def test_a_game_with_a_review_from_this_engine_is_not_reserved_but_an_older_engine_is(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    current = add_game(admin_engine, user, number=1, moves="f2f3")
    old = add_game(admin_engine, user, number=2, moves="f2f3")
    add_review(admin_engine, user, current, DROP_OF_TWELVE)
    add_review(admin_engine, user, old, DROP_OF_TWELVE, engine="Stockfish 18")

    assert store.reserve(user, current) is False
    assert store.reserve(user, old) is True

    assert len(reviews_of(admin_engine, old)) == 1


def test_two_reservations_of_one_game_at_once_queue_it_once(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    game_id = add_game(admin_engine, user)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: store.reserve(user, game_id), range(6)))

    assert results.count(True) == 1


def test_the_status_shows_a_dead_review_as_failed_and_says_if_a_current_review_exists(
    store: AnalysisStore, user: UUID, admin_engine: Engine
) -> None:
    dead = add_game(admin_engine, user, number=1, status="running", age_minutes=21)
    live = add_game(admin_engine, user, number=2, status="running", age_minutes=19)
    waiting = add_game(admin_engine, user, number=4, status="queued", age_minutes=21)
    abandoned = add_game(admin_engine, user, number=5, status="queued", age_minutes=361)
    reviewed = add_game(admin_engine, user, number=3, moves="f2f3")
    add_review(admin_engine, user, reviewed, DROP_OF_TWELVE)

    assert store.status(user, dead) == ("failed", False)
    assert store.status(user, live) == ("running", False)
    assert store.status(user, waiting) == ("queued", False)
    assert store.status(user, abandoned) == ("failed", False)
    assert store.status(user, reviewed) == ("done", True)
    assert store.status(user, uuid4()) is None


def test_user_b_can_neither_claim_save_fail_reserve_nor_see_the_status_of_a_game(
    store: AnalysisStore,
    user: UUID,
    new_user: Callable[[], UUID],
    admin_engine: Engine,
) -> None:
    stranger = new_user()
    queued = add_game(admin_engine, user, number=1, status="queued", age_minutes=0)
    running = add_game(admin_engine, user, number=2, status="running")
    idle = add_game(admin_engine, user, number=3)

    assert store.claim(stranger, queued) is None
    with pytest.raises(GameGone):
        store.save(stranger, running, POSITIONS, LINES)
    store.fail(stranger, running, "engine_failed")
    assert store.reserve(stranger, idle) is False
    assert store.status(stranger, idle) is None

    assert game_row(admin_engine, queued)["analysis_status"] == "queued"
    assert game_row(admin_engine, running)["analysis_status"] == "running"
    assert game_row(admin_engine, idle)["analysis_status"] == "none"
    assert reviews_of(admin_engine, running) == []
