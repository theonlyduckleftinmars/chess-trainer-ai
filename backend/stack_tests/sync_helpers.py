import json
import time
import zlib
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import httpx2
from redis import Redis
from sqlalchemy import Engine, func, insert, select, update

from app.game_check import ImportedGame
from stack_tests.api import ApiProcess
from stack_tests.data import SOME_MOVES, table
from stack_tests.people import Person, call

POLL_SECONDS = 0.4
WAIT_SECONDS = 60.0
RQ_FINISH_SECONDS = 10.0
OVER = ("done", "failed")


def link(
    api: ApiProcess,
    person: Person,
    site: str,
    username: str,
    admin_engine: Engine | None = None,
) -> None:
    response = call(
        api,
        "PUT",
        f"/chess-accounts/{site}",
        person.token,
        json={"username": username},
    )
    assert response.status_code == 200, response.text
    if admin_engine is not None:
        accounts = table("chess_accounts")
        with admin_engine.begin() as connection:
            connection.execute(
                update(accounts)
                .where(accounts.c.user_id == person.user_id, accounts.c.site == site)
                .values(verified_at=func.now())
            )


def begin(api: ApiProcess, person: Person, site: str) -> httpx2.Response:
    return call(api, "POST", "/syncs", person.token, json={"site": site})


def read_sync(api: ApiProcess, person: Person, sync_id: str) -> dict[str, Any]:
    response = call(api, "GET", f"/syncs/{sync_id}", person.token)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def wait_for_status(
    api: ApiProcess, person: Person, sync_id: str, wanted: tuple[str, ...]
) -> dict[str, Any]:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        data = read_sync(api, person, sync_id)
        if data["status"] in wanted:
            return data
        time.sleep(POLL_SECONDS)
    raise AssertionError(f"The sync did not reach {wanted}: {data}")


def sync_through(api: ApiProcess, person: Person, site: str) -> dict[str, Any]:
    started = begin(api, person, site)
    assert started.status_code == 202, started.text
    return wait_for_status(api, person, started.json()["data"]["id"], OVER)


def games_of(admin_engine: Engine, user_id: UUID) -> list[Any]:
    games = table("games")
    with admin_engine.connect() as connection:
        return list(
            connection.execute(
                select(games).where(games.c.user_id == user_id)
            ).mappings()
        )


def seed_games(
    admin_engine: Engine,
    user_id: UUID,
    site: str,
    count: int,
    first: datetime,
    prefix: str = "seed",
) -> None:
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("games")),
            [
                {
                    "user_id": user_id,
                    "site": site,
                    "external_id": f"{prefix}-{n}",
                    "played_at": first + timedelta(minutes=n),
                    "time_class": "blitz",
                    "user_color": "white",
                    "result": "win",
                    "user_rating": 1000,
                    "opponent_rating": 1000,
                    "moves": SOME_MOVES,
                }
                for n in range(count)
            ],
        )


def add_sync(
    admin_engine: Engine,
    user_id: UUID,
    site: str,
    status: str,
    age_minutes: int = 0,
) -> UUID:
    sync_jobs = table("sync_jobs")
    with admin_engine.begin() as connection:
        created: UUID = connection.execute(
            insert(sync_jobs)
            .values(
                user_id=user_id,
                site=site,
                status=status,
                updated_at=func.now() - timedelta(minutes=age_minutes),
            )
            .returning(sync_jobs.c.id)
        ).scalar_one()
    return created


def set_status(admin_engine: Engine, sync_id: UUID | str, status: str) -> None:
    sync_jobs = table("sync_jobs")
    with admin_engine.begin() as connection:
        connection.execute(
            update(sync_jobs).where(sync_jobs.c.id == sync_id).values(status=status)
        )


def sync_row(admin_engine: Engine, sync_id: UUID | str) -> Any:
    sync_jobs = table("sync_jobs")
    with admin_engine.connect() as connection:
        return (
            connection.execute(select(sync_jobs).where(sync_jobs.c.id == sync_id))
            .mappings()
            .one_or_none()
        )


def forget_reviews(connection: Redis, *user_ids: UUID) -> None:
    wanted = {str(user_id) for user_id in user_ids}
    for entry in connection.lrange("rq:queue:analysis", 0, -1):
        job_id = entry.decode() if isinstance(entry, bytes) else entry
        raw = connection.hget(f"rq:job:{job_id}", "data")
        if isinstance(raw, bytes) and json.loads(zlib.decompress(raw))[2][1] in wanted:
            connection.delete(f"rq:job:{job_id}", f"rq:results:{job_id}")
            connection.lrem("rq:queue:analysis", 0, job_id)
            connection.zrem("rq:failed:analysis", job_id)


def wait_for_rq(connection: Redis, job_id: str) -> None:
    deadline = time.monotonic() + RQ_FINISH_SECONDS
    while (
        connection.hget(f"rq:job:{job_id}", "status") == b"started"
        and time.monotonic() < deadline
    ):
        time.sleep(0.05)


def forget_jobs(admin_engine: Engine, connection: Redis, *user_ids: UUID) -> None:
    forget_reviews(connection, *user_ids)
    sync_jobs = table("sync_jobs")
    with admin_engine.connect() as database:
        ids = database.execute(
            select(sync_jobs.c.id).where(sync_jobs.c.user_id.in_(user_ids))
        ).scalars()
        for sync_id in ids:
            wait_for_rq(connection, str(sync_id))
            connection.delete(f"rq:job:{sync_id}", f"rq:results:{sync_id}")
            for queue in ("sync", "sync-auto"):
                connection.lrem(f"rq:queue:{queue}", 0, str(sync_id))
                connection.zrem(f"rq:failed:{queue}", str(sync_id))


def imported_game(number: int, played_at: datetime) -> ImportedGame:
    return ImportedGame(
        external_id=f"made-{number}",
        played_at=played_at,
        time_class="rapid",
        user_color="black",
        result="loss",
        user_rating=1200,
        opponent_rating=1250,
        moves=SOME_MOVES,
    )
