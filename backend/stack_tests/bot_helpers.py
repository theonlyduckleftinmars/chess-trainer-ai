import json
import zlib
from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx2
from redis import Redis
from sqlalchemy import Engine, func, insert, select, update

from stack_tests.api import ApiProcess
from stack_tests.data import SOME_MOVES, table
from stack_tests.people import Person, call

GOAL = {"current_rating": 1450, "goal_rating": 1600}
START = {"site": "chesscom", "time_class": "blitz", "your_color": "white"}
QUEUE = "rq:queue:play"


def set_goal(
    api: ApiProcess,
    person: Person,
    site: str = "chesscom",
    time_class: str = "blitz",
    **ratings: int,
) -> None:
    response = call(
        api,
        "PUT",
        f"/goals/{site}/{time_class}",
        person.token,
        json={**GOAL, **ratings},
    )
    assert response.status_code == 200, response.text


def start(api: ApiProcess, person: Person, **changes: Any) -> httpx2.Response:
    return call(api, "POST", "/bot-games", person.token, json={**START, **changes})


def add_game(
    admin_engine: Engine,
    user_id: UUID,
    status: str = "done",
    age_minutes: int = 0,
    **changes: Any,
) -> UUID:
    games = table("bot_games")
    played = status == "done"
    with admin_engine.begin() as connection:
        created: UUID = connection.execute(
            insert(games)
            .values(
                user_id=user_id,
                site="chesscom",
                time_class="blitz",
                model="blitz",
                your_color="white",
                your_source="rating",
                your_rating=1450,
                goal_rating=1600,
                seed=7,
                status=status,
                moves=SOME_MOVES if played else None,
                result="draw" if played else None,
                ending="move_cap" if played else None,
                created_at=func.now() - timedelta(minutes=age_minutes),
                updated_at=func.now() - timedelta(minutes=age_minutes),
                **changes,
            )
            .returning(games.c.id)
        ).scalar_one()
    return created


def set_status(admin_engine: Engine, game_id: UUID | str, status: str) -> None:
    games = table("bot_games")
    played = (
        {"moves": SOME_MOVES, "result": "draw", "ending": "move_cap"}
        if status == "done"
        else {}
    )
    with admin_engine.begin() as connection:
        connection.execute(
            update(games).where(games.c.id == game_id).values(status=status, **played)
        )


def game_row(admin_engine: Engine, game_id: UUID | str) -> Any:
    games = table("bot_games")
    with admin_engine.connect() as connection:
        return (
            connection.execute(select(games).where(games.c.id == game_id))
            .mappings()
            .one_or_none()
        )


def game_ids(admin_engine: Engine, user_id: UUID) -> set[UUID]:
    games = table("bot_games")
    with admin_engine.connect() as connection:
        return set(
            connection.execute(
                select(games.c.id).where(games.c.user_id == user_id)
            ).scalars()
        )


def job_data(connection: Redis, job_id: str) -> Any:
    raw = connection.hget(f"rq:job:{job_id}", "data")
    assert isinstance(raw, bytes)
    return json.loads(zlib.decompress(raw))


def forget_games(admin_engine: Engine, connection: Redis, *user_ids: UUID) -> None:
    games = table("bot_games")
    with admin_engine.connect() as database:
        ids = database.execute(
            select(games.c.id).where(games.c.user_id.in_(user_ids))
        ).scalars()
        for game_id in ids:
            connection.delete(f"rq:job:{game_id}", f"rq:results:{game_id}")
            connection.lrem(QUEUE, 0, str(game_id))
            connection.zrem("rq:failed:play", str(game_id))
