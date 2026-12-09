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
from app.jobs import SERIALIZER, analysis_queue, sync_queue
from app.logs import configure_logging
from app.settings import SettingsError, load_settings

QUEUES: dict[str, Callable[[Redis], Queue]] = {
    "sync": sync_queue,
    "analysis": analysis_queue,
}


def worker_class() -> type[Worker]:
    return SpawnWorker if sys.platform == "darwin" else Worker


def start(worker_type: type[Worker], queue_name: str) -> None:
    try:
        settings = load_settings(os.environ)
        Database(
            settings.database_url.get_secret_value(), settings.database_ca_file
        ).dispose()
        if queue_name == "analysis":
            check_engine()
    except (SettingsError, DatabaseConfigError, ssl.SSLError, EngineError) as error:
        raise SystemExit(f"Cannot start: {error}") from None
    configure_logging()
    connection = Redis.from_url(settings.redis_url.get_secret_value())
    worker_type(
        [QUEUES[queue_name](connection)],
        connection=connection,
        serializer=SERIALIZER,
        log_job_description=False,
    ).work()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("queue", choices=sorted(QUEUES))
    start(worker_class(), parser.parse_args().queue)


if __name__ == "__main__":
    main()
