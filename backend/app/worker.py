import os
import ssl
import sys

from redis import Redis
from rq.worker import SpawnWorker, Worker

from app.db import Database, DatabaseConfigError
from app.jobs import SERIALIZER, sync_queue
from app.logs import configure_logging
from app.settings import SettingsError, load_settings


def worker_class() -> type[Worker]:
    return SpawnWorker if sys.platform == "darwin" else Worker


def start(worker_type: type[Worker]) -> None:
    try:
        settings = load_settings(os.environ)
        Database(
            settings.database_url.get_secret_value(), settings.database_ca_file
        ).dispose()
    except (SettingsError, DatabaseConfigError, ssl.SSLError) as error:
        raise SystemExit(f"Cannot start: {error}") from None
    configure_logging()
    connection = Redis.from_url(settings.redis_url.get_secret_value())
    worker_type(
        [sync_queue(connection)],
        connection=connection,
        serializer=SERIALIZER,
        log_job_description=False,
    ).work()


def main() -> None:
    start(worker_class())


if __name__ == "__main__":
    main()
