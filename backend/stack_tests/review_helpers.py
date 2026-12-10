import json
import os
import subprocess
import time
import zlib
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx2
from redis import Redis
from sqlalchemy import Engine, func, insert, null, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call

FOOLS_MATE = "f2f3 e7e5 g2g4 d8h4"
FOOLS_EVALS: list[dict[str, Any]] = [
    {"cp": 28, "best": "e2e4"},
    {"cp": -71, "best": "e7e5"},
    {"cp": -68, "best": "b1c3"},
    {"mate": -1, "best": "d8h4"},
    {"end": "checkmate"},
]
DROP_OF_TWELVE: list[dict[str, Any]] = [
    {"cp": 0, "best": "e2e4"},
    {"cp": -131, "best": "e7e5"},
]
POLL_SECONDS = 0.3
WAIT_SECONDS = 90.0
START = datetime(2026, 6, 1, tzinfo=UTC)


def add_game(
    admin_engine: Engine,
    user_id: UUID,
    *,
    number: int = 0,
    site: str = "chesscom",
    moves: str = FOOLS_MATE,
    status: str = "none",
    age_minutes: int | None = None,
    played_at: datetime | None = None,
    time_class: str = "rapid",
    user_color: str = "white",
    result: str = "win",
) -> UUID:
    accounts, games = table("chess_accounts"), table("games")
    with admin_engine.begin() as connection:
        connection.execute(
            pg_insert(accounts)
            .values(user_id=user_id, site=site, username=f"player_{site}")
            .on_conflict_do_nothing()
        )
        started = (
            None if age_minutes is None else func.now() - timedelta(minutes=age_minutes)
        )
        created: UUID = connection.execute(
            insert(games)
            .values(
                user_id=user_id,
                site=site,
                external_id=f"review-{number}",
                played_at=played_at or START + timedelta(minutes=number),
                time_class=time_class,
                user_color=user_color,
                result=result,
                user_rating=1000,
                opponent_rating=1000,
                moves=moves,
                analysis_status=status,
                analysis_started_at=started,
            )
            .returning(games.c.id)
        ).scalar_one()
    return created


def add_review(
    admin_engine: Engine,
    user_id: UUID,
    game_id: UUID,
    evals: list[dict[str, Any]],
    engine: str = "Stockfish 19",
    human_moves: Sequence[Any] | None = (),
    node_limit: int = 250_000,
) -> None:
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("analyses")).values(
                game_id=game_id,
                user_id=user_id,
                engine=engine,
                node_limit=node_limit,
                evals=evals,
                human_moves=null() if human_moves is None else list(human_moves),
            )
        )
        connection.execute(
            update(table("games"))
            .where(table("games").c.id == game_id)
            .values(analysis_status="done")
        )


def game_row(admin_engine: Engine, game_id: UUID | str) -> Any:
    games = table("games")
    with admin_engine.connect() as connection:
        return (
            connection.execute(select(games).where(games.c.id == game_id))
            .mappings()
            .one_or_none()
        )


def reviews_of(admin_engine: Engine, game_id: UUID | str) -> list[Any]:
    analyses = table("analyses")
    with admin_engine.connect() as connection:
        return list(
            connection.execute(select(analyses).where(analyses.c.game_id == game_id))
            .mappings()
            .all()
        )


def set_game(admin_engine: Engine, game_id: UUID | str, **values: Any) -> None:
    games = table("games")
    with admin_engine.begin() as connection:
        connection.execute(update(games).where(games.c.id == game_id).values(**values))


def start_review(
    api: ApiProcess, person: Person, game_id: UUID | str
) -> httpx2.Response:
    return call(api, "POST", f"/games/{game_id}/analysis", person.token)


def read_game(api: ApiProcess, person: Person, game_id: UUID | str) -> dict[str, Any]:
    response = call(api, "GET", f"/games/{game_id}", person.token)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def list_games(api: ApiProcess, person: Person, query: str = "") -> httpx2.Response:
    return call(api, "GET", f"/games{query}", person.token)


def wait_for_review(
    api: ApiProcess,
    person: Person,
    game_id: UUID | str,
    wanted: tuple[str, ...] = ("done", "failed"),
) -> dict[str, Any]:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        data = read_game(api, person, game_id)
        if data["analysis_status"] in wanted:
            return data
        time.sleep(POLL_SECONDS)
    raise AssertionError(f"The review did not reach {wanted}: {data}")


def wait_for_status(
    admin_engine: Engine,
    game_id: UUID | str,
    seconds: float = WAIT_SECONDS,
    wanted: tuple[str, ...] = ("done", "failed"),
) -> str:
    """Looks at the database, for a long review that would use up the API's rate limit
    if it were polled through the API."""
    deadline = time.monotonic() + seconds
    status = ""
    while time.monotonic() < deadline:
        status = game_row(admin_engine, game_id)["analysis_status"]
        if status in wanted:
            return str(status)
        time.sleep(POLL_SECONDS)
    raise AssertionError(f"The review did not reach {wanted}: {status}")


def descendants(pid: int) -> set[int]:
    listing = subprocess.run(  # noqa: S603 - fixed arguments
        ["/bin/ps", "-A", "-o", "pid=,ppid="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    children: dict[int, list[int]] = {}
    for line in listing.splitlines():
        child, parent = (int(part) for part in line.split())
        children.setdefault(parent, []).append(child)
    found: set[int] = set()
    pending = [pid]
    while pending:
        for child in children.get(pending.pop(), []):
            if child not in found:
                found.add(child)
                pending.append(child)
    return found


def is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def queued_for(redis_client: Redis, person: Person) -> list[list[str]]:
    found = []
    for entry in redis_client.lrange("rq:queue:analysis", 0, -1):
        job_id = entry.decode() if isinstance(entry, bytes) else entry
        raw = redis_client.hget(f"rq:job:{job_id}", "data")
        assert isinstance(raw, bytes)
        arguments = json.loads(zlib.decompress(raw))[2]
        if arguments[1] == str(person.user_id):
            found.append(arguments)
    return found
