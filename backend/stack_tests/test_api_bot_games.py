"""No worker runs here: starting a game puts its job on the `play` queue and the job
stays there, which is all these tests need. `test_bot_store.py` runs the job's
database steps, and `test_play_worker.py` runs a worker.
"""

from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from redis import Redis
from sqlalchemy import Engine

from app.reviews import day_key
from stack_tests.api import ApiProcess
from stack_tests.bot_helpers import (
    QUEUE,
    add_game,
    forget_games,
    game_ids,
    game_row,
    job_data,
    set_goal,
    set_status,
    start,
)
from stack_tests.people import Person, call, count, wipe

pytestmark = pytest.mark.usefixtures("clean_limits")
PARALLEL = 5
BOT_GAMES = "/bot-games"
SHOWN = {
    "id",
    "site",
    "time_class",
    "your_color",
    "your_source",
    "your_rating",
    "goal_rating",
    "same_group",
    "status",
    "error_code",
    "result",
    "ending",
    "created_at",
    "updated_at",
}


@pytest.fixture(autouse=True)
def clean_rows(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> Iterator[None]:
    def clean() -> None:
        forget_games(admin_engine, redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean()
    yield
    clean()


def test_a_game_is_saved_queued_with_a_server_made_seed_and_answered_with_its_row(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a)

    response = start(api, person_a)

    assert response.status_code == 202
    data = response.json()["data"]
    assert set(data) == SHOWN
    assert (data["status"], data["your_source"], data["error_code"]) == (
        "queued",
        "rating",
        None,
    )
    assert (data["your_rating"], data["goal_rating"], data["same_group"]) == (
        1450,
        1600,
        False,
    )
    row = game_row(admin_engine, data["id"])
    assert (row["user_id"], row["status"], row["model"]) == (
        person_a.user_id,
        "queued",
        "blitz",
    )
    assert 0 <= row["seed"] < 2**63
    assert data["id"].encode() in redis_client.lrange(QUEUE, 0, -1)
    assert job_data(redis_client, data["id"])[2] == [data["id"], str(person_a.user_id)]
    detail = call(api, "GET", f"{BOT_GAMES}/{data['id']}", person_a.token)
    assert detail.json()["data"] == {**data, "moves": None}
    listed = call(api, "GET", BOT_GAMES, person_a.token).json()["data"]
    assert listed == [data]


def test_each_game_gets_its_own_seed(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    set_goal(api, person_a)
    seeds = set()
    for _ in range(3):
        started = start(api, person_a).json()["data"]["id"]
        seeds.add(game_row(admin_engine, started)["seed"])
        set_status(admin_engine, started, "failed")

    assert len(seeds) == 3


@pytest.mark.parametrize(
    "body",
    [
        {"seed": 1},
        {"user_id": str(uuid4())},
        {"status": "done"},
        {"moves": "e2e4"},
        {"your_rating": 3000},
        {"your_color": "red"},
        {"time_class": "ultrabullet"},
    ],
)
def test_the_request_never_sets_the_seed_or_anything_but_site_time_class_and_color(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    body: dict[str, object],
) -> None:
    set_goal(api, person_a)

    response = start(api, person_a, **body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert count(admin_engine, "bot_games", person_a.user_id) == 0


def test_a_site_and_time_control_with_no_goal_is_a_422_and_costs_no_game_of_the_day(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a, "lichess", "rapid")

    response = start(api, person_a)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "goal_needed"
    assert count(admin_engine, "bot_games", person_a.user_id) == 0
    key = day_key(person_a.user_id, datetime.now(UTC), "botgames")
    assert redis_client.get(key) is None


def test_the_goal_is_the_one_for_the_site_and_time_control_asked(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    set_goal(api, person_a, "chesscom", "blitz", current_rating=1000, goal_rating=1200)
    set_goal(api, person_a, "lichess", "classical", current_rating=2000)

    response = start(api, person_a, site="lichess", time_class="classical")

    data = response.json()["data"]
    assert (data["site"], data["time_class"]) == ("lichess", "classical")
    assert (data["your_rating"], data["goal_rating"]) == (2000, 1600)
    assert game_row(admin_engine, data["id"])["model"] == "rapid"


def test_one_game_at_a_time_for_a_user(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a)

    first = start(api, person_a)
    second = start(api, person_a, your_color="black")

    assert first.status_code == 202
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "bot_game_running"
    assert count(admin_engine, "bot_games", person_a.user_id) == 1
    assert (
        redis_client.get(day_key(person_a.user_id, datetime.now(UTC), "botgames"))
        == b"1"
    )


def test_a_finished_game_does_not_block_the_next_one(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    set_goal(api, person_a)
    first = start(api, person_a).json()["data"]["id"]

    set_status(admin_engine, first, "failed")

    assert start(api, person_a).status_code == 202
    assert count(admin_engine, "bot_games", person_a.user_id) == 2


def test_simultaneous_starts_make_exactly_one_game(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a)

    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        sent = list(pool.map(lambda _: start(api, person_a), range(PARALLEL)))

    assert Counter(r.status_code for r in sent) == {202: 1, 409: PARALLEL - 1}
    assert count(admin_engine, "bot_games", person_a.user_id) == 1
    [started] = [r.json()["data"]["id"] for r in sent if r.status_code == 202]
    assert redis_client.exists(f"rq:job:{started}") == 1


def test_the_sixth_game_in_a_day_is_a_429_with_its_own_code_and_a_wait(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a)
    for _ in range(5):
        started = start(api, person_a)
        assert started.status_code == 202
        set_status(admin_engine, started.json()["data"]["id"], "done")

    refused = start(api, person_a)

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "daily_bot_game_limit_reached"
    assert 1 <= int(refused.headers["retry-after"]) <= 86_400
    assert count(admin_engine, "bot_games", person_a.user_id) == 5
    key = day_key(person_a.user_id, datetime.now(UTC), "botgames")
    assert 0 < redis_client.ttl(key) <= 86_400


def test_the_daily_limit_is_per_user_and_apart_from_reviews(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> None:
    set_goal(api, person_a)
    set_goal(api, person_b)
    redis_client.set(day_key(person_a.user_id, datetime.now(UTC)), 30, ex=60)
    for _ in range(5):
        started = start(api, person_a)
        assert started.status_code == 202
        set_status(admin_engine, started.json()["data"]["id"], "done")
    assert start(api, person_a).status_code == 429

    assert start(api, person_b).status_code == 202


def test_a_dead_game_is_shown_failed_and_does_not_block_a_new_one(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    set_goal(api, person_a)
    dead = add_game(admin_engine, person_a.user_id, "running", age_minutes=20)

    shown = call(api, "GET", f"{BOT_GAMES}/{dead}", person_a.token).json()["data"]
    assert (shown["status"], shown["error_code"]) == ("failed", "bot_game_timed_out")
    assert game_row(admin_engine, dead)["status"] == "running"

    response = start(api, person_a)

    assert response.status_code == 202
    row = game_row(admin_engine, dead)
    assert (row["status"], row["error_code"]) == ("failed", "bot_game_timed_out")


@pytest.mark.parametrize(("status", "age_minutes"), [("queued", 14), ("running", 14)])
def test_a_game_that_is_not_old_enough_to_be_dead_still_blocks(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    status: str,
    age_minutes: int,
) -> None:
    set_goal(api, person_a)
    add_game(admin_engine, person_a.user_id, status, age_minutes)

    response = start(api, person_a)

    assert response.status_code == 409


def test_only_the_newest_ten_games_are_kept(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    set_goal(api, person_a)
    ids = [
        add_game(admin_engine, person_a.user_id, age_minutes=100 - n) for n in range(10)
    ]

    started = start(api, person_a).json()["data"]["id"]

    kept = game_ids(admin_engine, person_a.user_id)
    assert len(kept) == 10
    assert UUID(started) in kept
    assert ids[0] not in kept
    assert set(ids[1:]) <= kept
    listed = call(api, "GET", BOT_GAMES, person_a.token).json()["data"]
    assert [item["id"] for item in listed][0] == started
    assert len(listed) == 10


def test_a_game_finished_by_a_worker_reads_back_with_its_moves(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    played = add_game(admin_engine, person_a.user_id)

    detail = call(api, "GET", f"{BOT_GAMES}/{played}", person_a.token).json()["data"]

    assert detail["moves"] == ["e2e4", "e7e5", "g1f3"]
    assert (detail["status"], detail["result"], detail["ending"]) == (
        "done",
        "draw",
        "move_cap",
    )


def test_when_the_queue_takes_no_job_the_row_is_failed_and_the_answer_is_a_503(
    api: ApiProcess, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a)
    redis_client.set(QUEUE, "not a list")
    try:
        response = start(api, person_a)
    finally:
        redis_client.delete(QUEUE)

    assert response.status_code == 503
    latest = call(api, "GET", BOT_GAMES, person_a.token).json()["data"][0]
    assert (latest["status"], latest["error_code"]) == ("failed", "queue_unavailable")
    assert start(api, person_a).status_code == 202


def test_user_b_cannot_read_list_or_delete_user_as_games(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
) -> None:
    mine = add_game(admin_engine, person_a.user_id)

    read = call(api, "GET", f"{BOT_GAMES}/{mine}", person_b.token)
    listed = call(api, "GET", BOT_GAMES, person_b.token)
    deleted = call(api, "DELETE", f"{BOT_GAMES}/{mine}", person_b.token)

    assert read.status_code == 404
    assert read.json()["error"]["code"] == "not_found"
    assert str(mine) not in read.text
    assert listed.json()["data"] == []
    assert str(mine) not in listed.text
    assert deleted.status_code == 404
    assert game_ids(admin_engine, person_a.user_id) == {mine}
    assert call(api, "GET", f"{BOT_GAMES}/{mine}", person_a.token).status_code == 200


def test_user_b_cannot_start_a_game_from_user_as_goal_and_starts_only_their_own(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
) -> None:
    set_goal(api, person_a, current_rating=2000, goal_rating=2200)

    refused = start(api, person_b)

    assert refused.status_code == 422
    assert count(admin_engine, "bot_games", person_b.user_id) == 0
    set_goal(api, person_b, current_rating=900, goal_rating=1000)
    started = start(api, person_b).json()["data"]
    assert (started["your_rating"], started["goal_rating"]) == (900, 1000)
    assert count(admin_engine, "bot_games", person_a.user_id) == 0
    assert start(api, person_a).status_code == 202
    assert game_ids(admin_engine, person_b.user_id) == {UUID(started["id"])}


def test_user_bs_running_game_does_not_block_user_a(
    api: ApiProcess, person_a: Person, person_b: Person
) -> None:
    set_goal(api, person_a)
    set_goal(api, person_b)

    assert start(api, person_b).status_code == 202

    assert start(api, person_a).status_code == 202


def test_deleting_own_game_removes_it_and_a_second_try_is_a_404(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    played = add_game(admin_engine, person_a.user_id)

    first = call(api, "DELETE", f"{BOT_GAMES}/{played}", person_a.token)
    second = call(api, "DELETE", f"{BOT_GAMES}/{played}", person_a.token)

    assert first.status_code == 200
    assert first.json()["data"] is None
    assert second.status_code == 404
    assert game_ids(admin_engine, person_a.user_id) == set()


def test_without_a_valid_token_every_route_is_a_401(api: ApiProcess) -> None:
    some = uuid4()
    for method, path in (
        ("POST", BOT_GAMES),
        ("GET", BOT_GAMES),
        ("GET", f"{BOT_GAMES}/{some}"),
        ("DELETE", f"{BOT_GAMES}/{some}"),
    ):
        for token in (None, "not.a.token"):
            assert call(api, method, path, token).status_code == 401, (method, path)


def test_starting_counts_against_the_write_limit_and_reading_against_the_read_limit(
    api: ApiProcess, redis_client: Redis, person_a: Person
) -> None:
    set_goal(api, person_a)
    redis_client.delete(f"rl:user:{person_a.user_id}:write")

    start(api, person_a)
    call(api, "GET", BOT_GAMES, person_a.token)

    assert redis_client.get(f"rl:user:{person_a.user_id}:write") == b"1"
    assert redis_client.get(f"rl:user:{person_a.user_id}:read") == b"1"
