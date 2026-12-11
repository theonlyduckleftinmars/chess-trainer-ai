from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, NamedTuple, cast
from uuid import UUID

import chess
from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError

from app.db import Database
from app.deps import UserId
from app.envelope import ApiError, Envelope, ok
from app.evals import UCI_MOVE, Position
from app.explain import MistakeType, explain
from app.explanations import NOT_FLAGGED, flagged_move, review_of
from app.human_moves import HUMAN_MOVES
from app.human_view import HumanMove, group_for
from app.human_view import human_moves as human_moves_at
from app.limits import MAX_HALF_MOVES, PUZZLE_BATCH, WEAKNESSES_PER_MINUTE
from app.logs import FOREIGN_KEY_VIOLATION, sqlstate
from app.models import PuzzleProgress
from app.puzzle_check import (
    Decision,
    NotChecked,
    Setup,
    Verdict,
    after_guess,
    decide,
    judged,
)
from app.puzzle_engine import EngineSlot
from app.puzzle_pool import Entry, Key, Outcome, Progress, line_up, schedule
from app.ratelimit import RateLimiter
from app.vocab import Color, Site, TimeClass
from app.weakness_tags import Phase
from app.weaknesses import read_games, take_games

router = APIRouter(prefix="/puzzles")

MAX_WRONG_TRIES = 50
MAX_HINTS = 2
PieceName = Literal["pawn", "knight", "bishop", "rook", "queen", "king"]


class Puzzle(BaseModel):
    game_id: UUID
    half_move: int
    site: Site
    time_class: TimeClass
    played_at: datetime
    your_color: Color
    severity: Literal["inaccuracy", "mistake", "blunder"]
    type: MistakeType
    phase: Phase
    fen: str
    previous_move: str | None
    previous_san: str | None
    hint_square: str
    hint_piece: PieceName
    repeat: bool


class Puzzles(BaseModel):
    puzzles: list[Puzzle]
    due: int
    new: int
    next_due_at: datetime | None
    games: int


class Attempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game_id: UUID
    half_move: int = Field(strict=True, ge=1, le=MAX_HALF_MOVES)
    move: Annotated[str, StringConstraints(pattern=UCI_MOVE)] | None
    wrong_tries: int = Field(strict=True, ge=0, le=MAX_WRONG_TRIES)
    hints: int = Field(strict=True, ge=0, le=MAX_HINTS)


class Answer(BaseModel):
    best_move: str
    best_san: str
    game_move: str
    game_san: str
    game_chance_after: float
    explanation: str
    human_moves: list[HumanMove] | None
    human_rating: int | None


class Checked(BaseModel):
    result: Verdict
    reason: NotChecked | None
    chance_before: float
    chance_after: float | None
    reply: str | None
    answer: Answer | None


def _puzzle(found: Entry, repeat: bool) -> Puzzle:
    row, tag, spot = found
    board, best = spot.board, spot.best
    mover = cast(int, board.piece_type_at(best.from_square))
    previous_move = previous_san = None
    if board.move_stack:
        earlier = board.copy()
        last = earlier.pop()
        previous_move, previous_san = last.uci(), earlier.san(last)
    return Puzzle(
        game_id=row.id,
        half_move=tag.half_move,
        site=row.site,
        time_class=row.time_class,
        played_at=row.played_at,
        your_color=row.user_color,
        severity=tag.severity,
        type=tag.type,
        phase=tag.phase,
        fen=board.fen(),
        previous_move=previous_move,
        previous_san=previous_san,
        hint_square=chess.square_name(best.from_square),
        hint_piece=cast(PieceName, chess.piece_name(mover)),
        repeat=repeat,
    )


def read_progress(
    database: Database, user_id: UUID, game_ids: Sequence[UUID]
) -> dict[Key, Progress]:
    with database.transaction(user_id) as session:
        rows = session.execute(
            select(
                PuzzleProgress.game_id,
                PuzzleProgress.half_move,
                PuzzleProgress.step,
                PuzzleProgress.due_at,
            ).where(
                PuzzleProgress.user_id == user_id,
                PuzzleProgress.game_id.in_(game_ids),
            )
        ).all()
    return {
        (row.game_id, row.half_move): Progress(row.step, row.due_at) for row in rows
    }


def serve(
    rows: Sequence[Any],
    goals: Sequence[Any],
    progress: dict[Key, Progress],
    kind: MistakeType | None,
    phase: Phase | None,
    now: datetime,
) -> Puzzles:
    ratings = {(goal.site, goal.time_class): goal.goal_rating for goal in goals}
    taken = take_games(rows, ratings)
    line = line_up(taken, progress, kind, phase, now)
    batch = [(found, True) for found in line.due]
    batch += [(found, False) for found in line.new]
    return Puzzles(
        puzzles=[_puzzle(found, repeat) for found, repeat in batch[:PUZZLE_BATCH]],
        due=len(line.due),
        new=len(line.new),
        next_due_at=line.next_due_at,
        games=len(taken),
    )


@router.get("")
async def get_puzzles(
    request: Request,
    user_id: UserId,
    kind: Annotated[MistakeType | None, Query(alias="type")] = None,
    phase: Phase | None = None,
) -> Envelope[Puzzles]:
    limiter: RateLimiter = request.app.state.limiter
    await limiter.check(
        f"rl:user:{user_id}:weaknesses", WEAKNESSES_PER_MINUTE, read=False
    )
    database = request.app.state.database
    rows, goals = await run_in_threadpool(read_games, database, user_id, None, None)
    progress = await run_in_threadpool(
        read_progress, database, user_id, [row.id for row in rows]
    )
    return ok(
        await run_in_threadpool(
            serve, rows, goals, progress, kind, phase, datetime.now(UTC)
        )
    )


