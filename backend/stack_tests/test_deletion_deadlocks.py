"""Deleting an account collides with a sync that finishes, with a sync that starts
over a dead sync row, and with unlinking. In each, Postgres breaks the deadlock by
cancelling one side. The one the API runs must be retried until it succeeds. Each test
checks the server counted a deadlock, so it fails if the collision ever stops happening.
"""

import re
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Engine, select, text

from app.bot_games import StartBotGame
from app.bot_games import _begin as begin_bot_game
from app.db import DEADLOCK, Database
from app.envelope import ApiError
from app.goals import Goal
from app.logs import sqlstate
from app.sync_store import SyncStore
from app.syncs import begin_sync
from app.vocab import Site
from stack_tests.api import ApiProcess
from stack_tests.bot_helpers import add_game
from stack_tests.data import TABLES, seed, table
from stack_tests.pausing import (
    WAIT_SECONDS,
    Pause,
    PausingDatabase,
    wait_until_waiting,
)
from stack_tests.people import Person, call, counts, wipe
from stack_tests.sync_helpers import add_sync
from tests.support import FakeQueue

pytestmark = pytest.mark.usefixtures("clean_limits")
SITE: Site = "chesscom"
UPDATES_SYNC = re.compile(r"^UPDATE sync_jobs")
UPDATES_BOT_GAMES = re.compile(r"^UPDATE bot_games")
DEADLOCKS = text(
    "select deadlocks from pg_stat_database where datname = current_database()"
)
COUNTER_SECONDS = 20.0
NOTHING = dict.fromkeys(TABLES, 0)


@pytest.fixture
def bystander(
    admin_engine: Engine, database: Database, new_user: Callable[[], UUID]
) -> Iterator[UUID]:
    user_id = new_user()
    seed(database, user_id, SITE)
    yield user_id
    wipe(admin_engine, user_id)


def paused(database: Database, pause: Pause) -> Any:
    return PausingDatabase(database, pause)


def deadlocks(admin_engine: Engine) -> int:
    with admin_engine.connect() as connection:
        return int(connection.execute(DEADLOCKS).scalar_one())


def assert_a_deadlock_was_counted(admin_engine: Engine, before: int) -> None:
    deadline = time.monotonic() + COUNTER_SECONDS
    while deadlocks(admin_engine) <= before:
        assert time.monotonic() < deadline, "The server counted no deadlock"
        time.sleep(0.5)


def users_in_auth(admin_engine: Engine, user_id: UUID) -> int:
    with admin_engine.connect() as connection:
        return int(
            connection.execute(
                text("select count(*) from auth.users where id = :id"), {"id": user_id}
            ).scalar_one()
        )


def outcome(future: Future[Any]) -> str | None:
    try:
        future.result(WAIT_SECONDS)
    except ApiError as error:
        return error.code
    except Exception as error:
        return sqlstate(error) or type(error).__name__
    return None


def test_deleting_the_account_while_a_sync_finishes_still_succeeds(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
    bystander: UUID,
) -> None:
    person = new_person()
    seed(database, person.user_id, SITE)
    running = add_sync(admin_engine, person.user_id, SITE, "running")
    staying = counts(admin_engine, bystander)
    before = deadlocks(admin_engine)
    pause = Pause(UPDATES_SYNC)
    store = SyncStore(paused(database, pause))
    try:
        with ThreadPoolExecutor(2) as pool:
            finishing = pool.submit(store.finish, person.user_id, running, SITE)
            assert pause.reached.wait(WAIT_SECONDS), "The sync never reached its update"
            deleting = pool.submit(call, api, "DELETE", "/account", person.token)
            wait_until_waiting(admin_engine, "delete_my_account")
            pause.resume.set()
            response = deleting.result(WAIT_SECONDS * 2)
            finished = outcome(finishing)
    finally:
        pause.resume.set()

    assert response.status_code == 200
    assert finished in (None, DEADLOCK)
    assert users_in_auth(admin_engine, person.user_id) == 0
    assert counts(admin_engine, person.user_id) == NOTHING
    assert counts(admin_engine, bystander) == staying
    assert_a_deadlock_was_counted(admin_engine, before)


