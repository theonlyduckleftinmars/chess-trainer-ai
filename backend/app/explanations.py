import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

import chess
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import judging
from app.db import Database
from app.deps import UserId
from app.envelope import ApiError, Envelope, ok
from app.evals import EVALS, Position
from app.explainer import (
    BUSY,
    NO_PROVIDER,
    RATE_LIMITED,
    Explained,
    Explainer,
    FallbackReason,
    explain_or_template,
    template,
)
from app.explanation_cache import cache_key, facts_at
from app.explanation_facts import ExplanationFacts
from app.explanation_prompt import PROMPT_VERSION
from app.human_moves import HUMAN_MOVES, HumanPly
from app.human_view import group_for
from app.limits import (
    LLM_BUSY_SECONDS,
    LLM_EXPLANATIONS_PER_DAY,
    LLM_GLOBAL_PER_DAY,
    LLM_GLOBAL_PER_MINUTE,
    LLM_PROVIDER_CALLS,
    MAX_HALF_MOVES,
)
from app.logs import FOREIGN_KEY_VIOLATION, sqlstate
from app.models import Analysis, Explanation, Game, RatingGoal
from app.ratelimit import RateLimited, RateLimiter
from app.reviews import seconds_left

router = APIRouter(prefix="/games")

MINUTE_SECONDS = 60
NOT_FLAGGED = "That move is not one of this game's flagged moves."


class ExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    half_move: int = Field(strict=True, ge=1, le=MAX_HALF_MOVES)


class Answer(BaseModel):
    half_move: int
    text: str
    source: Literal["llm", "template"]
    reason: FallbackReason | None


