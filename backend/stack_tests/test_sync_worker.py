"""These need Redis and nothing else: no Supabase stack. They put jobs on the real
`sync` queue, so run them against a Redis no other worker is listening to.
"""

import json
import os
import sys
import time
import zlib
from collections.abc import Callable, Iterator
from typing import Any
from uuid import uuid4

import pytest
from redis import Redis
from rq.job import Job, JobStatus
from rq.serializers import JSONSerializer

from app.jobs import RqSyncQueue, sync_queue
from stack_tests import probe_jobs
from stack_tests.api import WorkerProcess
from stack_tests.conftest import worker_env

UNREACHABLE_DATABASE = "postgresql+pg8000://app_api:canary-pw-4e7a@127.0.0.1:1/postgres"
WAIT_SECONDS = 30.0
DAY_SECONDS = 86_400


@pytest.fixture
def connection(redis_url: str) -> Iterator[Redis]:
    client = Redis.from_url(redis_url)
    yield client
    client.close()


@pytest.fixture
def forget(connection: Redis) -> Iterator[Callable[[str], None]]:
    ids: list[str] = []

    def remember(job_id: str) -> None:
        ids.append(job_id)

    yield remember
    for job_id in ids:
        for key in (f"rq:job:{job_id}", f"rq:results:{job_id}"):
            connection.delete(key)
        connection.lrem("rq:queue:sync", 0, job_id)
        connection.zrem("rq:failed:sync", job_id)


@pytest.fixture
def worker(redis_url: str) -> Iterator[WorkerProcess]:
    with WorkerProcess(worker_env(UNREACHABLE_DATABASE, redis_url)) as process:
        yield process


def wait_for(condition: Callable[[], Any]) -> Any:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if found := condition():
            return found
        time.sleep(0.1)
    raise AssertionError("Timed out waiting")


def test_a_sync_goes_on_the_queue_as_json_with_ids_only_and_every_limit_set(
    connection: Redis, forget: Callable[[str], None]
) -> None:
    sync_id, user_id = uuid4(), uuid4()
    forget(str(sync_id))

    RqSyncQueue(sync_queue(connection)).enqueue(sync_id, user_id)

    raw = connection.hget(f"rq:job:{sync_id}", "data")
    assert isinstance(raw, bytes)
    assert json.loads(zlib.decompress(raw)) == [
        "app.sync_job.sync_games",
        None,
        [str(sync_id), str(user_id)],
        {},
    ]
    job = Job.fetch(str(sync_id), connection=connection, serializer=JSONSerializer)
    assert (job.timeout, job.result_ttl, job.failure_ttl, job.ttl) == (
        600,
        0,
        DAY_SECONDS,
        900,
    )
    assert connection.lrange("rq:queue:sync", 0, -1).count(str(sync_id).encode()) == 1


def test_a_job_runs_in_its_own_process_started_by_a_worker_for_this_platform(
    connection: Redis, worker: WorkerProcess, forget: Callable[[str], None]
) -> None:
    key = f"probe:{uuid4()}"
    job = sync_queue(connection).enqueue(probe_jobs.record, key, result_ttl=0)
    forget(job.id)

    seen = json.loads(wait_for(lambda: connection.get(key)))

    assert seen["pid"] not in (os.getpid(), worker.pid)
    assert (seen["argv"] == ["-c"]) is (sys.platform == "darwin")
    wait_for(lambda: not connection.exists(f"rq:job:{job.id}"))
    connection.delete(key)


def test_the_real_sync_job_reaches_its_database_step_through_a_real_worker(
    connection: Redis, worker: WorkerProcess, forget: Callable[[str], None]
) -> None:
    sync_id, user_id = uuid4(), uuid4()
    forget(str(sync_id))

    RqSyncQueue(sync_queue(connection)).enqueue(sync_id, user_id)

    job = Job.fetch(str(sync_id), connection=connection, serializer=JSONSerializer)
    wait_for(lambda: job.get_status(refresh=True) == JobStatus.FAILED)
    failure = job.latest_result()
    assert failure is not None
    assert failure.exc_string is not None
    assert "in sync_games" in failure.exc_string
    assert "sqlalchemy.exc.InterfaceError" in failure.exc_string
    assert "canary-pw-4e7a" not in failure.exc_string
    assert "canary-pw-4e7a" not in worker.output()
    assert 0 < connection.ttl(f"rq:job:{sync_id}") <= DAY_SECONDS
    assert str(sync_id) in worker.output()
    assert str(user_id) not in worker.output()
