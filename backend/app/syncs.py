from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import Database
from app.deps import UserId, UserSession, user_must_exist
from app.envelope import ApiError, Envelope, ok
from app.jobs import SyncQueue
from app.logs import PROBLEMS, describe_error
from app.models import ChessAccount, SyncJob
from app.ratelimit import RateLimited, RateLimiter
from app.sync_state import DEAD, TIMED_OUT
from app.vocab import GATED_SITE, Site, SyncStatus

router = APIRouter(prefix="/syncs")

SYNCS_PER_HOUR = 5
SYNCS_KEPT = 5
HOUR_SECONDS = 3600
QUEUE_UNAVAILABLE = "queue_unavailable"
COLUMNS = (
    SyncJob.id,
    SyncJob.site,
    SyncJob.status,
    SyncJob.imported_count,
    SyncJob.skipped_count,
    SyncJob.error_code,
    SyncJob.created_at,
    SyncJob.updated_at,
)
SHOWN = (
    SyncJob.id,
    SyncJob.site,
    case((DEAD, "failed"), else_=SyncJob.status).label("status"),
    SyncJob.imported_count,
    SyncJob.skipped_count,
    case((DEAD, TIMED_OUT), else_=SyncJob.error_code).label("error_code"),
    SyncJob.created_at,
    SyncJob.updated_at,
)


class StartSync(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    site: Site


class Sync(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    site: Site
    status: SyncStatus
    imported_count: int
    skipped_count: int
    error_code: str | None
    created_at: datetime
    updated_at: datetime


def _not_linked() -> ApiError:
    return ApiError(
        409, "account_not_linked", "Link an account for this site before syncing."
    )


def _not_verified() -> ApiError:
    return ApiError(
        409,
        "account_not_verified",
        "Verify your account for this site before syncing.",
    )


def _linked(user_id: UUID, site: Site, scheduled: bool) -> Select[Any]:
    account = select(ChessAccount.verified_at.is_not(None)).where(
        ChessAccount.user_id == user_id, ChessAccount.site == site
    )
    if scheduled:
        account = account.where(ChessAccount.auto_sync_until > func.now())
    return account


def _require_verified(
    session: Session, user_id: UUID, site: Site, scheduled: bool, lock: bool = False
) -> None:
    query = _linked(user_id, site, scheduled)
    if lock:
        query = query.with_for_update(read=True, key_share=True)
    verified = session.scalar(query)
    if verified is None:
        raise _not_linked()
    if site == GATED_SITE and not verified:
        raise _not_verified()


def begin_sync(
    database: Database,
    queue: SyncQueue,
    user_id: UUID,
    site: Site,
    scheduled: bool = False,
) -> Sync:
    with user_must_exist(), database.transaction(user_id) as session:
        session.execute(
            update(SyncJob)
            .where(SyncJob.user_id == user_id, DEAD)
            .values(status="failed", error_code=TIMED_OUT, updated_at=func.now())
        )
        _require_verified(session, user_id, site, scheduled)
        row = session.execute(
            insert(SyncJob)
            .values(user_id=user_id, site=site, status="queued")
            .on_conflict_do_nothing()
            .returning(*COLUMNS)
        ).one_or_none()
        if row is None:
            raise ApiError(
                409,
                "sync_already_running",
                "A sync is already running. Wait for it to finish, then try again.",
            )
        # Locked after the insert, which takes the user row: locking the account row
        # first deadlocks with deleting the account, which takes them in that order
        _require_verified(session, user_id, site, scheduled, lock=True)
        newest = (
            select(SyncJob.id)
            .where(SyncJob.user_id == user_id)
            .order_by(SyncJob.created_at.desc(), SyncJob.id.desc())
            .limit(SYNCS_KEPT)
        )
        session.execute(
            delete(SyncJob).where(SyncJob.user_id == user_id, SyncJob.id.not_in(newest))
        )
        sync = Sync.model_validate(row)
    try:
        queue.enqueue(sync.id, user_id)
    except Exception as error:
        PROBLEMS.error("sync not queued %s", describe_error(error))
        with database.transaction(user_id) as session:
            session.execute(
                update(SyncJob)
                .where(SyncJob.id == sync.id, SyncJob.user_id == user_id)
                .values(
                    status="failed", error_code=QUEUE_UNAVAILABLE, updated_at=func.now()
                )
            )
        raise ApiError(503) from None
    return sync


@router.post("", status_code=202)
async def start_sync(
    body: StartSync, request: Request, user_id: UserId
) -> Envelope[Sync]:
    limiter: RateLimiter = request.app.state.limiter
    try:
        await limiter.check(
            f"rl:user:{user_id}:sync",
            SYNCS_PER_HOUR,
            read=False,
            window_seconds=HOUR_SECONDS,
        )
    except RateLimited as refusal:
        raise ApiError(
            429,
            "sync_limit_reached",
            f"You can start {SYNCS_PER_HOUR} syncs an hour. Try again later.",
            headers=refusal.headers,
        ) from None
    sync = await run_in_threadpool(
        begin_sync,
        request.app.state.database,
        request.app.state.sync_queue,
        user_id,
        body.site,
    )
    return ok(sync)


@router.get("/latest")
def latest_sync(user_id: UserId, session: UserSession) -> Envelope[Sync | None]:
    row = session.execute(
        select(*SHOWN)
        .where(SyncJob.user_id == user_id)
        .order_by(SyncJob.created_at.desc(), SyncJob.id.desc())
        .limit(1)
    ).one_or_none()
    return ok(None if row is None else Sync.model_validate(row))


@router.get("/{sync_id}")
def get_sync(sync_id: UUID, user_id: UserId, session: UserSession) -> Envelope[Sync]:
    row = session.execute(
        select(*SHOWN).where(SyncJob.id == sync_id, SyncJob.user_id == user_id)
    ).one_or_none()
    if row is None:
        raise ApiError(404)
    return ok(Sync.model_validate(row))