class ProviderGate:
    """Lets at most `LLM_PROVIDER_CALLS` calls to the provider run at once in this
    process, and none for `LLM_BUSY_SECONDS` after the provider said it is busy.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._slots = threading.BoundedSemaphore(LLM_PROVIDER_CALLS)
        self._busy_until = 0.0

    @property
    def busy(self) -> bool:
        return self._clock() < self._busy_until

    def call(self, explainer: Explainer, facts: ExplanationFacts) -> Explained:
        if not self._slots.acquire(blocking=False):
            return template(facts, BUSY)
        try:
            explained = explain_or_template(explainer, facts)
        finally:
            self._slots.release()
        if explained.reason == RATE_LIMITED:
            self._busy_until = self._clock() + LLM_BUSY_SECONDS
        return explained


def review_of(session: Session, user_id: UUID, game_id: UUID) -> tuple[Any, int | None]:
    """The user's reviewed game, with the rating of the goal for its site and time
    class, or a 404 when the game is not theirs or has no review.
    """
    row = session.execute(
        select(
            Game.site,
            Game.time_class,
            Game.user_color,
            Game.moves,
            Analysis.evals,
            Analysis.human_moves,
        )
        .join(Analysis, Analysis.game_id == Game.id)
        .where(Game.id == game_id, Game.user_id == user_id)
    ).one_or_none()
    if row is None:
        raise ApiError(404)
    goal = session.execute(
        select(RatingGoal.goal_rating).where(
            RatingGoal.user_id == user_id,
            RatingGoal.site == row.site,
            RatingGoal.time_class == row.time_class,
        )
    ).scalar_one_or_none()
    return row, goal


def _facts(
    database: Database, user_id: UUID, game_id: UUID, half_move: int
) -> tuple[ExplanationFacts, tuple[str, str] | None]:
    with database.transaction(user_id) as session:
        row, goal = review_of(session, user_id, game_id)
        stored = session.execute(
            select(Explanation.facts_sha256, Explanation.text).where(
                Explanation.game_id == game_id,
                Explanation.user_id == user_id,
                Explanation.half_move == half_move,
            )
        ).one_or_none()
    found = None if stored is None else (stored.facts_sha256, stored.text)
    return _sheet(row, goal, half_move), found


def flagged_move(
    row: Any, goal: int | None, half_move: int
) -> tuple[list[Position], list[str], judging.Flag]:
    positions = EVALS.validate_python(row.evals)
    moves = row.moves.split(" ")
    cutoffs = judging.cutoffs_for(row.site, goal)
    flag = next(
        (
            f
            for f in judging.judge(positions, moves, row.user_color, cutoffs)
            if f.half_move == half_move
        ),
        None,
    )
    if flag is None:
        raise ApiError(422, "not_flagged", NOT_FLAGGED)
    return positions, moves, flag


def _sheet(row: Any, goal: int | None, half_move: int) -> ExplanationFacts:
    positions, moves, flag = flagged_move(row, goal, half_move)
    group = None if goal is None else group_for(row.site, goal)
    plies = (
        {}
        if row.human_moves is None
        else {line.ply: line for line in HUMAN_MOVES.validate_python(row.human_moves)}
    )
    ply: HumanPly | None = plies.get(half_move) if group is not None else None
    board = chess.Board()
    for uci in moves[: half_move - 1]:
        board.push_uci(uci)
    return facts_at(
        board,
        chess.Move.from_uci(moves[half_move - 1]),
        positions[half_move - 1],
        positions[half_move],
        flag,
        ply,
        group,
    )


def _store(
    database: Database,
    user_id: UUID,
    game_id: UUID,
    half_move: int,
    explainer: Explainer,
    key: str,
    text: str,
) -> None:
    try:
        with database.transaction(user_id) as session:
            session.execute(
                delete(Explanation).where(
                    Explanation.game_id == game_id,
                    Explanation.user_id == user_id,
                    Explanation.half_move == half_move,
                )
            )
            session.execute(
                insert(Explanation)
                .values(
                    game_id=game_id,
                    half_move=half_move,
                    user_id=user_id,
                    facts_sha256=key,
                    text=text,
                    provider=explainer.provider,
                    model=explainer.model,
                    prompt_version=PROMPT_VERSION,
                )
                .on_conflict_do_nothing()
            )
    except DBAPIError as error:
        if sqlstate(error) == FOREIGN_KEY_VIOLATION:
            raise ApiError(404) from None
        raise


async def _within_limits(limiter: RateLimiter, user_id: UUID) -> bool:
    now = datetime.now(UTC)
    day = f"{now:%Y-%m-%d}"
    try:
        await limiter.check(
            f"rl:user:{user_id}:explanations:{day}",
            LLM_EXPLANATIONS_PER_DAY,
            read=False,
            window_seconds=seconds_left(now),
        )
    except RateLimited as refusal:
        raise ApiError(
            429,
            "daily_explanation_limit_reached",
            f"You can ask for {LLM_EXPLANATIONS_PER_DAY} explanations a day. "
            "They start again tomorrow (UTC).",
            headers=refusal.headers,
        ) from None
    try:
        for key, limit, window in (
            (f"rl:llm:day:{day}", LLM_GLOBAL_PER_DAY, seconds_left(now)),
            ("rl:llm:minute", LLM_GLOBAL_PER_MINUTE, MINUTE_SECONDS),
        ):
            await limiter.check(key, limit, read=False, window_seconds=window)
    except RateLimited:
        return False
    return True


@router.post("/{game_id}/explanations")
async def explain_move(
    game_id: UUID, body: ExplainRequest, request: Request, user_id: UserId
) -> Envelope[Answer]:
    state = request.app.state
    explainer: Explainer | None = state.explainer
    gate: ProviderGate = state.llm_gate
    half_move = body.half_move
    facts, stored = await run_in_threadpool(
        _facts, state.database, user_id, game_id, half_move
    )

    def answer(explained: Explained) -> Envelope[Answer]:
        return ok(
            Answer(
                half_move=half_move,
                text=explained.text,
                source=explained.source,
                reason=explained.reason,
            )
        )

    if explainer is None:
        return answer(template(facts, NO_PROVIDER))
    key = cache_key(facts, explainer.provider, explainer.model)
    if stored is not None and stored[0] == key:
        return answer(Explained(stored[1], "llm"))
    if gate.busy or not await _within_limits(state.limiter, user_id):
        return answer(template(facts, RATE_LIMITED))
    explained = await run_in_threadpool(gate.call, explainer, facts)
    if explained.source == "llm":
        await run_in_threadpool(
            _store,
            state.database,
            user_id,
            game_id,
            half_move,
            explainer,
            key,
            explained.text,
        )
    return answer(explained)
