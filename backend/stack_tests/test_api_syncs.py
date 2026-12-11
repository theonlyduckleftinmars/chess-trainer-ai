"""No worker runs here: starting a sync puts its job on the queue and the job stays
there, which is all these tests need. `test_import_flow.py` runs a worker.
"""

from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest
from redis import Redis
from sqlalchemy import Engine, select, text, update

from app.db import Database
from stack_tests.api import ApiProcess, TcpProxy
from stack_tests.conftest import api_env
from stack_tests.data import table
from stack_tests.people import Person, call, count, wipe
from stack_tests.stack import Stack
from stack_tests.sync_helpers import (
    add_sync,
    begin,
    forget_jobs,
    link,
    read_sync,
    set_status,
    sync_row,
)

pytestmark = pytest.mark.usefixtures("clean_limits")
PARALLEL = 5
SYNCS = "/syncs"


@pytest.fixture(autouse=True)
def clean_rows(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> Iterator[None]:
    def clean() -> None:
        forget_jobs(admin_engine, redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean()
    yield
    clean()


def sync_ids(admin_engine: Engine, user_id: UUID) -> set[str]:
    sync_jobs = table("sync_jobs")
    with admin_engine.connect() as connection:
        return {
            str(found)
            for found in connection.execute(
                select(sync_jobs.c.id).where(sync_jobs.c.user_id == user_id)
            ).scalars()
        }


def test_a_sync_is_saved_queued_and_answered_with_its_row(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)

    response = begin(api, person_a, "lichess")

    assert response.status_code == 202
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert set(data) == {
        "id",
        "site",
        "status",
        "imported_count",
        "skipped_count",
        "error_code",
        "created_at",
        "updated_at",
    }
    assert (data["site"], data["status"], data["error_code"]) == (
        "lichess",
        "queued",
        None,
    )
    assert (data["imported_count"], data["skipped_count"]) == (0, 0)
    row = sync_row(admin_engine, data["id"])
    assert (row["user_id"], row["status"]) == (person_a.user_id, "queued")
    assert redis_client.exists(f"rq:job:{data['id']}") == 1
    assert data["id"].encode() in redis_client.lrange("rq:queue:sync", 0, -1)
    assert read_sync(api, person_a, data["id"]) == data
    latest = call(api, "GET", f"{SYNCS}/latest", person_a.token).json()["data"]
    assert latest == data


def test_when_the_queue_takes_no_job_the_row_is_failed_and_the_answer_is_a_503(
    admin_engine: Engine, api: ApiProcess, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    redis_client.set("rq:queue:sync", "not a list")
    try:
        response = begin(api, person_a, "lichess")
    finally:
        redis_client.delete("rq:queue:sync")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    latest = call(api, "GET", f"{SYNCS}/latest", person_a.token).json()["data"]
    assert (latest["status"], latest["error_code"]) == ("failed", "queue_unavailable")
    assert begin(api, person_a, "lichess").status_code == 202


def test_a_site_without_a_linked_account_is_refused_and_leaves_nothing(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)

    response = begin(api, person_a, "chesscom")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_not_linked"
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 0


def test_one_sync_at_a_time_for_a_user_whatever_the_site(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    link(api, person_a, "chesscom", "other_player")

    first = begin(api, person_a, "lichess")
    second = begin(api, person_a, "chesscom")
    third = begin(api, person_a, "lichess")

    assert first.status_code == 202
    for refused in (second, third):
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "sync_already_running"
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 1


def test_a_finished_sync_does_not_block_the_next_one(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    first = begin(api, person_a, "lichess").json()["data"]["id"]

    set_status(admin_engine, first, "done")

    assert begin(api, person_a, "lichess").status_code == 202
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 2


def test_simultaneous_starts_make_exactly_one_sync(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)

    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        sent = list(
            pool.map(lambda _: begin(api, person_a, "lichess"), range(PARALLEL))
        )

    assert Counter(r.status_code for r in sent) == {202: 1, 409: PARALLEL - 1}
    assert {r.json()["error"]["code"] for r in sent if r.status_code == 409} == {
        "sync_already_running"
    }
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 1
    [started] = [r.json()["data"]["id"] for r in sent if r.status_code == 202]
    assert redis_client.exists(f"rq:job:{started}") == 1


def test_the_sixth_start_in_an_hour_is_a_429_with_its_own_code(
    api: ApiProcess, redis_client: Redis, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    for _ in range(5):
        started = begin(api, person_a, "lichess")
        assert started.status_code == 202
        set_status(admin_engine, started.json()["data"]["id"], "done")

    refused = begin(api, person_a, "lichess")

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "sync_limit_reached"
    assert 1 <= int(refused.headers["retry-after"]) <= 3600
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 5
    ttl = redis_client.ttl(f"rl:user:{person_a.user_id}:sync")
    assert 3500 < ttl <= 3600


def test_the_hourly_limit_is_per_user(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    link(api, person_b, "lichess", "other_player", admin_engine)
    for _ in range(5):
        started = begin(api, person_a, "lichess")
        set_status(admin_engine, started.json()["data"]["id"], "done")
    assert begin(api, person_a, "lichess").status_code == 429

    assert begin(api, person_b, "lichess").status_code == 202


@pytest.mark.parametrize(
    ("status", "age_minutes", "blocks"),
    [
        ("queued", 0, True),
        ("running", 0, True),
        ("queued", 14, True),
        ("running", 14, True),
        ("queued", 16, False),
        ("running", 16, False),
    ],
)
def test_only_a_live_sync_blocks_a_new_one_and_a_dead_one_is_marked_failed_first(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    status: str,
    age_minutes: int,
    blocks: bool,
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    old = add_sync(admin_engine, person_a.user_id, "lichess", status, age_minutes)

    response = begin(api, person_a, "lichess")

    assert response.status_code == (409 if blocks else 202)
    row = sync_row(admin_engine, old)
    if blocks:
        assert row["status"] == status
    else:
        assert (row["status"], row["error_code"]) == ("failed", "sync_timed_out")
        assert count(admin_engine, "sync_jobs", person_a.user_id) == 2


@pytest.mark.parametrize("status", ["queued", "running"])
def test_a_dead_sync_is_shown_as_failed_without_changing_the_row(
    api: ApiProcess, admin_engine: Engine, person_a: Person, status: str
) -> None:
    old = add_sync(admin_engine, person_a.user_id, "lichess", status, 16)

    shown = read_sync(api, person_a, str(old))
    latest = call(api, "GET", f"{SYNCS}/latest", person_a.token).json()["data"]

    assert (shown["status"], shown["error_code"]) == ("failed", "sync_timed_out")
    assert latest == shown
    assert sync_row(admin_engine, old)["status"] == status


def test_a_live_sync_is_shown_as_it_is(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    old = add_sync(admin_engine, person_a.user_id, "lichess", "running", 14)

    assert read_sync(api, person_a, str(old))["status"] == "running"


def test_starting_a_sync_leaves_only_the_newest_five_rows_of_that_user(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    older = [
        add_sync(admin_engine, person_a.user_id, "lichess", "done") for _ in range(7)
    ]
    stranger = add_sync(admin_engine, person_b.user_id, "lichess", "done")

    started = begin(api, person_a, "lichess").json()["data"]["id"]

    assert sync_ids(admin_engine, person_a.user_id) == {
        *(str(sync_id) for sync_id in older[-4:]),
        started,
    }
    assert sync_ids(admin_engine, person_b.user_id) == {str(stranger)}
    assert read_sync(api, person_a, started)["status"] == "queued"
    gone = call(api, "GET", f"{SYNCS}/{older[0]}", person_a.token)
    assert gone.status_code == 404


def test_a_refused_start_deletes_nothing(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    for _ in range(6):
        add_sync(admin_engine, person_a.user_id, "lichess", "done")
    add_sync(admin_engine, person_a.user_id, "lichess", "running")

    refused = begin(api, person_a, "lichess")

    assert refused.status_code == 409
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 7


def test_the_latest_sync_is_the_newest_and_null_before_any(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    empty = call(api, "GET", f"{SYNCS}/latest", person_a.token)
    assert empty.status_code == 200
    assert empty.json()["data"] is None
    older = add_sync(admin_engine, person_a.user_id, "lichess", "done")
    newer = add_sync(admin_engine, person_a.user_id, "chesscom", "failed")

    latest = call(api, "GET", f"{SYNCS}/latest", person_a.token).json()["data"]

    assert latest["id"] == str(newer)
    assert read_sync(api, person_a, str(older))["site"] == "lichess"


def test_user_b_cannot_see_or_touch_user_as_syncs(
    api: ApiProcess,
    admin_engine: Engine,
    database: Database,
    person_a: Person,
    person_b: Person,
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    mine = begin(api, person_a, "lichess").json()["data"]["id"]

    seen = call(api, "GET", f"{SYNCS}/{mine}", person_b.token)
    latest = call(api, "GET", f"{SYNCS}/latest", person_b.token)
    started = begin(api, person_b, "lichess")

    assert seen.status_code == 404
    assert seen.json()["error"]["code"] == "not_found"
    assert latest.json()["data"] is None
    assert started.status_code == 409
    assert started.json()["error"]["code"] == "account_not_linked"
    sync_jobs = table("sync_jobs")
    with database.transaction(person_b.user_id) as session:
        changed = session.execute(
            update(sync_jobs)
            .where(sync_jobs.c.id == UUID(mine))
            .values(status="failed")
            .returning(sync_jobs.c.id)
        ).all()
    assert changed == []
    assert sync_row(admin_engine, mine)["status"] == "queued"
    assert count(admin_engine, "sync_jobs", person_b.user_id) == 0


def test_user_b_starting_a_sync_for_the_same_username_makes_its_own(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a, "chesscom", "some_player")
    link(api, person_b, "chesscom", "some_player")

    first = begin(api, person_a, "chesscom")
    second = begin(api, person_b, "chesscom")

    assert (first.status_code, second.status_code) == (202, 202)
    assert first.json()["data"]["id"] != second.json()["data"]["id"]
    assert sync_row(admin_engine, second.json()["data"]["id"])["user_id"] == (
        person_b.user_id
    )


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"site": "chess.com"},
        {"site": "LICHESS"},
        {"site": None},
        {"site": "lichess", "user_id": str(uuid4())},
        {"site": "lichess", "id": str(uuid4())},
        {"site": "lichess", "status": "done"},
        "lichess",
        None,
    ],
)
def test_bad_input_is_a_422_and_nothing_is_written(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    body: Any,
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)

    response = call(api, "POST", SYNCS, person_a.token, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 0
    assert redis_client.get(f"rl:user:{person_a.user_id}:sync") is None


@pytest.mark.parametrize("sync_id", ["not-a-uuid", "latest2", "1"])
def test_an_id_that_is_not_a_uuid_is_a_422(
    api: ApiProcess, person_a: Person, sync_id: str
) -> None:
    assert call(api, "GET", f"{SYNCS}/{sync_id}", person_a.token).status_code == 422


def test_an_unknown_id_is_a_404(api: ApiProcess, person_a: Person) -> None:
    assert call(api, "GET", f"{SYNCS}/{uuid4()}", person_a.token).status_code == 404


def test_without_a_valid_token_every_endpoint_is_a_401(api: ApiProcess) -> None:
    for token in (None, "not.a.token"):
        for method, path in (
            ("POST", SYNCS),
            ("GET", f"{SYNCS}/latest"),
            ("GET", f"{SYNCS}/{uuid4()}"),
        ):
            response = call(api, method, path, token, json=None)
            assert response.status_code == 401, (method, path)


def test_a_deleted_users_token_cannot_start_a_sync(
    api: ApiProcess,
    admin_engine: Engine,
    new_person: Callable[[], Person],
) -> None:
    gone = new_person()
    with admin_engine.begin() as connection:
        connection.execute(
            text("delete from auth.users where id = :id"), {"id": gone.user_id}
        )

    response = begin(api, gone, "lichess")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_not_linked"
    assert count(admin_engine, "sync_jobs", gone.user_id) == 0


@pytest.fixture
def through_a_proxy(
    stack: Stack, database_url: str, redis_url: str
) -> Iterator[tuple[ApiProcess, TcpProxy]]:
    target = urlsplit(redis_url)
    proxy = TcpProxy(target.hostname or "127.0.0.1", target.port or 6379)
    proxy.start()
    env = api_env(stack, database_url, f"redis://127.0.0.1:{proxy.port}/0")
    try:
        with ApiProcess(env) as process:
            yield process, proxy
    finally:
        proxy.stop()


def test_when_redis_is_unreachable_starting_a_sync_is_a_503_and_leaves_no_row(
    through_a_proxy: tuple[ApiProcess, TcpProxy],
    admin_engine: Engine,
    person_a: Person,
    api: ApiProcess,
) -> None:
    link(api, person_a, "lichess", "some_player", admin_engine)
    proxy_api, proxy = through_a_proxy
    proxy.stop()

    response = begin(proxy_api, person_a, "lichess")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 0
