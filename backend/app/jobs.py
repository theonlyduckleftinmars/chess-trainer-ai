from typing import Protocol
from uuid import UUID

from redis import Redis
from rq import Queue

from app.analysis_state import ANALYSIS_QUEUED_DEAD_AFTER
from app.bot_state import BOT_GAME_DEAD_AFTER
from app.sync_state import SYNC_DEAD_AFTER

SYNC_JOB = "app.sync_job.sync_games"
ANALYSIS_JOB = "app.analysis_job.analyze_game"
PLAY_JOB = "app.bot_job.play_game"
SYNC_QUEUE = "sync"
SYNC_AUTO_QUEUE = "sync-auto"
ANALYSIS_QUEUE = "analysis"
PLAY_QUEUE = "play"
SERIALIZER = "json"
SYNC_TIMEOUT_SECONDS = 600
SYNC_QUEUE_TTL_SECONDS = int(SYNC_DEAD_AFTER.total_seconds())
ANALYSIS_TIMEOUT_SECONDS = 960
ANALYSIS_QUEUE_TTL_SECONDS = int(ANALYSIS_QUEUED_DEAD_AFTER.total_seconds())
PLAY_TIMEOUT_SECONDS = 120
PLAY_QUEUE_TTL_SECONDS = int(BOT_GAME_DEAD_AFTER.total_seconds())
FAILURE_TTL_SECONDS = 86_400
REDIS_TIMEOUT_SECONDS = 1.0


class SyncQueue(Protocol):
    def enqueue(self, sync_id: UUID, user_id: UUID) -> None: ...


class AnalysisQueue(Protocol):
    def enqueue(self, game_id: UUID, user_id: UUID) -> None: ...


class PlayQueue(Protocol):
    def enqueue(self, bot_game_id: UUID, user_id: UUID) -> None: ...


def api_connection(url: str) -> Redis:
    return Redis.from_url(
        url,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
    )


def sync_queue(connection: Redis) -> Queue:
    return Queue(SYNC_QUEUE, connection=connection, serializer=SERIALIZER)


def sync_auto_queue(connection: Redis) -> Queue:
    return Queue(SYNC_AUTO_QUEUE, connection=connection, serializer=SERIALIZER)


def analysis_queue(connection: Redis) -> Queue:
    return Queue(ANALYSIS_QUEUE, connection=connection, serializer=SERIALIZER)


def play_queue(connection: Redis) -> Queue:
    return Queue(PLAY_QUEUE, connection=connection, serializer=SERIALIZER)


class RqSyncQueue:
    def __init__(self, queue: Queue, scheduled: bool = False) -> None:
        self._queue = queue
        self._scheduled = scheduled

    def enqueue(self, sync_id: UUID, user_id: UUID) -> None:
        self._queue.enqueue(
            SYNC_JOB,
            str(sync_id),
            str(user_id),
            **({"scheduled": True} if self._scheduled else {}),
            job_id=str(sync_id),
            job_timeout=SYNC_TIMEOUT_SECONDS,
            result_ttl=0,
            failure_ttl=FAILURE_TTL_SECONDS,
            ttl=SYNC_QUEUE_TTL_SECONDS,
        )


class RqAnalysisQueue:
    def __init__(self, queue: Queue) -> None:
        self._queue = queue

    def enqueue(self, game_id: UUID, user_id: UUID) -> None:
        self._queue.enqueue(
            ANALYSIS_JOB,
            str(game_id),
            str(user_id),
            job_timeout=ANALYSIS_TIMEOUT_SECONDS,
            result_ttl=0,
            failure_ttl=FAILURE_TTL_SECONDS,
            ttl=ANALYSIS_QUEUE_TTL_SECONDS,
        )


class RqPlayQueue:
    def __init__(self, queue: Queue) -> None:
        self._queue = queue

    def enqueue(self, bot_game_id: UUID, user_id: UUID) -> None:
        self._queue.enqueue(
            PLAY_JOB,
            str(bot_game_id),
            str(user_id),
            job_id=str(bot_game_id),
            job_timeout=PLAY_TIMEOUT_SECONDS,
            result_ttl=0,
            failure_ttl=FAILURE_TTL_SECONDS,
            ttl=PLAY_QUEUE_TTL_SECONDS,
        )
