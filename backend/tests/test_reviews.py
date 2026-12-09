from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.reviews import (
    QUEUE_UNAVAILABLE,
    RedisReviews,
    day_key,
    enqueue_reserved,
    seconds_left,
)

USER = uuid4()
NOON = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
GAMES = [uuid4() for _ in range(5)]


class FakePipeline:
    def __init__(self, redis: "FakeRedis") -> None:
        self.redis = redis
        self.calls: list[tuple[str, str, int | None]] = []

    def incr(self, key: str) -> None:
        self.calls.append(("incr", key, None))

    def expire(self, key: str, seconds: int) -> None:
        self.calls.append(("expire", key, seconds))

    def execute(self) -> list[int | bool]:
        results: list[int | bool] = []
        for name, key, seconds in self.calls:
            if name == "incr":
                self.redis.counts[key] = self.redis.counts.get(key, 0) + 1
                results.append(self.redis.counts[key])
            else:
                assert seconds is not None
                self.redis.expiries[key] = seconds
                results.append(True)
        return results


class FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.expiries: dict[str, int] = {}

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)


class FakeStore:
    def __init__(self, refuse: set[UUID] | None = None) -> None:
        self.refuse = refuse or set()
        self.calls: list[tuple[Any, ...]] = []

    def reserve(self, user_id: UUID, game_id: UUID) -> bool:
        self.calls.append(("reserve", user_id, game_id))
        return game_id not in self.refuse

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None:
        self.calls.append(("fail", user_id, game_id, code))


class FakeQueue:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.queued: list[tuple[UUID, UUID]] = []

    def enqueue(self, game_id: UUID, user_id: UUID) -> None:
        if self.error is not None:
            raise self.error
        self.queued.append((game_id, user_id))


def reviews(
    store: FakeStore | None = None,
    queue: FakeQueue | None = None,
    redis: FakeRedis | None = None,
    now: datetime = NOON,
) -> tuple[RedisReviews, FakeStore, FakeQueue, FakeRedis]:
    store, queue, redis = (
        store or FakeStore(),
        queue or FakeQueue(),
        redis or FakeRedis(),
    )
    return RedisReviews(store, queue, redis, lambda: now), store, queue, redis  # type: ignore[arg-type]


def test_the_count_is_per_user_and_per_utc_day() -> None:
    other = uuid4()
    late = datetime(2026, 12, 8, 23, 59, 59, tzinfo=UTC)
    next_day = datetime(2026, 12, 9, 0, 0, 0, tzinfo=UTC)

    assert day_key(USER, NOON) == f"rl:user:{USER}:reviews:2026-12-08"
    assert day_key(USER, late) == f"rl:user:{USER}:reviews:2026-12-08"
    assert day_key(USER, next_day) == f"rl:user:{USER}:reviews:2026-12-09"
    assert day_key(other, NOON) != day_key(USER, NOON)


@pytest.mark.parametrize(
    ("now", "left"),
    [
        (datetime(2026, 12, 8, 0, 0, 0, tzinfo=UTC), 86_400),
        (NOON, 43_200),
        (datetime(2026, 12, 8, 23, 59, 59, tzinfo=UTC), 1),
        (datetime(2026, 12, 8, 23, 59, 59, 600_000, tzinfo=UTC), 1),
        (datetime(2026, 12, 31, 18, 0, 0, tzinfo=UTC), 21_600),
    ],
)
def test_the_count_lasts_until_the_end_of_the_utc_day(now: datetime, left: int) -> None:
    assert seconds_left(now) == left


def test_each_game_takes_one_review_and_is_reserved_before_it_is_queued() -> None:
    pending, store, queue, redis = reviews()

    pending.queue(USER, GAMES[:3])

    assert queue.queued == [(game, USER) for game in GAMES[:3]]
    assert [call[0] for call in store.calls] == ["reserve"] * 3
    assert redis.counts == {day_key(USER, NOON): 3}
    assert redis.expiries == {day_key(USER, NOON): 43_200}


def test_nothing_more_is_queued_after_the_thirtieth_review_of_the_day() -> None:
    redis = FakeRedis()
    redis.counts[day_key(USER, NOON)] = 28
    pending, store, queue, _ = reviews(redis=redis)

    pending.queue(USER, GAMES)

    assert queue.queued == [(GAMES[0], USER), (GAMES[1], USER)]
    assert len(store.calls) == 2


def test_a_user_at_the_limit_gets_no_reviews_and_the_next_day_starts_again() -> None:
    redis = FakeRedis()
    redis.counts[day_key(USER, NOON)] = 30
    pending, _, queue, _ = reviews(redis=redis)
    tomorrow, _, queue_tomorrow, _ = reviews(
        redis=redis, now=datetime(2026, 12, 9, 0, 0, 1, tzinfo=UTC)
    )

    pending.queue(USER, GAMES)
    tomorrow.queue(USER, GAMES[:1])

    assert queue.queued == []
    assert queue_tomorrow.queued == [(GAMES[0], USER)]


def test_a_game_that_cannot_be_reserved_is_skipped_and_the_rest_go_on() -> None:
    pending, _, queue, _ = reviews(FakeStore(refuse={GAMES[1]}))

    pending.queue(USER, GAMES[:3])

    assert queue.queued == [(GAMES[0], USER), (GAMES[2], USER)]


def test_a_failed_queueing_marks_the_game_failed_and_is_raised() -> None:
    pending, store, queue, _ = reviews(queue=FakeQueue(ConnectionError("down")))

    with pytest.raises(ConnectionError):
        pending.queue(USER, GAMES)

    assert store.calls == [
        ("reserve", USER, GAMES[0]),
        ("fail", USER, GAMES[0], QUEUE_UNAVAILABLE),
    ]
    assert queue.queued == []


def test_enqueue_reserved_fails_the_game_and_raises_when_the_queue_refuses() -> None:
    store, queue = FakeStore(), FakeQueue(ConnectionError("down"))

    with pytest.raises(ConnectionError):
        enqueue_reserved(store, queue, USER, GAMES[0])

    assert store.calls == [("fail", USER, GAMES[0], "queue_unavailable")]


def test_enqueue_reserved_queues_the_game_for_the_user() -> None:
    store, queue = FakeStore(), FakeQueue()

    enqueue_reserved(store, queue, USER, GAMES[0])

    assert queue.queued == [(GAMES[0], USER)]
    assert store.calls == []
