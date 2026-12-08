import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from redis.asyncio import Redis as AsyncRedis

from app.ratelimit import WINDOW_SECONDS, RedisCounter, connect_redis

KEY = "rl:test:counter"

Scenario = Callable[[RedisCounter, "AsyncRedis"], Awaitable[Any]]


def run(redis_url: str, scenario: Scenario) -> Any:
    async def main() -> Any:
        client = connect_redis(redis_url)
        try:
            return await scenario(RedisCounter(client), client)
        finally:
            await client.aclose()

    return asyncio.run(main())


@pytest.fixture(autouse=True)
def clean_keys(clean_limits: None) -> None:
    return None


def test_parallel_hits_are_counted_exactly_once_each(redis_url: str) -> None:
    async def scenario(counter: RedisCounter, client: AsyncRedis) -> Any:
        hits = await asyncio.gather(
            *(counter.hit(KEY, WINDOW_SECONDS) for _ in range(300))
        )
        return hits, await client.ttl(KEY)

    hits, ttl = run(redis_url, scenario)

    assert sorted(count for count, _ in hits) == list(range(1, 301))
    assert 1 <= ttl <= WINDOW_SECONDS
    assert all(1 <= left <= WINDOW_SECONDS for _, left in hits)


def test_a_counter_that_somehow_has_no_expiry_gets_one(redis_url: str) -> None:
    async def scenario(counter: RedisCounter, client: AsyncRedis) -> Any:
        await client.set(KEY, 5)
        assert await client.ttl(KEY) == -1
        count, left = await counter.hit(KEY, 30)
        return count, left, await client.ttl(KEY)

    count, left, ttl = run(redis_url, scenario)

    assert count == 6
    assert 1 <= left <= 30
    assert 1 <= ttl <= 30


def test_the_window_ends_and_the_count_starts_again(redis_url: str) -> None:
    async def scenario(counter: RedisCounter, client: AsyncRedis) -> Any:
        first = await counter.hit(KEY, 1)
        await asyncio.sleep(1.3)
        return first, await counter.hit(KEY, 1)

    first, second = run(redis_url, scenario)

    assert first[0] == 1
    assert second[0] == 1


def test_later_hits_do_not_extend_the_window(redis_url: str) -> None:
    async def scenario(counter: RedisCounter, client: AsyncRedis) -> Any:
        await counter.hit(KEY, 3)
        await asyncio.sleep(1.2)
        return await counter.hit(KEY, 3)

    count, left = run(redis_url, scenario)

    assert count == 2
    assert left <= 2


def test_keys_are_independent(redis_url: str) -> None:
    async def scenario(counter: RedisCounter, client: AsyncRedis) -> Any:
        await counter.hit(KEY, 30)
        await counter.hit(KEY, 30)
        return await counter.hit(f"{KEY}:other", 30)

    count, _ = run(redis_url, scenario)

    assert count == 1
