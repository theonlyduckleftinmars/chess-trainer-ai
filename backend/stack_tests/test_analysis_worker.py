"""These need Redis and nothing else: no Supabase stack. They put jobs on the real
`analysis` queue, so run them against a Redis no other worker is listening to.
"""

import json
import time
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from redis import Redis
from rq.job import Job, JobStatus
from rq.serializers import JSONSerializer

from app.jobs import RqAnalysisQueue, analysis_queue
from stack_tests.api import WorkerProcess
from stack_tests.conftest import worker_env
from tests.fake_install import install_fake

UNREACHABLE_DATABASE = "postgresql+pg8000://app_api:canary-pw-8d2c@127.0.0.1:1/postgres"
WAIT_SECONDS = 30.0
DAY_SECONDS = 86_400
QUEUE_KEY = "rq:queue:analysis"


@pytest.fixture
def connection(redis_url: str) -> Iterator[Redis]:
    client = Redis.from_url(redis_url)
    yield client
    client.close()


@pytest.fixture
def queued(connection: Redis) -> Iterator[Callable[[], str]]:
    before = {entry for entry in connection.lrange(QUEUE_KEY, 0, -1)}
    seen: list[str] = []

    def newest() -> str:
        [found] = [
            entry
            for entry in connection.lrange(QUEUE_KEY, 0, -1)
            if entry not in before
        ]
        job_id = found.decode() if isinstance(found, bytes) else found
        seen.append(job_id)
        return job_id

    yield newest
    for job_id in seen:
        connection.delete(f"rq:job:{job_id}", f"rq:results:{job_id}")
        connection.lrem(QUEUE_KEY, 0, job_id)
        connection.zrem("rq:failed:analysis", job_id)


def wait_for(condition: Callable[[], Any]) -> Any:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if found := condition():
            return found
        time.sleep(0.1)
    raise AssertionError("Timed out waiting")


def test_a_review_goes_on_the_queue_as_json_with_ids_only_and_every_limit_set(
    connection: Redis, queued: Callable[[], str]
) -> None:
    game_id, user_id = uuid4(), uuid4()

    RqAnalysisQueue(analysis_queue(connection)).enqueue(game_id, user_id)

    job_id = queued()
    raw = connection.hget(f"rq:job:{job_id}", "data")
    assert isinstance(raw, bytes)
    assert json.loads(zlib.decompress(raw)) == [
        "app.analysis_job.analyze_game",
        None,
        [str(game_id), str(user_id)],
        {},
    ]
    job = Job.fetch(job_id, connection=connection, serializer=JSONSerializer)
    assert (job.timeout, job.result_ttl, job.failure_ttl, job.ttl) == (
        960,
        0,
        DAY_SECONDS,
        21_600,
    )


def test_the_real_review_job_reaches_its_database_step_through_a_real_worker(
    connection: Redis, redis_url: str, queued: Callable[[], str]
) -> None:
    user_id = uuid4()
    RqAnalysisQueue(analysis_queue(connection)).enqueue(uuid4(), user_id)
    job_id = queued()
    env = worker_env(UNREACHABLE_DATABASE, redis_url)

    with WorkerProcess(env, queue="analysis") as worker:
        job = Job.fetch(job_id, connection=connection, serializer=JSONSerializer)
        wait_for(lambda: job.get_status(refresh=True) == JobStatus.FAILED)
        failure = job.latest_result()
        assert failure is not None
        assert failure.exc_string is not None
        assert "in analyze_game" in failure.exc_string
        assert "sqlalchemy.exc.InterfaceError" in failure.exc_string
        assert "canary-pw-8d2c" not in failure.exc_string
        assert "canary-pw-8d2c" not in worker.output()
        assert str(user_id) not in worker.output()
        assert 0 < connection.ttl(f"rq:job:{job_id}") <= DAY_SECONDS


def test_the_analysis_worker_refuses_to_start_on_any_other_engine_version(
    redis_url: str, tmp_path: Path
) -> None:
    other = install_fake(tmp_path, name="Stockfish 18")
    env = {
        **worker_env(UNREACHABLE_DATABASE, redis_url),
        "STOCKFISH_PATH": str(other.path),
    }

    with pytest.raises(RuntimeError) as refused:
        with WorkerProcess(env, queue="analysis"):
            pass

    assert "Cannot start: Need Stockfish 19, but the engine is 'Stockfish 18'." in str(
        refused.value
    )
    assert "canary-pw-8d2c" not in str(refused.value)


def test_the_sync_worker_does_not_need_an_engine(
    redis_url: str, tmp_path: Path
) -> None:
    env = {
        **worker_env(UNREACHABLE_DATABASE, redis_url),
        "STOCKFISH_PATH": str(tmp_path / "missing"),
    }

    with WorkerProcess(env, queue="sync") as worker:
        assert "Listening on" in worker.output()
