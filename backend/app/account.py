from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request, Response
from sqlalchemy import select, text

from app.db import retry_deadlocks
from app.deps import LiveUserId
from app.envelope import Envelope, ok
from app.models import Base

router = APIRouter(prefix="/account")

DELETE_MY_ACCOUNT = text("select private.delete_my_account()")


@router.get("/export")
def export(
    request: Request, response: Response, user_id: LiveUserId
) -> Envelope[dict[str, list[dict[str, Any]]]]:
    with request.app.state.database.transaction(user_id) as session:
        data = {
            table.name: [
                dict(row)
                for row in session.execute(
                    select(*(c for c in table.columns if c.name != "user_id")).where(
                        table.c.user_id == user_id
                    )
                ).mappings()
            ]
            for table in Base.metadata.sorted_tables
        }
    name = f"chess-coach-export-{datetime.now(UTC).date()}.json"
    response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    response.headers["Cache-Control"] = "no-store"
    return ok(data)


@router.delete("")
def delete_account(request: Request, user_id: LiveUserId) -> Envelope[None]:
    retry_deadlocks(
        request.app.state.database,
        user_id,
        lambda session: session.execute(DELETE_MY_ACCOUNT),
    )
    return ok(None)
