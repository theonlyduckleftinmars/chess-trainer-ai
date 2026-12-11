from datetime import datetime, timedelta
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import retry_deadlocks
from app.deps import UserId, UserSession, user_must_exist
from app.envelope import ApiError, Envelope, ok
from app.models import ChessAccount, SyncJob
from app.sync_state import ACTIVE, SYNC_DEAD_AFTER
from app.vocab import Site

router = APIRouter(prefix="/chess-accounts")

USERNAME_PATTERN = r"^[A-Za-z0-9_-]{2,30}$"
AUTO_SYNC_FOR = timedelta(days=30)
RENEW_BELOW = timedelta(days=23)
COLUMNS = (
    ChessAccount.site,
    ChessAccount.username,
    ChessAccount.last_synced_at,
    ChessAccount.auto_sync_until,
    ChessAccount.verified_at,
)


class LinkAccount(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    username: Annotated[str, StringConstraints(pattern=USERNAME_PATTERN, to_lower=True)]


class SetAutoSync(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    on: bool


class LinkedAccount(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    site: Site
    username: str
    last_synced_at: datetime | None
    auto_sync_until: datetime | None
    verified_at: datetime | None


@router.get("")
def list_accounts(
    user_id: UserId, session: UserSession
) -> Envelope[list[LinkedAccount]]:
    session.execute(
        update(ChessAccount)
        .where(
            ChessAccount.user_id == user_id,
            ChessAccount.auto_sync_until > func.now(),
            ChessAccount.auto_sync_until < func.now() + RENEW_BELOW,
        )
        .values(auto_sync_until=func.now() + AUTO_SYNC_FOR)
    )
    rows = session.execute(
        select(*COLUMNS)
        .where(ChessAccount.user_id == user_id)
        .order_by(ChessAccount.site)
    ).all()
    return ok([LinkedAccount.model_validate(row) for row in rows])


@router.put("/{site}")
def link_account(
    site: Site, body: LinkAccount, user_id: UserId, session: UserSession
) -> Envelope[LinkedAccount]:
    new = insert(ChessAccount).values(
        user_id=user_id, site=site, username=body.username
    )
    # A no-op update on a column we may update: the row comes back only when the
    # same username is already linked, and a different one returns nothing
    upsert = new.on_conflict_do_update(
        index_elements=[ChessAccount.user_id, ChessAccount.site],
        set_={"last_synced_at": ChessAccount.last_synced_at},
        where=ChessAccount.username == new.excluded.username,
    ).returning(*COLUMNS)
    with user_must_exist():
        row = session.execute(upsert).one_or_none()
    if row is None:
        raise ApiError(
            409,
            "different_username_linked",
            "A different username is already linked for this site. Unlink it first.",
        )
    return ok(LinkedAccount.model_validate(row))


@router.put("/{site}/auto-sync")
def set_auto_sync(
    site: Site, body: SetAutoSync, user_id: UserId, session: UserSession
) -> Envelope[LinkedAccount]:
    row = session.execute(
        update(ChessAccount)
        .where(ChessAccount.user_id == user_id, ChessAccount.site == site)
        .values(auto_sync_until=func.now() + AUTO_SYNC_FOR if body.on else None)
        .returning(*COLUMNS)
    ).one_or_none()
    if row is None:
        raise ApiError(404)
    return ok(LinkedAccount.model_validate(row))


def _unlink(site: Site, user_id: UUID, session: Session) -> None:
    linked = session.scalar(
        select(ChessAccount.id)
        .where(ChessAccount.user_id == user_id, ChessAccount.site == site)
        .with_for_update()
    )
    if linked is None:
        raise ApiError(404)
    syncing = session.scalar(
        select(SyncJob.id)
        .where(
            SyncJob.user_id == user_id,
            SyncJob.site == site,
            SyncJob.status.in_(ACTIVE),
            SyncJob.updated_at > func.now() - SYNC_DEAD_AFTER,
        )
        .limit(1)
    )
    if syncing is not None:
        raise ApiError(
            409,
            "sync_in_progress",
            "A sync is running for this site. Wait for it to finish, then try again.",
        )
    session.execute(
        delete(ChessAccount).where(
            ChessAccount.user_id == user_id, ChessAccount.site == site
        )
    )


@router.delete("/{site}")
def unlink_account(site: Site, request: Request, user_id: UserId) -> Envelope[None]:
    retry_deadlocks(
        request.app.state.database, user_id, partial(_unlink, site, user_id)
    )
    return ok(None)
