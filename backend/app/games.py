import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

import chess
from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, and_, case, func, or_, select
from sqlalchemy.orm import Session

from app import judging
from app.analysis_state import ACTIVE, DEAD, TIMED_OUT
from app.analysis_store import AnalysisStore, current_review
from app.deps import UserId, UserSession
from app.envelope import ApiError, Envelope, ok
from app.evals import EVALS, Position
from app.explain import explain
from app.explanation_cache import Answers, facts_at
from app.goals import COLUMNS as GOAL_COLUMNS
from app.goals import Goal
from app.human_moves import HUMAN_MOVES, HumanPly
from app.human_view import HumanMove, group_for
from app.human_view import human_moves as human_moves_at
from app.jobs import AnalysisQueue
from app.limits import MAX_GAMES_PER_USER, MAX_OPENING_NAME, REVIEWS_PER_DAY
from app.logs import PROBLEMS, describe_error
from app.models import Analysis, Explanation, Game, RatingGoal
from app.ratelimit import RateLimited, RateLimiter
from app.reviews import day_key, enqueue_reserved, seconds_left
from app.vocab import AnalysisStatus, Color, ExitBy, GameResult, Site, TimeClass

router = APIRouter(prefix="/games")

DEFAULT_PAGE = 20
MAX_PAGE = 50
CURSOR_TIME = "%Y-%m-%dT%H:%M:%S.%fZ"
CURSOR = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z"
    r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)
CURSOR_LENGTH = 64
NO_CONTROL_CHARACTERS = r"^[^\x00-\x1f\x7f-\x9f]+$"
SHOWN_STATUS = case((DEAD, "failed"), else_=Game.analysis_status)
NEWEST_FIRST = (Game.played_at.desc(), Game.id.desc())
COLUMNS = (
    Game.id,
    Game.site,
    Game.external_id,
    Game.played_at,
    Game.time_class,
    Game.user_color,
    Game.result,
    Game.user_rating,
    Game.opponent_rating,
    Game.moves,
    Game.opening_eco,
    Game.opening_name,
    Game.book_exit_ply,
    Game.book_exit_by,
    SHOWN_STATUS.label("analysis_status"),
    case((DEAD, TIMED_OUT), else_=Game.analysis_error).label("analysis_error"),
)


class SeverityCounts(BaseModel):
    inaccuracy: int
    mistake: int
    blunder: int


class Opening(BaseModel):
    eco: str
    name: str


class BookExit(BaseModel):
    ply: int
    by: ExitBy | None


class GameSummary(BaseModel):
    id: UUID
    site: Site
    external_id: str
    played_at: datetime
    time_class: TimeClass
    user_color: Color
    result: GameResult
    user_rating: int
    opponent_rating: int
    analysis_status: AnalysisStatus
    analysis_error: str | None
    opening: Opening | None
    counts: SeverityCounts | None


class FlaggedMove(BaseModel):
    half_move: int
    move: str
    best_move: str | None
    severity: judging.Severity
    chance_before: float
    chance_after: float
    explanation: str
    llm_explanation: str | None
    human_moves: list[HumanMove] | None


class GameDetail(GameSummary):
    book_exit: BookExit | None
    moves: list[str]
    goal: Goal | None
    win_chances: list[float]
    flagged: list[FlaggedMove]
    review_outdated: bool
    human_rating: int | None
    llm_available: bool


class Queued(BaseModel):
    id: UUID
    analysis_status: AnalysisStatus


@dataclass(frozen=True)
class _Review:
    positions: list[Position]
    chances: list[float]
    flags: list[judging.Flag]


def encode_cursor(played_at: datetime, game_id: UUID) -> str:
    return f"{played_at.astimezone(UTC).strftime(CURSOR_TIME)}_{game_id}"


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        if not CURSOR.fullmatch(cursor):
            raise ValueError
        stamp, _, game_id = cursor.partition("_")
        return datetime.strptime(stamp, CURSOR_TIME).replace(tzinfo=UTC), UUID(game_id)
    except ValueError:
        raise ApiError(
            422, "invalid_cursor", "That page marker is not valid."
        ) from None


def _games() -> Select[Any]:
    return (
        select(*COLUMNS, Analysis.evals)
        .select_from(Game)
        .outerjoin(Analysis, Analysis.game_id == Game.id)
    )


def _review(row: Any, goal_rating: int | None) -> _Review | None:
    if row.evals is None:
        return None
    positions = EVALS.validate_python(row.evals)
    chances = judging.chances(positions, row.user_color)
    cutoffs = judging.cutoffs_for(row.site, goal_rating)
    flags = judging.judge(positions, row.moves.split(" "), row.user_color, cutoffs)
    return _Review(positions, chances, flags)


