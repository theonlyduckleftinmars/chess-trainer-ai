"""Starting a sync and unlinking an account lock the account row, so neither can slip
between the other's check and its write, and neither can deadlock with deleting the
account. Each test stops one side right after it takes the lock, with the real
database in between.
"""

import re
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Engine, func, select, text

from app.chess_accounts import _unlink
from app.db import Database
from app.envelope import ApiError
from app.models import ChessAccount, SyncJob
from app.syncs import begin_sync
from app.vocab import Site
from stack_tests.data import seed
from stack_tests.pausing import (
    WAIT_SECONDS,
    Pause,
    PausingDatabase,
    wait_until_waiting,
)
from tests.support import FakeQueue

SITE: Site = "chesscom"
LOCKS_ACCOUNT = re.compile(r"chess_accounts.* FOR ", re.DOTALL)
DELETE_ACCOUNT = text("select private.delete_my_account()")


def start_sync(database: Any, queue: FakeQueue, user_id: UUID) -> Any:
    return begin_sync(database, queue, user_id, SITE)


def unlink(database: Any, user_id: UUID) -> None:
    with database.transaction(user_id) as session:
        _unlink(SITE, user_id, session)


def delete_account(database: Database, user_id: UUID) -> None:
    with database.transaction(user_id) as session:
        session.execute(DELETE_ACCOUNT)


def refusal(future: Future[Any]) -> ApiError:
    with pytest.raises(ApiError) as caught:
        future.result(WAIT_SECONDS)
    return caught.value


def rows_of(admin_engine: Engine, user_id: UUID) -> dict[str, int]:
    with admin_engine.connect() as connection:
        return {
            name: connection.execute(
                select(func.count()).select_from(model).where(model.user_id == user_id)
            ).scalar_one()
            for name, model in (("accounts", ChessAccount), ("syncs", SyncJob))
        }


def user_exists(admin_engine: Engine, user_id: UUID) -> bool:
    with admin_engine.connect() as connection:
        found = connection.execute(
            text("select count(*) from auth.users where id = :id"), {"id": user_id}
        ).scalar_one()
        return bool(found)


@pytest.fixture
def linked(database: Database, new_user: Callable[[], UUID]) -> UUID:
    user_id = new_user()
    seed(database, user_id, SITE)
    return user_id


@pytest.fixture
def pause() -> Iterator[Pause]:
    stop = Pause(LOCKS_ACCOUNT)
    yield stop
    stop.resume.set()


def test_the_app_role_can_lock_its_own_account_row_in_every_strength(
    database: Database, linked: UUID
) -> None:
    own = select(ChessAccount.id).where(ChessAccount.user_id == linked)
    with database.transaction(linked) as session:
        assert session.scalar(own.with_for_update()) is not None
        assert session.scalar(own.with_for_update(read=True)) is not None
        assert session.scalar(own.with_for_update(key_share=True)) is not None
        shared = own.with_for_update(read=True, key_share=True)
        assert session.scalar(shared) is not None


def test_it_cannot_lock_the_account_row_of_another_user(
    database: Database, linked: UUID, new_user: Callable[[], UUID]
) -> None:
    other = new_user()
    seed(database, other, SITE)
    with database.transaction(linked) as session:
        assert (
            session.scalar(
                select(ChessAccount.id)
                .where(ChessAccount.user_id == other)
                .with_for_update()
            )
            is None
        )


def test_a_sync_cannot_start_while_the_account_is_being_unlinked(
    database: Database, admin_engine: Engine, linked: UUID, pause: Pause
) -> None:
    queue = FakeQueue()
    with ThreadPoolExecutor(2) as pool:
        unlinking = pool.submit(unlink, PausingDatabase(database, pause), linked)
        assert pause.reached.wait(WAIT_SECONDS), "Unlinking never locked the row"
        starting = pool.submit(start_sync, database, queue, linked)
        try:
            wait_until_waiting(admin_engine, "chess_accounts")
        finally:
            pause.resume.set()
        unlinking.result(WAIT_SECONDS)
        failed = refusal(starting)

    assert (failed.status_code, failed.code) == (409, "account_not_linked")
    assert rows_of(admin_engine, linked)["accounts"] == 0
    assert queue.queued == []


def test_unlinking_waits_for_a_sync_that_is_starting_and_then_refuses(
    database: Database, admin_engine: Engine, linked: UUID, pause: Pause
) -> None:
    queue = FakeQueue()
    with ThreadPoolExecutor(2) as pool:
        starting = pool.submit(
            start_sync, PausingDatabase(database, pause), queue, linked
        )
        assert pause.reached.wait(WAIT_SECONDS), "The sync start never locked the row"
        unlinking = pool.submit(unlink, database, linked)
        try:
            wait_until_waiting(admin_engine, "chess_accounts")
        finally:
            pause.resume.set()
        started = starting.result(WAIT_SECONDS)
        failed = refusal(unlinking)

    assert (failed.status_code, failed.code) == (409, "sync_in_progress")
    assert rows_of(admin_engine, linked) == {"accounts": 1, "syncs": 2}
    assert queue.queued == [(started.id, linked)]


def test_deleting_the_account_while_a_sync_starts_cannot_deadlock(
    database: Database, admin_engine: Engine, linked: UUID, pause: Pause
) -> None:
    queue = FakeQueue()
    with ThreadPoolExecutor(2) as pool:
        starting = pool.submit(
            start_sync, PausingDatabase(database, pause), queue, linked
        )
        assert pause.reached.wait(WAIT_SECONDS), "The sync start never locked the row"
        deleting = pool.submit(delete_account, database, linked)
        try:
            wait_until_waiting(admin_engine, "delete_my_account")
        finally:
            pause.resume.set()
        starting.result(WAIT_SECONDS)
        deleting.result(WAIT_SECONDS)

    assert not user_exists(admin_engine, linked)
    assert rows_of(admin_engine, linked) == {"accounts": 0, "syncs": 0}


def test_deleting_the_account_while_it_is_being_unlinked_cannot_deadlock(
    database: Database, admin_engine: Engine, linked: UUID, pause: Pause
) -> None:
    with ThreadPoolExecutor(2) as pool:
        unlinking = pool.submit(unlink, PausingDatabase(database, pause), linked)
        assert pause.reached.wait(WAIT_SECONDS), "Unlinking never locked the row"
        deleting = pool.submit(delete_account, database, linked)
        try:
            wait_until_waiting(admin_engine, "delete_my_account")
        finally:
            pause.resume.set()
        unlinking.result(WAIT_SECONDS)
        deleting.result(WAIT_SECONDS)

    assert not user_exists(admin_engine, linked)
    assert rows_of(admin_engine, linked) == {"accounts": 0, "syncs": 0}


def test_a_sync_start_after_the_account_was_deleted_is_refused(
    database: Database, admin_engine: Engine, linked: UUID
) -> None:
    with database.transaction(linked) as session:
        session.execute(DELETE_ACCOUNT)

    with pytest.raises(ApiError) as caught:
        start_sync(database, FakeQueue(), linked)

    assert (caught.value.status_code, caught.value.code) == (409, "account_not_linked")
    assert rows_of(admin_engine, linked) == {"accounts": 0, "syncs": 0}
