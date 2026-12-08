import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from redis import Redis

from app.jobs import AnalysisQueue
from app.limits import REVIEWS_PER_DAY

QUEUE_UNAVAILABLE = "queue_unavailable"


class Reservations(Protocol):
    def reserve(self, user_id: UUID, game_id: UUID) -> bool: ...

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None: ...


class Reviews(Protocol):
    def queue(self, user_id: UUID, game_ids: Sequence[UUID]) -> None: ...


def day_key(user_id: UUID, now: datetime) -> str:
    return f"rl:user:{user_id}:reviews:{now:%Y-%m-%d}"


def seconds_left(now: datetime) -> int:
    midnight = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, math.ceil((midnight - now).total_seconds()))


def enqueue_reserved(
    store: Reservations, queue: AnalysisQueue, user_id: UUID, game_id: UUID
) -> None:
    try:
        queue.enqueue(game_id, user_id)
    except Exception:
        store.fail(user_id, game_id, QUEUE_UNAVAILABLE)
        raise


class RedisReviews:
    """Queues reviews for games, as many as the user has left today."""

    def __init__(
        self,
        store: Reservations,
        queue: AnalysisQueue,
        redis: Redis,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._queue = queue
        self._redis = redis
        self._now = now

    def _take(self, user_id: UUID) -> bool:
        now = self._now()
        key = day_key(user_id, now)
        pipeline = self._redis.pipeline()
        pipeline.incr(key)
        pipeline.expire(key, seconds_left(now))
        count, _ = pipeline.execute()
        return bool(count <= REVIEWS_PER_DAY)

    def queue(self, user_id: UUID, game_ids: Sequence[UUID]) -> None:
        for game_id in game_ids:
            if not self._take(user_id):
                return
            if self._store.reserve(user_id, game_id):
                enqueue_reserved(self._store, self._queue, user_id, game_id)
