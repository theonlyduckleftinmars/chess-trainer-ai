"""The scheduler against the real database and Redis, with a real sync worker that
reads saved answers in place of the chess sites. The worker listens to `sync-auto`,
where the scheduler's jobs go, so these need the same quiet Redis the sync worker
tests need.
"""

import os
import re
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, func, select, text, update

from app.db import Database
from app.jobs import RqSyncQueue, sync_auto_queue
from app.scheduler import Counts, Due, due_accounts, enqueue_due, tick
from app.settings import Settings, load_settings
from app.sync_job import BUSY_KEY, RedisBackoff
from stack_tests.api import BACKEND
from stack_tests.conftest import worker_env
from stack_tests.data import FIRST_SITE, SECOND_SITE, table
from stack_tests.people import count, counts
from stack_tests.saved_answers import BUSY_USER
from stack_tests.sched_helpers import Users, link, sync
from stack_tests.sync_helpers import forget_jobs, games_of

pytestmark = pytest.mark.usefixtures("clean_limits", "saved_worker")
LICHESS_USER = "bishop_bender"
SECOND_LICHESS_USER = "second_bender"
CHESSCOM_USER = "rook_roller"
UNKNOWN_USER = "nobody_saved"
WAIT_SECONDS = 60.0
NOVEMBER_GAMES = 46
LOG_LINE = re.compile(
    r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} INFO app\.scheduler "
    r"scheduled sync tick due=\d+ enqueued=\d+ skipped=\d+ busy=\d+ failed=\d+"
)


@pytest.fixture
def team(users: Users, admin_engine: Engine, redis_client: Redis) -> Iterator[Users]:
    made: list[UUID] = []

    def make(number: int) -> list[UUID]:
        fresh = users(number)
        made.extend(fresh)
        return fresh

    yield make
    forget_jobs(admin_engine, redis_client, *made)


@pytest.fixture
def settings(database_url: str, redis_url: str) -> Settings:
    return load_settings(worker_env(database_url, redis_url))


def sync_rows(admin_engine: Engine, user_id: UUID) -> list[Any]:
    jobs = table("sync_jobs")
    with admin_engine.connect() as connection:
        return list(
            connection.execute(select(jobs).where(jobs.c.user_id == user_id)).mappings()
        )


def account_of(admin_engine: Engine, user_id: UUID, site: str = SECOND_SITE) -> Any:
    accounts = table("chess_accounts")
    with admin_engine.connect() as connection:
        return (
            connection.execute(
                select(accounts).where(
                    accounts.c.user_id == user_id, accounts.c.site == site
                )
            )
            .mappings()
            .one()
        )


def synced(admin_engine: Engine, user_id: UUID, jobs: int = 1) -> dict[str, Any]:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        rows = sync_rows(admin_engine, user_id)
        if len(rows) == jobs and all(r["status"] in ("done", "failed") for r in rows):
            return {row["site"]: row for row in rows}
        time.sleep(0.2)
    raise AssertionError(f"The syncs never ended: {sync_rows(admin_engine, user_id)}")


def queue_for(redis_client: Redis) -> RqSyncQueue:
    return RqSyncQueue(sync_auto_queue(redis_client), scheduled=True)


def test_the_real_listing_gives_only_the_due_accounts_to_the_real_login(
    admin_engine: Engine, settings: Settings, team: Users
) -> None:
    a, b, c = team(3)
    link(admin_engine, a, SECOND_SITE, days_left=10)
    link(admin_engine, b, SECOND_SITE, days_left=None)
    link(admin_engine, c, SECOND_SITE, days_left=-1)

    found = due_accounts(settings)

    assert [row for row in found if row.user_id in (a, b, c)] == [Due(a, "lichess")]
    assert all(isinstance(row.user_id, UUID) for row in found)


def test_the_real_entry_point_syncs_a_due_account_as_its_user_and_touches_nobody_else(
    admin_engine: Engine, database_url: str, redis_url: str, team: Users
) -> None:
    a, b = team(2)
    link(admin_engine, a, SECOND_SITE, username=LICHESS_USER, days_left=10)
    link(admin_engine, b, SECOND_SITE, username=SECOND_LICHESS_USER, days_left=None)
    before = counts(admin_engine, b)

    done = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "app.scheduler"],
        cwd=BACKEND,
        env={**os.environ, **worker_env(database_url, redis_url)},
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=120,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    job = synced(admin_engine, a)[SECOND_SITE]
    assert (job["status"], job["imported_count"]) == ("done", 60)
    assert len(games_of(admin_engine, a)) == 60
    assert account_of(admin_engine, a)["last_synced_at"] is not None
    assert counts(admin_engine, b) == before
    assert games_of(admin_engine, b) == []
    assert sync_rows(admin_engine, b) == []
    assert account_of(admin_engine, b)["last_synced_at"] is None
    lines = [line for line in (done.stdout + done.stderr).splitlines() if line.strip()]
    assert lines and all(LOG_LINE.fullmatch(line) for line in lines), lines
    text = done.stdout + done.stderr
    for secret in (str(a), str(b), LICHESS_USER, SECOND_SITE):
        assert secret not in text


def test_two_users_that_are_both_on_each_get_only_their_own_games_and_job(
    admin_engine: Engine, settings: Settings, database: Database, team: Users
) -> None:
    a, b = team(2)
    link(admin_engine, a, SECOND_SITE, username=LICHESS_USER)
    link(admin_engine, b, SECOND_SITE, username=SECOND_LICHESS_USER)

    assert tick(settings, database) == 0

    for user, other in ((a, b), (b, a)):
        job = synced(admin_engine, user)[SECOND_SITE]
        assert (job["status"], job["user_id"]) == ("done", user)
        mine = games_of(admin_engine, user)
        assert len(mine) == 60
        assert {game["user_id"] for game in mine} == {user}
        assert count(admin_engine, "sync_jobs", user) == 1
        assert not {game["id"] for game in mine} & {
            game["id"] for game in games_of(admin_engine, other)
        }


