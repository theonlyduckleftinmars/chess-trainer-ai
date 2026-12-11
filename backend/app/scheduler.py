import logging
import os
import ssl
import sys
import threading
from collections.abc import Sequence
from typing import NamedTuple, get_args
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.db import STATEMENT_TIMEOUT_MS, Database, DatabaseConfigError, connect_args
from app.envelope import ApiError
from app.jobs import RqSyncQueue, SyncQueue, api_connection, sync_auto_queue
from app.logs import PROBLEMS, configure_logging, describe_error
from app.settings import Settings, SettingsError, load_settings
from app.sync_job import Backoff, RedisBackoff
from app.syncs import begin_sync
from app.vocab import Site

AUTO_SYNCS_PER_TICK = 25
TIME_LIMIT_SECONDS = 120.0
QUEUE_UNAVAILABLE = 503
TICKS = logging.getLogger("app.scheduler")
# Runs with no role set: the one call app_api may make (D114)
DUE = text("select user_id, site from sched.due_auto_syncs(cast(:max_rows as integer))")
STATEMENT_TIMEOUT = text("select set_config('statement_timeout', :timeout, true)")


class Due(NamedTuple):
    user_id: UUID
    site: Site


class Counts(NamedTuple):
    due: int
    enqueued: int
    skipped: int
    busy: int
    failed: int


def due_accounts(settings: Settings, limit: int = AUTO_SYNCS_PER_TICK) -> list[Due]:
    url = make_url(settings.database_url.get_secret_value())
    engine = create_engine(
        url,
        connect_args=connect_args(url, settings.database_ca_file),
        poolclass=NullPool,
        hide_parameters=True,
    )
    try:
        with engine.begin() as connection:
            connection.execute(
                STATEMENT_TIMEOUT, {"timeout": str(STATEMENT_TIMEOUT_MS)}
            )
            rows = connection.execute(DUE, {"max_rows": limit}).all()
    finally:
        engine.dispose()
    return [Due(row.user_id, row.site) for row in rows if row.site in get_args(Site)]


def enqueue_due(
    database: Database, queue: SyncQueue, backoff: Backoff, due: Sequence[Due]
) -> Counts:
    enqueued = skipped = busy = failed = 0
    for user_id, site in due:
        if backoff.active(site):
            busy += 1
            continue
        try:
            begin_sync(database, queue, user_id, site, scheduled=True)
        except ApiError as refusal:
            if refusal.status_code == QUEUE_UNAVAILABLE:
                failed += 1
                break
            skipped += 1
        except Exception as error:
            PROBLEMS.error("scheduled sync not started %s", describe_error(error))
            failed += 1
        else:
            enqueued += 1
    return Counts(len(due), enqueued, skipped, busy, failed)


def tick(settings: Settings, database: Database) -> int:
    redis = api_connection(settings.redis_url.get_secret_value())
    try:
        redis.ping()
        counts = enqueue_due(
            database,
            RqSyncQueue(sync_auto_queue(redis), scheduled=True),
            RedisBackoff(redis),
            due_accounts(settings),
        )
    finally:
        redis.close()
    TICKS.info(
        "scheduled sync tick due=%d enqueued=%d skipped=%d busy=%d failed=%d", *counts
    )
    return 1 if counts.failed else 0


def _out_of_time() -> None:
    PROBLEMS.error("scheduled sync tick ran past its time limit")
    os._exit(1)


def start_time_limit(seconds: float) -> None:
    timer = threading.Timer(seconds, _out_of_time)
    timer.daemon = True
    timer.start()


def main() -> None:
    try:
        settings = load_settings(os.environ)
        database = Database(
            settings.database_url.get_secret_value(), settings.database_ca_file
        )
    except (SettingsError, DatabaseConfigError, ssl.SSLError) as error:
        raise SystemExit(f"Cannot start: {error}") from None
    configure_logging()
    start_time_limit(TIME_LIMIT_SECONDS)
    try:
        code = tick(settings, database)
    except Exception as error:
        PROBLEMS.error("scheduled sync tick failed %s", describe_error(error))
        code = 1
    finally:
        database.dispose()
    sys.exit(code)


if __name__ == "__main__":
    main()