def _summary(row: Any, review: _Review | None) -> GameSummary:
    counts = None
    if review is not None:
        tally = Counter(flag.severity for flag in review.flags)
        counts = SeverityCounts(
            inaccuracy=tally["inaccuracy"],
            mistake=tally["mistake"],
            blunder=tally["blunder"],
        )
    opening = None
    if row.opening_eco is not None and row.opening_name is not None:
        opening = Opening(eco=row.opening_eco, name=row.opening_name)
    return GameSummary.model_validate(
        {**row._asdict(), "opening": opening, "counts": counts}
    )


def _flagged(
    moves: list[str],
    review: _Review,
    human: Mapping[int, HumanPly],
    group: int | None,
    answers: Answers,
) -> list[FlaggedMove]:
    wanted = {flag.half_move: flag for flag in review.flags}
    board = chess.Board()
    found = []
    for index, uci in enumerate(moves):
        move = chess.Move.from_uci(uci)
        flag = wanted.get(index + 1)
        if flag is not None:
            before, after = review.positions[index], review.positions[index + 1]
            best = before.best_move(board)
            found.append(
                FlaggedMove(
                    half_move=flag.half_move,
                    move=uci,
                    best_move=None if best is None else best.uci(),
                    severity=flag.severity,
                    chance_before=round(flag.chance_before, 1),
                    chance_after=round(flag.chance_after, 1),
                    explanation=explain(board, move, before, after).text,
                    llm_explanation=answers.text(
                        flag.half_move,
                        lambda: facts_at(
                            board,
                            move,
                            before,
                            after,
                            flag,
                            human.get(flag.half_move),
                            group,
                        ),
                    ),
                    human_moves=human_moves_at(board, human.get(flag.half_move), group),
                )
            )
        board.push(move)
    return found


def _goal_ratings(session: Session, user_id: UUID) -> Mapping[tuple[str, str], int]:
    rows = session.execute(
        select(RatingGoal.site, RatingGoal.time_class, RatingGoal.goal_rating).where(
            RatingGoal.user_id == user_id
        )
    ).all()
    return {(row.site, row.time_class): row.goal_rating for row in rows}


def _filters(
    opening: str | None,
    color: Color | None,
    site: Site | None,
    time_class: TimeClass | None,
) -> list[ColumnElement[bool]]:
    equal = [
        column == value
        for column, value in (
            (Game.user_color, color),
            (Game.site, site),
            (Game.time_class, time_class),
        )
        if value is not None
    ]
    if opening is None:
        return equal
    family = func.split_part(Game.opening_name, ":", 1)
    return [*equal, or_(Game.opening_name == opening, family == opening)]


def _summaries(
    session: Session, user_id: UUID, rows: Sequence[Any]
) -> list[GameSummary]:
    ratings = _goal_ratings(session, user_id)
    return [
        _summary(row, _review(row, ratings.get((row.site, row.time_class))))
        for row in rows
    ]


def _counts(
    session: Session, user_id: UUID, filters: list[ColumnElement[bool]]
) -> tuple[int, int]:
    total = (
        select(func.count()).select_from(Game).where(Game.user_id == user_id, *filters)
    )
    reviewing = (
        select(func.count())
        .select_from(Game)
        .where(Game.user_id == user_id, SHOWN_STATUS.in_(ACTIVE))
    )
    found, waiting = session.execute(
        select(total.scalar_subquery(), reviewing.scalar_subquery())
    ).one()
    return found, waiting


@router.get("")
def list_games(
    user_id: UserId,
    session: UserSession,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = DEFAULT_PAGE,
    page: Annotated[int | None, Query(ge=1, le=MAX_GAMES_PER_USER)] = None,
    cursor: Annotated[str | None, Query(max_length=CURSOR_LENGTH)] = None,
    opening: Annotated[
        str | None,
        Query(min_length=1, max_length=MAX_OPENING_NAME, pattern=NO_CONTROL_CHARACTERS),
    ] = None,
    color: Color | None = None,
    site: Site | None = None,
    time_class: TimeClass | None = None,
) -> Envelope[list[GameSummary]]:
    filters = _filters(opening, color, site, time_class)
    query = _games().where(Game.user_id == user_id, *filters)
    if page is not None:
        if cursor is not None:
            raise ApiError(
                422, "page_and_cursor", "Use a page number or a page marker, not both."
            )
        rows = session.execute(
            query.order_by(*NEWEST_FIRST).limit(limit).offset((page - 1) * limit)
        ).all()
        summaries = _summaries(session, user_id, rows)
        total, reviewing = _counts(session, user_id, filters)
        return ok(
            summaries,
            {"limit": limit, "page": page, "total": total, "reviewing": reviewing},
        )
    if cursor is not None:
        played_at, last_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Game.played_at < played_at,
                and_(Game.played_at == played_at, Game.id < last_id),
            )
        )
    rows = session.execute(query.order_by(*NEWEST_FIRST).limit(limit + 1)).all()
    shown = rows[:limit]
    summaries = _summaries(session, user_id, shown)
    more = len(rows) > limit
    next_cursor = encode_cursor(shown[-1].played_at, shown[-1].id) if more else None
    return ok(summaries, {"limit": limit, "next_cursor": next_cursor})


