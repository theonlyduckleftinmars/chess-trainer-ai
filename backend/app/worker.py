import argparse
import os
import ssl
import sys
from collections.abc import Callable

from redis import Redis
from rq import Queue
from rq.worker import SpawnWorker, Worker

from app.db import Database, DatabaseConfigError
from app.engine import EngineError
from app.engine import check as check_engine
from app.jobs import (
    SERIALIZER,
    analysis_queue,
    play_queue,
    sync_auto_queue,
    sync_queue,
)
from app.logs import configure_logging
from app.maia_files import ModelsMissing, check_models
from app.openings import BookError, book
from app.settings import SettingsError, load_settings

QUEUES: dict[str, tuple[Callable[[Redis], Queue], ...]] = {
    "sync": (sync_queue, sync_auto_queue),
    "analysis": (analysis_queue, play_queue),
}


class WorkerPlatformError(Exception):
    pass


def worker_class(environment: str) -> type[Worker]:
    if environment == "production":
        if not sys.platform.startswith("linux"):
            raise WorkerPlatformError(
                f"Production workers run on Linux only, not {sys.platform}"
            )
        return Worker
    return SpawnWorker if sys.platform == "darwin" else Worker


def start(queue_name: str, pick: Callable[[str], type[Worker]] = worker_class) -> None:
    try:
        settings = load_settings(os.environ)
        worker_type = pick(settings.environment)
        Database(
            settings.database_url.get_secret_value(), settings.database_ca_file
        ).dispose()
        if queue_name == "analysis":
            check_engine()
            check_models(settings.environment)
        else:
            book()
    except (
        SettingsError,
        WorkerPlatformError,
        DatabaseConfigError,
        ssl.SSLError,
        EngineError,
        ModelsMissing,
        BookError,
    ) as error:
        raise SystemExit(f"Cannot start: {error}") from None
    configure_logging()
    connection = Redis.from_url(settings.redis_url.get_secret_value())
    worker_type(
        [build(connection) for build in QUEUES[queue_name]],
        connection=connection,
        serializer=SERIALIZER,
        log_job_description=False,
    ).work()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("queue", choices=sorted(QUEUES))
    start(parser.parse_args().queue)


if __name__ == "__main__":
    main()
