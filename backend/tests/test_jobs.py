from datetime import timedelta
from unittest.mock import MagicMock
from uuid import uuid4

from redis import Redis
from rq.serializers import JSONSerializer

from app import jobs
from app.analysis_state import ANALYSIS_QUEUED_DEAD_AFTER, ANALYSIS_RUNNING_DEAD_AFTER
from app.bot_state import BOT_GAME_DEAD_AFTER
from app.sync_state import SYNC_DEAD_AFTER

RQ_KILL_AFTER = timedelta(seconds=60)


def test_a_sync_is_queued_with_ids_only_and_every_timeout_and_ttl_set() -> None:
    queue = MagicMock()
    sync_id, user_id = uuid4(), uuid4()

    jobs.RqSyncQueue(queue).enqueue(sync_id, user_id)

    queue.enqueue.assert_called_once_with(
        "app.sync_job.sync_games",
        str(sync_id),
        str(user_id),
        job_id=str(sync_id),
        job_timeout=600,
        result_ttl=0,
        failure_ttl=86_400,
        ttl=900,
    )


def test_a_scheduled_sync_carries_the_flag_and_every_other_limit_of_a_manual_one() -> (
    None
):
    queue = MagicMock()
    sync_id, user_id = uuid4(), uuid4()

    jobs.RqSyncQueue(queue, scheduled=True).enqueue(sync_id, user_id)

    queue.enqueue.assert_called_once_with(
        "app.sync_job.sync_games",
        str(sync_id),
        str(user_id),
        scheduled=True,
        job_id=str(sync_id),
        job_timeout=600,
        result_ttl=0,
        failure_ttl=86_400,
        ttl=900,
    )


def test_the_sync_auto_queue_uses_the_json_serializer_and_its_own_name() -> None:
    queue = jobs.sync_auto_queue(Redis.from_url("redis://127.0.0.1:1/0"))

    assert queue.name == "sync-auto"
    assert queue.serializer is JSONSerializer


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


def test_a_review_is_queued_with_ids_only_and_every_timeout_and_ttl_set() -> None:
    queue = MagicMock()
    game_id, user_id = uuid4(), uuid4()

    jobs.RqAnalysisQueue(queue).enqueue(game_id, user_id)

    queue.enqueue.assert_called_once_with(
        "app.analysis_job.analyze_game",
        str(game_id),
        str(user_id),
        job_timeout=960,
        result_ttl=0,
        failure_ttl=86_400,
        ttl=21_600,
    )


def test_a_review_and_the_kill_after_it_end_before_its_row_could_be_called_dead() -> (
    None
):
    longest = timedelta(seconds=jobs.ANALYSIS_TIMEOUT_SECONDS) + RQ_KILL_AFTER

    assert longest < ANALYSIS_RUNNING_DEAD_AFTER
    assert (
        timedelta(seconds=jobs.ANALYSIS_QUEUE_TTL_SECONDS) == ANALYSIS_QUEUED_DEAD_AFTER
    )


def test_the_analysis_queue_uses_the_json_serializer_and_its_own_name() -> None:
    queue = jobs.analysis_queue(Redis.from_url("redis://127.0.0.1:1/0"))

    assert queue.name == "analysis"
    assert queue.serializer is JSONSerializer


def test_a_bot_game_is_queued_with_ids_only_under_its_own_id_and_every_limit_set() -> (
    None
):
    queue = MagicMock()
    game_id, user_id = uuid4(), uuid4()

    jobs.RqPlayQueue(queue).enqueue(game_id, user_id)

    queue.enqueue.assert_called_once_with(
        "app.bot_job.play_game",
        str(game_id),
        str(user_id),
        job_id=str(game_id),
        job_timeout=120,
        result_ttl=0,
        failure_ttl=86_400,
        ttl=900,
    )


def test_a_bot_game_and_the_kill_after_it_end_before_its_row_could_be_called_dead() -> (
    None
):
    longest = timedelta(seconds=jobs.PLAY_TIMEOUT_SECONDS) + RQ_KILL_AFTER

    assert longest < BOT_GAME_DEAD_AFTER
    assert timedelta(seconds=jobs.PLAY_QUEUE_TTL_SECONDS) <= BOT_GAME_DEAD_AFTER


def test_the_play_queue_uses_the_json_serializer_and_its_own_name() -> None:
    queue = jobs.play_queue(Redis.from_url("redis://127.0.0.1:1/0"))

    assert queue.name == "play"
    assert queue.serializer is JSONSerializer