def _setup(row: Any, goal: int | None, half_move: int) -> Setup:
    positions, moves, flag = flagged_move(row, goal, half_move)
    board = chess.Board()
    for uci in moves[: half_move - 1]:
        board.push_uci(uci)
    before = positions[half_move - 1]
    best = before.best_move(board)
    if best is None:
        raise ApiError(422, "not_flagged", NOT_FLAGGED)
    return Setup(
        board=board,
        color=row.user_color,
        flag=flag,
        best=best,
        played=board.parse_uci(moves[half_move - 1]),
        before=before,
        after=positions[half_move],
    )


def _guess(board: chess.Board, uci: str) -> chess.Move:
    try:
        move = board.parse_uci(uci)
    except ValueError:
        move = None
    if not move:
        raise ApiError(422, "illegal_move", "That move is not legal in this position.")
    return move


def _answer(setup: Setup, row: Any, goal: int | None, half_move: int) -> Answer:
    group = None if goal is None else group_for(row.site, goal)
    plies = (
        {}
        if row.human_moves is None
        else {line.ply: line for line in HUMAN_MOVES.validate_python(row.human_moves)}
    )
    board = setup.board
    return Answer(
        best_move=setup.best.uci(),
        best_san=board.san(setup.best),
        game_move=setup.played.uci(),
        game_san=board.san(setup.played),
        game_chance_after=round(setup.flag.chance_after, 1),
        explanation=explain(board, setup.played, setup.before, setup.after).text,
        human_moves=human_moves_at(board, plies.get(half_move), group),
        human_rating=None if group is None else goal,
    )


def _outcome(verdict: Verdict, body: Attempt) -> Outcome | None:
    if verdict == "revealed":
        return "missed"
    if verdict != "solved":
        return None
    return "clean" if body.wrong_tries == 0 and body.hints == 0 else "helped"


def record_try(
    database: Database, user_id: UUID, game_id: UUID, half_move: int, outcome: Outcome
) -> None:
    try:
        with database.transaction(user_id) as session:
            step = session.execute(
                select(PuzzleProgress.step).where(
                    PuzzleProgress.user_id == user_id,
                    PuzzleProgress.game_id == game_id,
                    PuzzleProgress.half_move == half_move,
                )
            ).scalar_one_or_none()
            new, days = schedule(step, outcome)
            changes = {
                "step": new,
                "due_at": func.now() + timedelta(days=days),
                "last_result": outcome,
                "updated_at": func.now(),
            }
            session.execute(
                insert(PuzzleProgress)
                .values(
                    game_id=game_id, half_move=half_move, user_id=user_id, **changes
                )
                .on_conflict_do_update(
                    index_elements=[PuzzleProgress.game_id, PuzzleProgress.half_move],
                    set_=changes,
                    where=and_(
                        PuzzleProgress.user_id == user_id,
                        PuzzleProgress.due_at <= func.now(),
                    ),
                )
            )
    except DBAPIError as error:
        if sqlstate(error) == FOREIGN_KEY_VIOLATION:
            raise ApiError(404) from None
        raise


class Read(NamedTuple):
    row: Any
    goal: int | None
    setup: Setup


def _judge(
    database: Database, user_id: UUID, body: Attempt
) -> tuple[Read, Decision | chess.Board]:
    """Everything stored data can say about an attempt: its decision, or the position
    after the guess when only a search can settle it. No transaction is left open.
    """
    with database.transaction(user_id) as session:
        row, goal = review_of(session, user_id, body.game_id)
    setup = _setup(row, goal, body.half_move)
    read = Read(row, goal, setup)
    if body.move is None:
        return read, Decision("revealed", None, None)
    guess = _guess(setup.board, body.move)
    decided = decide(setup, guess)
    return read, after_guess(setup, guess) if decided is None else decided


async def _searched(
    state: Any, user_id: UUID, setup: Setup, ahead: chess.Board
) -> Decision:
    slot: EngineSlot = state.puzzle_engine
    found = await slot.check(state.limiter, user_id, ahead)
    if isinstance(found, Position):
        return judged(setup, ahead, found)
    return Decision("not_checked", None, None, found)


def _finish(
    database: Database, user_id: UUID, body: Attempt, read: Read, decision: Decision
) -> Checked:
    outcome = _outcome(decision.verdict, body)
    checked = Checked(
        result=decision.verdict,
        reason=decision.reason,
        chance_before=round(read.setup.flag.chance_before, 1),
        chance_after=None
        if decision.chance_after is None
        else round(decision.chance_after, 1),
        reply=decision.reply,
        answer=None
        if outcome is None
        else _answer(read.setup, read.row, read.goal, body.half_move),
    )
    if outcome is not None:
        record_try(database, user_id, body.game_id, body.half_move, outcome)
    return checked


@router.post("/attempts")
async def attempt(
    body: Attempt, request: Request, user_id: UserId
) -> Envelope[Checked]:
    state = request.app.state
    read, settled = await run_in_threadpool(_judge, state.database, user_id, body)
    if isinstance(settled, chess.Board):
        settled = await _searched(state, user_id, read.setup, settled)
    return ok(
        await run_in_threadpool(_finish, state.database, user_id, body, read, settled)
    )
