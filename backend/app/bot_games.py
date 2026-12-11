import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.bot_rules import BotResult, Ending
from app.bot_state import ACTIVE, DEAD, TIMED_OUT
from app.db import Database
from app.deps import UserId, UserSession, user_must_exist
from app.envelope import ApiError, Envelope, ok
from app.goals import COLUMNS as GOAL_COLUMNS
from app.goals import Goal
from app.human_moves import model_name
from app.human_view import group_for
from app.jobs import PlayQueue
from app.logs import PROBLEMS, describe_error
from app.models import BotGame, RatingGoal
from app.ratelimit import RateLimited, RateLimiter
from app.reviews import day_key, seconds_left
from app.vocab import BotGameStatus, BotSource, Color, Site, TimeClass

router = APIRouter(prefix="/bot-games")

BOT_GAMES_PER_DAY = 5
BOT_GAMES_KEPT = 10
SEED_BITS = 63
QUEUE_UNAVAILABLE = "queue_unavailable"
LIMIT_KIND = "botgames"
COLUMNS = (
    BotGame.id,
    BotGame.site,
    BotGame.time_class,
    BotGame.your_color,
    BotGame.your_source,
    BotGame.your_rating,
    BotGame.goal_rating,
    BotGame.status,
    BotGame.error_code,
    BotGame.result,
    BotGame.ending,
    BotGame.created_at,
    BotGame.updated_at,
)
SHOWN = (
    BotGame.id,
    BotGame.site,
    BotGame.time_class,
    BotGame.your_color,
    BotGame.your_source,
    BotGame.your_rating,
    BotGame.goal_rating,
    case((DEAD, "failed"), else_=BotGame.status).label("status"),
    case((DEAD, TIMED_OUT), else_=BotGame.error_code).label("error_code"),
    BotGame.result,
    BotGame.ending,
    BotGame.created_at,
    BotGame.updated_at,
)


class StartBotGame(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    site: Site
    time_class: TimeClass
    your_color: Color


class BotGameSummary(BaseModel):
    id: UUID
    site: Site
    time_class: TimeClass
    your_color: Color
    your_source: BotSource
    your_rating: int
    goal_rating: int
    same_group: bool
    status: BotGameStatus
    error_code: str | None
    result: BotResult | None
    ending: Ending | None
    created_at: datetime
    updated_at: datetime


class BotGameDetail(BotGameSummary):
    moves: list[str] | None


def _summary(row: Any) -> BotGameSummary:
    same = group_for(row.site, row.your_rating) == group_for(row.site, row.goal_rating)
    return BotGameSummary.model_validate({**row._asdict(), "same_group": same})


def _already_running() -> ApiError:
    return ApiError(
        409,
        "bot_game_running",
        "A bot game is already waiting or being played. Wait for it to finish.",
    )


def _check(database: Database, user_id: UUID, body: StartBotGame) -> Goal:
    with database.transaction(user_id) as session:
        found = session.execute(
            select(*GOAL_COLUMNS).where(
                RatingGoal.user_id == user_id,
                RatingGoal.site == body.site,
                RatingGoal.time_class == body.time_class,
            )
        ).one_or_none()
        if found is None:
            raise ApiError(
                422,
                "goal_needed",
                "Set a rating goal for that site and time control first.",
            )
        running = session.scalar(
            select(BotGame.id)
            .where(BotGame.user_id == user_id, BotGame.status.in_(ACTIVE), ~DEAD)
            .limit(1)
        )
        if running is not None:
            raise _already_running()
    return Goal.model_validate(found)


def _begin(
    database: Database,
    queue: PlayQueue,
    user_id: UUID,
    body: StartBotGame,
    goal: Goal,
) -> BotGameSummary:
    with user_must_exist(), database.transaction(user_id) as session:
        session.execute(
            update(BotGame)
            .where(BotGame.user_id == user_id, DEAD)
            .values(status="failed", error_code=TIMED_OUT, updated_at=func.now())
        )
        row = session.execute(
            insert(BotGame)
            .values(
                user_id=user_id,
                site=body.site,
                time_class=body.time_class,
                model=model_name(body.time_class),
                your_color=body.your_color,
                your_source="rating",
                your_rating=goal.current_rating,
                goal_rating=goal.goal_rating,
                seed=secrets.randbits(SEED_BITS),
                status="queued",
            )
            .on_conflict_do_nothing()
            .returning(*COLUMNS)
        ).one_or_none()
        if row is None:
            raise _already_running()
        newest = (
            select(BotGame.id)
            .where(BotGame.user_id == user_id)
            .order_by(BotGame.created_at.desc(), BotGame.id.desc())
            .limit(BOT_GAMES_KEPT)
        )
        session.execute(
            delete(BotGame).where(BotGame.user_id == user_id, BotGame.id.not_in(newest))
        )
        game = _summary(row)
    try:
        queue.enqueue(game.id, user_id)
    except Exception as error:
        PROBLEMS.error("bot game not queued %s", describe_error(error))
        with database.transaction(user_id) as session:
            session.execute(
                update(BotGame)
                .where(
                    BotGame.id == game.id,
                    BotGame.user_id == user_id,
                    BotGame.status == "queued",
                )
                .values(
                    status="failed", error_code=QUEUE_UNAVAILABLE, updated_at=func.now()
                )
            )
        raise ApiError(503) from None
    return game


@router.post("", status_code=202)
async def start_bot_game(
    body: StartBotGame, request: Request, user_id: UserId
) -> Envelope[BotGameSummary]:
    database: Database = request.app.state.database
    goal = await run_in_threadpool(_check, database, user_id, body)
    limiter: RateLimiter = request.app.state.limiter
    now = datetime.now(UTC)
    try:
        await limiter.check(
            day_key(user_id, now, LIMIT_KIND),
            BOT_GAMES_PER_DAY,
            read=False,
            window_seconds=seconds_left(now),
        )
    except RateLimited as refusal:
        raise ApiError(
            429,
            "daily_bot_game_limit_reached",
            f"You can start {BOT_GAMES_PER_DAY} bot games a day. They start again "
            "tomorrow (UTC).",
            headers=refusal.headers,
        ) from None
    game = await run_in_threadpool(
        _begin, database, request.app.state.play_queue, user_id, body, goal
    )
    return ok(game)


@router.get("")
def list_bot_games(
    user_id: UserId, session: UserSession
) -> Envelope[list[BotGameSummary]]:
    rows = session.execute(
        select(*SHOWN)
        .where(BotGame.user_id == user_id)
        .order_by(BotGame.created_at.desc(), BotGame.id.desc())
        .limit(BOT_GAMES_KEPT)
    ).all()
    return ok([_summary(row) for row in rows])


@router.get("/{bot_game_id}")
def get_bot_game(
    bot_game_id: UUID, user_id: UserId, session: UserSession
) -> Envelope[BotGameDetail]:
    row = session.execute(
        select(*SHOWN, BotGame.moves).where(
            BotGame.id == bot_game_id, BotGame.user_id == user_id
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404)
    moves = None if row.moves is None else row.moves.split(" ")
    summary = _summary(row)
    return ok(BotGameDetail(**summary.model_dump(), moves=moves))


@router.delete("/{bot_game_id}")
def delete_bot_game(
    bot_game_id: UUID, user_id: UserId, session: UserSession
) -> Envelope[None]:
    removed = session.execute(
        delete(BotGame)
        .where(BotGame.id == bot_game_id, BotGame.user_id == user_id)
        .returning(BotGame.id)
    ).first()
    if removed is None:
        raise ApiError(404)
    return ok(None)
