"""The analysis store's calls lock a game's row, and saving also locks the user's row
through a foreign key. Deleting the account takes the user's row first, then the
account's, the games' and the reviews'. Unlinking takes the account's row first. Each
test stops one call right after one of its statements, starts the delete or the unlink
and lets both go on: nothing may deadlock, and nothing of the user may be left.
"""

import re
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Engine, text

from app.analysis_store import AnalysisStore, GameGone
from app.db import Database
from app.evals import Position
from stack_tests.pausing import WAIT_SECONDS, Pause, PausingDatabase
from stack_tests.people import count
from stack_tests.review_helpers import (
    DROP_OF_TWELVE,
    FOOLS_EVALS,
    add_game,
    add_review,
    game_row,
    reviews_of,
    set_game,
)
from stack_tests.test_account_locks import delete_account, unlink, user_exists

UPDATE_GAME = re.compile(r"^UPDATE games")
DELETE_REVIEW = re.compile(r"^DELETE FROM analyses")
INSERT_REVIEW = re.compile(r"^INSERT INTO analyses")
ANY_LOCK_WAIT = text(
    "select count(*) from pg_stat_activity where wait_event_type = 'Lock'"
)
REVIEW = [Position(**evals) for evals in FOOLS_EVALS]

Call = Callable[[AnalysisStore, UUID, UUID], Any]
CALLS: dict[str, tuple[str, Call]] = {
    "reserve": ("none", lambda store, user, game: store.reserve(user, game)),
    "claim": ("queued", lambda store, user, game: store.claim(user, game)),
    "fail": ("running", lambda store, user, game: store.fail(user, game, "x")),
    "save": ("running", lambda store, user, game: store.save(user, game, REVIEW, [])),
}
CASES = [
    pytest.param("reserve", UPDATE_GAME, False, id="reserve"),
    pytest.param("claim", UPDATE_GAME, False, id="claim"),
    pytest.param("fail", UPDATE_GAME, False, id="fail"),
    pytest.param("save", UPDATE_GAME, False, id="save-after-update"),
    pytest.param("save", DELETE_REVIEW, False, id="save-after-delete"),
    pytest.param("save", INSERT_REVIEW, False, id="save-after-insert"),
    pytest.param("save", UPDATE_GAME, True, id="resave-after-update"),
    pytest.param("save", DELETE_REVIEW, True, id="resave-after-delete"),
    pytest.param("save", INSERT_REVIEW, True, id="resave-after-insert"),
]


def wait_until_waiting_or_done(admin_engine: Engine, future: Future[Any]) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline and not future.done():
        with admin_engine.connect() as connection:
            if connection.execute(ANY_LOCK_WAIT).scalar_one():
                return
        time.sleep(0.05)


def interleave(
    database: Database,
    admin_engine: Engine,
    user_id: UUID,
    game_id: UUID,
    call: Call,
    stop_after: re.Pattern[str],
    other: Callable[[Database, UUID], None],
) -> None:
    pause = Pause(stop_after)
    store = AnalysisStore(PausingDatabase(database, pause))  # type: ignore[arg-type]
    with ThreadPoolExecutor(2) as pool:
        working = pool.submit(call, store, user_id, game_id)
        assert pause.reached.wait(WAIT_SECONDS), "The call never reached the statement"
        interfering = pool.submit(other, database, user_id)
        try:
            wait_until_waiting_or_done(admin_engine, interfering)
        finally:
            pause.resume.set()
        interfering.result(WAIT_SECONDS)
        try:
            working.result(WAIT_SECONDS)
        except GameGone:
            pass


def a_game(admin_engine: Engine, user_id: UUID, call: str, old_review: bool) -> UUID:
    status, _ = CALLS[call]
    game_id = add_game(
        admin_engine,
        user_id,
        status=status,
        age_minutes=None if status == "none" else 0,
    )
    if old_review:
        add_review(admin_engine, user_id, game_id, DROP_OF_TWELVE, "Stockfish 18")
        set_game(admin_engine, game_id, analysis_status=status)
    return game_id


@pytest.mark.parametrize(("call", "stop_after", "old_review"), CASES)
def test_deleting_the_account_in_the_middle_of_a_call_cannot_deadlock(
    database: Database,
    admin_engine: Engine,
    new_user: Callable[[], UUID],
    call: str,
    stop_after: re.Pattern[str],
    old_review: bool,
) -> None:
    user_id = new_user()
    game_id = a_game(admin_engine, user_id, call, old_review)

    interleave(
        database,
        admin_engine,
        user_id,
        game_id,
        CALLS[call][1],
        stop_after,
        delete_account,
    )

    assert not user_exists(admin_engine, user_id)
    assert game_row(admin_engine, game_id) is None
    assert reviews_of(admin_engine, game_id) == []


@pytest.mark.parametrize(("call", "stop_after", "old_review"), CASES)
def test_unlinking_the_account_in_the_middle_of_a_call_cannot_deadlock(
    database: Database,
    admin_engine: Engine,
    new_user: Callable[[], UUID],
    call: str,
    stop_after: re.Pattern[str],
    old_review: bool,
) -> None:
    user_id = new_user()
    game_id = a_game(admin_engine, user_id, call, old_review)

    interleave(
        database,
        admin_engine,
        user_id,
        game_id,
        CALLS[call][1],
        stop_after,
        unlink,
    )

    assert user_exists(admin_engine, user_id)
    assert count(admin_engine, "chess_accounts", user_id) == 0
    assert game_row(admin_engine, game_id) is None
    assert reviews_of(admin_engine, game_id) == []
