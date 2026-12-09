"""These need Redis and nothing else: no Supabase stack."""

import asyncio
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from redis import Redis

from app.limits import REVIEWS_PER_DAY
from app.ratelimit import RedisCounter, connect_redis
from app.reviews import RedisReviews, day_key, seconds_left


class Store:
    def reserve(self, user_id: UUID, game_id: UUID) -> bool:
        return True

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None:
        raise AssertionError(code)


class Queue:
    def __init__(self) -> None:
        self.queued: list[UUID] = []

    def enqueue(self, game_id: UUID, user_id: UUID) -> None:
        self.queued.append(game_id)


@pytest.fixture
def redis(redis_url: str) -> Iterator[Redis]:
    client = Redis.from_url(redis_url)
    yield client
    client.close()


@pytest.fixture
def user(redis: Redis) -> Iterator[UUID]:
    user_id = uuid4()
    yield user_id
    redis.delete(day_key(user_id, datetime.now(UTC)))


def games(count: int) -> Sequence[UUID]:
    return [uuid4() for _ in range(count)]


def test_forty_games_started_at_once_queue_exactly_thirty(
    redis: Redis, user: UUID
) -> None:
    queue = Queue()
    reviews = RedisReviews(Store(), queue, redis)
    batches = [games(5) for _ in range(8)]

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda batch: reviews.queue(user, batch), batches))

    assert len(queue.queued) == REVIEWS_PER_DAY
    key = day_key(user, datetime.now(UTC))
    assert int(redis.get(key) or 0) <= 40
    assert 0 < redis.ttl(key) <= seconds_left(datetime.now(UTC)) + 1


def test_the_count_ends_with_the_utc_day_and_belongs_to_one_user(
    redis: Redis, user: UUID
) -> None:
    other = uuid4()
    reviews = RedisReviews(Store(), Queue(), redis)

    reviews.queue(user, games(2))

    assert redis.get(day_key(user, datetime.now(UTC))) == b"2"
    assert redis.get(day_key(other, datetime.now(UTC))) is None
    assert 0 < redis.ttl(day_key(user, datetime.now(UTC))) <= 86_400


def test_the_worker_and_the_api_count_in_the_same_cell(
    redis_url: str, redis: Redis, user: UUID
) -> None:
    async def api_side() -> None:
        client = connect_redis(redis_url)
        try:
            counter = RedisCounter(client)
            now = datetime.now(UTC)
            for _ in range(REVIEWS_PER_DAY - 1):
                await counter.hit(day_key(user, now), seconds_left(now))
        finally:
            await client.aclose()

    asyncio.run(api_side())
    queue = Queue()

    RedisReviews(Store(), queue, redis).queue(user, games(3))

    assert len(queue.queued) == 1
    assert redis.get(day_key(user, datetime.now(UTC))) == b"31"