def test_deleting_the_account_while_a_sync_starts_over_a_dead_one_still_succeeds(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
    bystander: UUID,
) -> None:
    person = new_person()
    seed(database, person.user_id, SITE)
    add_sync(admin_engine, person.user_id, SITE, "running", 20)
    staying = counts(admin_engine, bystander)
    before = deadlocks(admin_engine)
    pause = Pause(UPDATES_SYNC)
    queue = FakeQueue()
    try:
        with ThreadPoolExecutor(2) as pool:
            starting = pool.submit(
                begin_sync,
                paused(database, pause),
                queue,
                person.user_id,
                SITE,
            )
            assert pause.reached.wait(WAIT_SECONDS), "The sync never reached its update"
            deleting = pool.submit(call, api, "DELETE", "/account", person.token)
            wait_until_waiting(admin_engine, "delete_my_account")
            pause.resume.set()
            response = deleting.result(WAIT_SECONDS * 2)
            started = outcome(starting)
    finally:
        pause.resume.set()

    assert response.status_code == 200
    assert started in (None, DEADLOCK, "account_not_linked")
    assert users_in_auth(admin_engine, person.user_id) == 0
    assert counts(admin_engine, person.user_id) == NOTHING
    assert counts(admin_engine, bystander) == staying
    assert_a_deadlock_was_counted(admin_engine, before)


def test_deleting_the_account_while_a_bot_game_starts_over_a_dead_one_still_succeeds(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
    bystander: UUID,
) -> None:
    person = new_person()
    seed(database, person.user_id, SITE)
    add_game(admin_engine, person.user_id, "running", 20)
    staying = counts(admin_engine, bystander)
    before = deadlocks(admin_engine)
    pause = Pause(UPDATES_BOT_GAMES)
    body = StartBotGame(site=SITE, time_class="blitz", your_color="white")
    goal = Goal(site=SITE, time_class="blitz", current_rating=1000, goal_rating=1500)
    try:
        with ThreadPoolExecutor(2) as pool:
            starting = pool.submit(
                begin_bot_game,
                paused(database, pause),
                FakeQueue(),
                person.user_id,
                body,
                goal,
            )
            assert pause.reached.wait(WAIT_SECONDS), "The game never reached its update"
            deleting = pool.submit(call, api, "DELETE", "/account", person.token)
            wait_until_waiting(admin_engine, "delete_my_account")
            pause.resume.set()
            response = deleting.result(WAIT_SECONDS * 2)
            started = outcome(starting)
    finally:
        pause.resume.set()

    assert response.status_code == 200
    assert started in (None, DEADLOCK, "unauthorized")
    assert users_in_auth(admin_engine, person.user_id) == 0
    assert counts(admin_engine, person.user_id) == NOTHING
    assert counts(admin_engine, bystander) == staying
    assert_a_deadlock_was_counted(admin_engine, before)


def test_unlinking_an_account_still_succeeds_when_the_database_breaks_a_deadlock(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_person: Callable[[], Person],
    bystander: UUID,
) -> None:
    person = new_person()
    seeded = seed(database, person.user_id, SITE)
    staying = counts(admin_engine, bystander)
    before = deadlocks(admin_engine)
    accounts, games = table("chess_accounts"), table("games")
    with admin_engine.connect() as holder, ThreadPoolExecutor(1) as pool:
        holder.execute(
            select(games.c.id).where(games.c.id == seeded.game_id).with_for_update()
        )
        unlinking = pool.submit(
            call, api, "DELETE", f"/chess-accounts/{SITE}", person.token
        )
        try:
            wait_until_waiting(admin_engine, "chess_accounts")
            holder.execute(
                select(accounts.c.id)
                .where(accounts.c.id == seeded.account_id)
                .with_for_update()
            )
        finally:
            holder.rollback()
        response = unlinking.result(WAIT_SECONDS * 2)

    assert response.status_code == 200
    mine = counts(admin_engine, person.user_id)
    assert (mine["chess_accounts"], mine["games"], mine["analyses"]) == (0, 0, 0)
    assert mine["rating_goals"] == 1
    assert users_in_auth(admin_engine, person.user_id) == 1
    assert counts(admin_engine, bystander) == staying
    assert_a_deadlock_was_counted(admin_engine, before)
