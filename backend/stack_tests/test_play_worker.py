"""These need Redis and nothing else: no Supabase stack. They put jobs on the real
`play` and `analysis` queues, so run them against a Redis no other worker is
listening to. The engine is a stand-in that only answers the startup check.
"""

import json
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from redis import Redis
from rq.job import Job, JobStatus
from rq.serializers import JSONSerializer

from app.jobs import RqAnalysisQueue, RqPlayQueue, analysis_queue, play_queue
from stack_tests.api import WorkerProcess
from stack_tests.conftest import worker_env
from stack_tests.test_analysis_worker import wait_for
from tests.fake_install import install_fake

UNREACHABLE_DATABASE = "postgresql+pg8000://app_api:canary-pw-4c7e@127.0.0.1:1/postgres"
DAY_SECONDS = 86_400
QUEUES = {"play": "rq:queue:play", "analysis": "rq:queue:analysis"}


@pytest.fixture
def connection(redis_url: str) -> Iterator[Redis]:
    client = Redis.from_url(redis_url)
    yield client
    client.close()


def waiting(connection: Redis, name: str) -> set[str]:
    return {
        entry.decode() if isinstance(entry, bytes) else entry
        for entry in connection.lrange(QUEUES[name], 0, -1)
    }


@pytest.fixture
def queued(connection: Redis) -> Iterator[Callable[[str], set[str]]]:
    """The jobs that came on a queue since the test began."""
    before = {name: waiting(connection, name) for name in QUEUES}
    seen: list[tuple[str, str]] = []

    def new(name: str) -> set[str]:
        found = waiting(connection, name) - before[name]
        seen.extend((name, job_id) for job_id in found)
        return found

    yield new
    for name, job_id in seen:
        connection.delete(f"rq:job:{job_id}", f"rq:results:{job_id}")
        connection.lrem(QUEUES[name], 0, job_id)
        connection.zrem(f"rq:failed:{name}", job_id)


def test_a_bot_game_goes_on_the_queue_as_json_with_ids_only_and_every_limit_set(
    connection: Redis, queued: Callable[[str], set[str]]
) -> None:
    game_id, user_id = uuid4(), uuid4()

    RqPlayQueue(play_queue(connection)).enqueue(game_id, user_id)

    assert queued("play") == {str(game_id)}
    raw = connection.hget(f"rq:job:{game_id}", "data")
    assert isinstance(raw, bytes)
    assert json.loads(zlib.decompress(raw)) == [
        "app.bot_job.play_game",
        None,
        [str(game_id), str(user_id)],
        {},
    ]
    job = Job.fetch(str(game_id), connection=connection, serializer=JSONSerializer)
    assert (job.timeout, job.result_ttl, job.failure_ttl, job.ttl) == (
        120,
        0,
        DAY_SECONDS,
        900,
    )


def test_the_analysis_worker_takes_a_play_job_after_every_review_job(
    connection: Redis,
    redis_url: str,
    tmp_path: Path,
    queued: Callable[[str], set[str]],
) -> None:
    play_id, user_id = uuid4(), uuid4()
    RqPlayQueue(play_queue(connection)).enqueue(play_id, user_id)
    for _ in range(2):
        RqAnalysisQueue(analysis_queue(connection)).enqueue(uuid4(), uuid4())
    reviews = queued("analysis")
    assert queued("play") == {str(play_id)}
    assert len(reviews) == 2
    env = {
        **worker_env(UNREACHABLE_DATABASE, redis_url),
        "STOCKFISH_PATH": str(install_fake(tmp_path).path),
    }

    with WorkerProcess(env, queue="analysis") as worker:
        jobs = {
            job_id: Job.fetch(job_id, connection=connection, serializer=JSONSerializer)
            for job_id in (*reviews, str(play_id))
        }
        wait_for(
            lambda: all(
                job.get_status(refresh=True) == JobStatus.FAILED
                for job in jobs.values()
            )
        )
        failure = jobs[str(play_id)].latest_result()
        assert failure is not None
        assert failure.exc_string is not None
        assert "in play_game" in failure.exc_string
        assert "sqlalchemy.exc.InterfaceError" in failure.exc_string
        assert "canary-pw-4c7e" not in failure.exc_string
        assert "canary-pw-4c7e" not in worker.output()
        assert str(user_id) not in worker.output()

    started = {
        job_id: Job.fetch(
            job_id, connection=connection, serializer=JSONSerializer
        ).started_at
        for job_id in jobs
    }
    played = started.pop(str(play_id))
    assert played is not None
    assert all(at is not None and at < played for at in started.values())
