from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx2
from sqlalchemy import Engine, delete, func, select

from stack_tests.api import ApiProcess
from stack_tests.data import TABLES, table

WIPE_ORDER = (
    "puzzle_progress",
    "board_vision_progress",
    "explanations",
    "analyses",
    "games",
    "sync_jobs",
    "bot_games",
    "account_ratings",
    "rating_goals",
    "chess_accounts",
)


@dataclass(frozen=True)
class Person:
    user_id: UUID
    email: str = field(repr=False)
    password: str = field(repr=False)
    token: str = field(repr=False)


def call(
    api: ApiProcess, method: str, path: str, token: str | None = None, **options: Any
) -> httpx2.Response:
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    return httpx2.request(
        method, f"{api.url}{path}", headers=headers, timeout=30, **options
    )


def wipe(admin_engine: Engine, *user_ids: UUID) -> None:
    with admin_engine.begin() as connection:
        for name in WIPE_ORDER:
            connection.execute(
                delete(table(name)).where(table(name).c.user_id.in_(user_ids))
            )


def count(admin_engine: Engine, name: str, user_id: UUID) -> int:
    with admin_engine.connect() as connection:
        return connection.execute(
            select(func.count())
            .select_from(table(name))
            .where(table(name).c.user_id == user_id)
        ).scalar_one()


def counts(admin_engine: Engine, user_id: UUID) -> dict[str, int]:
    return {name: count(admin_engine, name, user_id) for name in TABLES}
