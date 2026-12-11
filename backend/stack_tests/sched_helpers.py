from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, func, insert

from stack_tests.data import FIRST_SITE, table, valid_values

Users = Callable[[int], list[UUID]]


def link(
    admin_engine: Engine,
    user_id: UUID,
    site: str = FIRST_SITE,
    *,
    days_left: float | None = 10,
    synced_days_ago: float | None = None,
    synced_at: datetime | None = None,
    username: str | None = None,
    verified: bool = True,
) -> None:
    ahead = None if days_left is None else func.now() + timedelta(days=days_left)
    behind = (
        synced_at
        if synced_days_ago is None
        else func.now() - timedelta(days=synced_days_ago)
    )
    names: dict[str, Any] = {} if username is None else {"username": username}
    names["verified_at"] = func.now() if verified else None
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("chess_accounts")).values(
                **valid_values(
                    "chess_accounts",
                    user_id,
                    site=site,
                    auto_sync_until=ahead,
                    last_synced_at=behind,
                    **names,
                )
            )
        )


def sync(
    admin_engine: Engine,
    user_id: UUID,
    site: str = FIRST_SITE,
    *,
    created_hours_ago: float,
    updated_hours_ago: float | None = None,
    status: str = "done",
) -> None:
    updated = created_hours_ago if updated_hours_ago is None else updated_hours_ago
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("sync_jobs")).values(
                user_id=user_id,
                site=site,
                status=status,
                created_at=func.now() - timedelta(hours=created_hours_ago),
                updated_at=func.now() - timedelta(hours=updated),
            )
        )