@router.get("/{game_id}")
def get_game(
    game_id: UUID, request: Request, user_id: UserId, session: UserSession
) -> Envelope[GameDetail]:
    row = session.execute(
        _games()
        .add_columns(Analysis.human_moves, current_review().label("current_review"))
        .where(Game.id == game_id, Game.user_id == user_id)
    ).one_or_none()
    if row is None:
        raise ApiError(404)
    found = session.execute(
        select(*GOAL_COLUMNS).where(
            RatingGoal.user_id == user_id,
            RatingGoal.site == row.site,
            RatingGoal.time_class == row.time_class,
        )
    ).one_or_none()
    goal = None if found is None else Goal.model_validate(found)
    review = _review(row, None if goal is None else goal.goal_rating)
    moves = row.moves.split(" ")
    summary = _summary(row, review)
    book_exit = None
    if row.book_exit_ply is not None:
        book_exit = BookExit(ply=row.book_exit_ply, by=row.book_exit_by)
    human = (
        None
        if row.human_moves is None
        else {line.ply: line for line in HUMAN_MOVES.validate_python(row.human_moves)}
    )
    group = None
    if goal is not None and human is not None:
        group = group_for(row.site, goal.goal_rating)
    explainer = request.app.state.explainer
    stored = {}
    if explainer is not None and review is not None:
        stored = {
            found.half_move: (found.facts_sha256, found.text)
            for found in session.execute(
                select(
                    Explanation.half_move, Explanation.facts_sha256, Explanation.text
                ).where(Explanation.game_id == game_id)
            )
        }
    return ok(
        GameDetail(
            **summary.model_dump(),
            book_exit=book_exit,
            moves=moves,
            goal=goal,
            win_chances=[]
            if review is None
            else [round(chance, 1) for chance in review.chances],
            flagged=[]
            if review is None
            else _flagged(
                moves, review, human or {}, group, Answers(explainer, stored)
            ),
            review_outdated=review is not None and not row.current_review,
            human_rating=None if group is None or goal is None else goal.goal_rating,
            llm_available=explainer is not None,
        )
    )


def _check(store: AnalysisStore, user_id: UUID, game_id: UUID) -> None:
    found = store.status(user_id, game_id)
    if found is None:
        raise ApiError(404)
    status, current = found
    if status in ACTIVE:
        raise ApiError(
            409,
            "analysis_in_progress",
            "This game is already waiting for a review or being reviewed.",
        )
    if current:
        raise ApiError(409, "already_reviewed", "This game has already been reviewed.")


def _begin(
    store: AnalysisStore, queue: AnalysisQueue, user_id: UUID, game_id: UUID
) -> None:
    if not store.reserve(user_id, game_id):
        raise ApiError(
            409,
            "analysis_in_progress",
            "This game is already waiting for a review or being reviewed.",
        )
    try:
        enqueue_reserved(store, queue, user_id, game_id)
    except Exception as error:
        PROBLEMS.error("review not queued %s", describe_error(error))
        raise ApiError(503) from None


@router.post("/{game_id}/analysis", status_code=202)
async def start_analysis(
    game_id: UUID, request: Request, user_id: UserId
) -> Envelope[Queued]:
    store = AnalysisStore(request.app.state.database)
    await run_in_threadpool(_check, store, user_id, game_id)
    limiter: RateLimiter = request.app.state.limiter
    now = datetime.now(UTC)
    try:
        await limiter.check(
            day_key(user_id, now),
            REVIEWS_PER_DAY,
            read=False,
            window_seconds=seconds_left(now),
        )
    except RateLimited as refusal:
        raise ApiError(
            429,
            "daily_review_limit_reached",
            f"You can review {REVIEWS_PER_DAY} games a day. Reviews start again "
            "tomorrow (UTC).",
            headers=refusal.headers,
        ) from None
    await run_in_threadpool(
        _begin, store, request.app.state.analysis_queue, user_id, game_id
    )
    return ok(Queued(id=game_id, analysis_status="queued"))
