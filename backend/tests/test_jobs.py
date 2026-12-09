from datetime import timedelta
from unittest.mock import MagicMock
from uuid import uuid4

from redis import Redis
from rq.serializers import JSONSerializer

from app import jobs
from app.sync_job import sync_games
from app.sync_state import SYNC_DEAD_AFTER

RQ_KILL_AFTER = timedelta(seconds=60)


def test_a_sync_is_queued_with_ids_only_and_every_timeout_and_ttl_set() -> None:
    queue = MagicMock()
    sync_id, user_id = uuid4(), uuid4()

    jobs.RqSyncQueue(queue).enqueue(sync_id, user_id)

    queue.enqueue.assert_called_once_with(
        sync_games,
        str(sync_id),
        str(user_id),
        job_id=str(sync_id),
        job_timeout=600,
        result_ttl=0,
        failure_ttl=86_400,
        ttl=900,
    )


def test_a_job_and_the_kill_after_it_end_before_its_row_could_be_called_dead() -> None:
    longest = timedelta(seconds=jobs.SYNC_TIMEOUT_SECONDS) + RQ_KILL_AFTER

    assert longest < SYNC_DEAD_AFTER
    assert timedelta(seconds=jobs.SYNC_QUEUE_TTL_SECONDS) <= SYNC_DEAD_AFTER


def test_the_sync_queue_uses_the_json_serializer_and_its_own_name() -> None:
    queue = jobs.sync_queue(Redis.from_url("redis://127.0.0.1:1/0"))

    assert queue.name == "sync"
    assert queue.serializer is JSONSerializer


def test_the_api_connection_gives_up_quickly() -> None:
    connection = jobs.api_connection("redis://127.0.0.1:1/0")

    kwargs = connection.connection_pool.connection_kwargs
    assert kwargs["socket_timeout"] == 1.0
    assert kwargs["socket_connect_timeout"] == 1.0
