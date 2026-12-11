"""A real API, a real sync worker and the real database, with saved answers in place of
the chess sites. Nothing listens to the `analysis` queue, so a queued review stays
queued and the test can look at it.
"""

import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from redis import Redis
from sqlalchemy import Engine

from app.reviews import day_key
from stack_tests.api import ApiProcess
from stack_tests.people import Person, wipe
from stack_tests.review_helpers import queued_for, start_review
from stack_tests.sync_helpers import (
    forget_jobs,
    games_of,
    link,
    seed_games,
    sync_through,
)

pytestmark = pytest.mark.usefixtures("clean_limits", "saved_worker")
LICHESS_USER = "bishop_bender"
SECOND_LICHESS_USER = "second_bender"
JOB_SECONDS = 30.0


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
    gate: Path,
) -> Iterator[None]:
    def clean_up() -> None:
        gate.unlink(missing_ok=True)
        forget_jobs(admin_engine, redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def sync_and_queue(
    api: ApiProcess, redis_client: Redis, person: Person
) -> dict[str, Any]:
    done = sync_through(api, person, "lichess")
    deadline = time.monotonic() + JOB_SECONDS
    while redis_client.exists(f"rq:job:{done['id']}"):
        assert time.monotonic() < deadline, "The sync job never ended"
        time.sleep(0.1)
    return done


def newest(admin_engine: Engine, person: Person, count: int) -> list[str]:
    games = sorted(
        games_of(admin_engine, person.user_id),
        key=lambda game: (game["played_at"], game["id"]),
        reverse=True,
    )
    return [str(game["id"]) for game in games[:count]]


def statuses(admin_engine: Engine, person: Person) -> dict[str, str]:
    return {
        str(game["id"]): game["analysis_status"]
        for game in games_of(admin_engine, person.user_id)
    }


def test_a_sync_queues_a_review_for_each_of_the_newest_ten_games_it_imported(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)

    done = sync_and_queue(api, redis_client, person_a)

    assert (done["status"], done["imported_count"]) == ("done", 60)
    wanted = newest(admin_engine, person_a, 10)
    found = statuses(admin_engine, person_a)
    assert {game for game, status in found.items() if status == "queued"} == set(wanted)
    assert {status for game, status in found.items() if game not in wanted} == {"none"}
    queued = queued_for(redis_client, person_a)
    assert sorted(job[0] for job in queued) == sorted(wanted)
    assert redis_client.get(day_key(person_a.user_id, datetime.now(UTC))) == b"10"
    assert all(
        game["analysis_started_at"] is not None
        for game in games_of(admin_engine, person_a.user_id)
        if str(game["id"]) in wanted
    )


def test_a_second_sync_that_imports_nothing_queues_nothing(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    sync_and_queue(api, redis_client, person_a)

    second = sync_and_queue(api, redis_client, person_a)

    assert (second["status"], second["imported_count"]) == ("done", 0)
    assert len(queued_for(redis_client, person_a)) == 10
    assert redis_client.get(day_key(person_a.user_id, datetime.now(UTC))) == b"10"


def test_a_user_with_twenty_five_reviews_used_gets_five_and_the_sync_still_succeeds(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    redis_client.set(day_key(person_a.user_id, datetime.now(UTC)), 25, ex=3600)

    done = sync_and_queue(api, redis_client, person_a)

    assert (done["status"], done["error_code"], done["imported_count"]) == (
        "done",
        None,
        60,
    )
    wanted = newest(admin_engine, person_a, 5)
    queued = {
        g
        for g, status in statuses(admin_engine, person_a).items()
        if status == "queued"
    }
    assert queued == set(wanted)
    assert len(queued_for(redis_client, person_a)) == 5


def test_a_user_at_the_daily_limit_gets_no_reviews_and_the_sync_still_succeeds(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    redis_client.set(day_key(person_a.user_id, datetime.now(UTC)), 30, ex=3600)

    done = sync_and_queue(api, redis_client, person_a)

    assert (done["status"], done["imported_count"]) == ("done", 60)
    assert set(statuses(admin_engine, person_a).values()) == {"none"}
    assert queued_for(redis_client, person_a) == []


def test_one_users_reviews_do_not_use_up_anothers(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> None:
    redis_client.set(day_key(person_a.user_id, datetime.now(UTC)), 30, ex=3600)
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    link(api, person_b, "lichess", SECOND_LICHESS_USER, admin_engine)

    sync_and_queue(api, redis_client, person_a)
    sync_and_queue(api, redis_client, person_b)

    assert queued_for(redis_client, person_a) == []
    assert len(queued_for(redis_client, person_b)) == 10


def test_games_the_500_game_cap_drops_are_never_queued(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    seed_games(
        admin_engine, person_a.user_id, "lichess", 500, datetime(2027, 1, 1, tzinfo=UTC)
    )

    done = sync_and_queue(api, redis_client, person_a)

    assert (done["status"], done["imported_count"]) == ("done", 0)
    assert queued_for(redis_client, person_a) == []
    assert set(statuses(admin_engine, person_a).values()) == {"none"}


def test_a_sync_and_the_start_endpoint_share_one_limit_of_thirty_a_day(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    sync_and_queue(api, redis_client, person_a)
    idle = [
        game
        for game, status in statuses(admin_engine, person_a).items()
        if status == "none"
    ]

    write_count = f"rl:user:{person_a.user_id}:write"
    started = []
    for game in idle[:20]:
        redis_client.delete(write_count)
        started.append(start_review(api, person_a, game))
    redis_client.delete(write_count)
    refused = start_review(api, person_a, idle[20])

    assert {response.status_code for response in started} == {202}
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "daily_review_limit_reached"
    assert statuses(admin_engine, person_a)[idle[20]] == "none"
    assert len(queued_for(redis_client, person_a)) == 30