def test_a_scheduled_chess_com_sync_reads_only_the_months_from_the_last_sync(
    admin_engine: Engine, settings: Settings, database: Database, team: Users
) -> None:
    [user] = team(1)
    link(
        admin_engine,
        user,
        FIRST_SITE,
        username=CHESSCOM_USER,
        synced_at=datetime(2026, 11, 20, tzinfo=UTC),
    )

    assert tick(settings, database) == 0

    job = synced(admin_engine, user)[FIRST_SITE]
    assert job["status"] == "done"
    assert job["imported_count"] + job["skipped_count"] == NOVEMBER_GAMES


@pytest.mark.parametrize("removal", ["unlinked", "deleted", "switched_off", "expired"])
def test_an_account_gone_or_no_longer_consenting_since_the_listing_is_skipped(
    admin_engine: Engine,
    settings: Settings,
    database: Database,
    redis_client: Redis,
    team: Users,
    removal: str,
) -> None:
    [user] = team(1)
    link(admin_engine, user, SECOND_SITE, username=LICHESS_USER)
    listed = [row for row in due_accounts(settings) if row.user_id == user]
    assert listed == [Due(user, "lichess")]
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        match removal:
            case "unlinked":
                connection.execute(accounts.delete().where(accounts.c.user_id == user))
            case "deleted":
                connection.execute(
                    text("delete from auth.users where id = :id"), {"id": user}
                )
            case "switched_off":
                connection.execute(
                    update(accounts)
                    .where(accounts.c.user_id == user)
                    .values(auto_sync_until=None)
                )
            case "expired":
                connection.execute(
                    update(accounts)
                    .where(accounts.c.user_id == user)
                    .values(auto_sync_until=func.now() - timedelta(hours=1))
                )

    result = enqueue_due(
        database, queue_for(redis_client), RedisBackoff(redis_client), listed
    )

    assert result == Counts(due=1, enqueued=0, skipped=1, busy=0, failed=0)
    assert sync_rows(admin_engine, user) == []
    assert redis_client.llen("rq:queue:sync-auto") == 0


def test_a_site_in_its_rest_period_is_left_alone_and_nothing_is_written(
    admin_engine: Engine,
    settings: Settings,
    database: Database,
    redis_client: Redis,
    team: Users,
) -> None:
    [user] = team(1)
    link(admin_engine, user, SECOND_SITE, username=LICHESS_USER)
    redis_client.set(BUSY_KEY.format(site=SECOND_SITE), 1, ex=30)

    assert tick(settings, database) == 0

    assert sync_rows(admin_engine, user) == []
    assert account_of(admin_engine, user)["auto_sync_until"] is not None


def test_an_unknown_username_switches_auto_sync_off_for_that_account_only(
    admin_engine: Engine, settings: Settings, database: Database, team: Users
) -> None:
    gone, fine = team(2)
    link(admin_engine, gone, SECOND_SITE, username=UNKNOWN_USER)
    link(admin_engine, gone, FIRST_SITE, username=CHESSCOM_USER, days_left=10)
    sync(admin_engine, gone, FIRST_SITE, created_hours_ago=2)
    link(admin_engine, fine, SECOND_SITE, username=LICHESS_USER)

    assert tick(settings, database) == 0

    rows = synced(admin_engine, gone, jobs=2)
    assert (rows[SECOND_SITE]["status"], rows[SECOND_SITE]["error_code"]) == (
        "failed",
        "unknown_username",
    )
    assert account_of(admin_engine, gone)["auto_sync_until"] is None
    assert account_of(admin_engine, gone, FIRST_SITE)["auto_sync_until"] is not None
    assert synced(admin_engine, fine)[SECOND_SITE]["status"] == "done"
    assert account_of(admin_engine, fine)["auto_sync_until"] is not None


def test_a_user_with_two_due_accounts_gets_one_sync_now_and_the_other_next_time(
    admin_engine: Engine,
    database: Database,
    redis_client: Redis,
    team: Users,
) -> None:
    [user] = team(1)
    link(admin_engine, user, SECOND_SITE, username=LICHESS_USER)
    link(admin_engine, user, FIRST_SITE, username=CHESSCOM_USER)
    both = [Due(user, "lichess"), Due(user, "chesscom")]

    result = enqueue_due(
        database, queue_for(redis_client), RedisBackoff(redis_client), both
    )

    assert result == Counts(due=2, enqueued=1, skipped=1, busy=0, failed=0)
    assert list(synced(admin_engine, user)) == [SECOND_SITE]


def test_a_busy_site_fails_the_sync_but_leaves_auto_sync_on(
    admin_engine: Engine, settings: Settings, database: Database, team: Users
) -> None:
    [user] = team(1)
    link(admin_engine, user, SECOND_SITE, username=BUSY_USER)

    assert tick(settings, database) == 0

    job = synced(admin_engine, user)[SECOND_SITE]
    assert (job["status"], job["error_code"]) == ("failed", "site_busy")
    assert account_of(admin_engine, user)["auto_sync_until"] is not None


def test_an_account_synced_in_the_last_23_hours_is_not_started_again(
    admin_engine: Engine, settings: Settings, database: Database, team: Users
) -> None:
    [user] = team(1)
    link(admin_engine, user, SECOND_SITE, username=LICHESS_USER)
    sync(admin_engine, user, SECOND_SITE, created_hours_ago=2)

    assert tick(settings, database) == 0

    assert len(sync_rows(admin_engine, user)) == 1
