from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, get_args
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select

from app.db import Database
from app.deps import UserId
from app.envelope import Envelope, ok
from app.explain import MistakeType
from app.games import SeverityCounts
from app.goals import COLUMNS as GOAL_COLUMNS
from app.goals import Goal
from app.limits import WEAKNESS_FLAGGED, WEAKNESS_GAMES, WEAKNESSES_PER_MINUTE
from app.models import Analysis, Game, RatingGoal
from app.ratelimit import RateLimiter
from app.vocab import Site, TimeClass
from app.weakness_tags import PHASES, GameTags, Phase, Tagged, tag_game

router = APIRouter(prefix="/weaknesses")

MISTAKE_TYPES: tuple[MistakeType, ...] = get_args(MistakeType)
EXAMPLES = 3
COLUMNS = (
    Game.id,
    Game.site,
    Game.time_class,
    Game.played_at,
    Game.user_color,
    Game.moves,
    Analysis.evals,
    Analysis.human_moves,
)


class PhaseRow(BaseModel):
    phase: Phase
    your_moves: int
    flagged: SeverityCounts


class Example(BaseModel):
    game_id: UUID
    half_move: int


class TypeRow(BaseModel):
    type: MistakeType
    flagged: SeverityCounts
    also_at_goal: int
    rare_at_goal: int
    unknown_at_goal: int
    examples: list[Example]


class Weaknesses(BaseModel):
    games: int
    phases: list[PhaseRow]
    types: list[TypeRow]
    goals: list[Goal]


def _counts(tags: Iterable[Tagged]) -> SeverityCounts:
    tally = Counter(tag.severity for tag in tags)
    return SeverityCounts(
        inaccuracy=tally["inaccuracy"],
        mistake=tally["mistake"],
        blunder=tally["blunder"],
    )


def _type_row(kind: MistakeType, found: Sequence[tuple[UUID, Tagged]]) -> TypeRow:
    tags = [tag for _, tag in found]
    goals = Counter(tag.goal for tag in tags)
    return TypeRow(
        type=kind,
        flagged=_counts(tags),
        also_at_goal=goals["also"],
        rare_at_goal=goals["rare"],
        unknown_at_goal=goals["unknown"],
        examples=[
            Example(game_id=game_id, half_move=tag.half_move)
            for game_id, tag in found[:EXAMPLES]
        ],
    )


def take_games(
    rows: Sequence[Any], ratings: Mapping[tuple[Site, TimeClass], int]
) -> list[tuple[Any, GameTags]]:
    """The newest games, each whole, up to the one whose flagged moves bring the total
    to `WEAKNESS_FLAGGED`: every flagged move is replayed and explained, so this caps
    the work of one request. The newest game is always taken.
    """
    taken: list[tuple[Any, GameTags]] = []
    flagged = 0
    for row in rows:
        game = tag_game(row, ratings.get((row.site, row.time_class)))
        taken.append((row, game))
        flagged += len(game.flagged)
        if flagged >= WEAKNESS_FLAGGED:
            break
    return taken


def summarize(rows: Sequence[Any], goals: Sequence[Goal]) -> Weaknesses:
    """What the newest reviewed games show, from rows that come newest first, and
    only as many of them as `WEAKNESS_FLAGGED` allows. Each row is judged at the
    cutoffs of the goal for its site and time class, if any.
    """
    ratings = {(goal.site, goal.time_class): goal.goal_rating for goal in goals}
    taken = take_games(rows, ratings)
    games = [game for _, game in taken]
    found = [(row.id, tag) for row, game in taken for tag in game.flagged]
    by_type = {
        kind: [pair for pair in found if pair[1].type == kind] for kind in MISTAKE_TYPES
    }
    used = {(row.site, row.time_class) for row, _ in taken}
    return Weaknesses(
        games=len(taken),
        phases=[
            PhaseRow(
                phase=phase,
                your_moves=sum(game.your_moves[phase] for game in games),
                flagged=_counts(tag for _, tag in found if tag.phase == phase),
            )
            for phase in PHASES
        ],
        types=[
            _type_row(kind, pairs)
            for kind, pairs in sorted(by_type.items(), key=lambda item: -len(item[1]))
            if pairs
        ],
        goals=[goal for goal in goals if (goal.site, goal.time_class) in used],
    )


def read_games(
    database: Database, user_id: UUID, site: Site | None, time_class: TimeClass | None
) -> tuple[list[Any], list[Goal]]:
    equal = [
        column == value
        for column, value in ((Game.site, site), (Game.time_class, time_class))
        if value is not None
    ]
    with database.transaction(user_id) as session:
        rows = session.execute(
            select(*COLUMNS)
            .join(Analysis, Analysis.game_id == Game.id)
            .where(Game.user_id == user_id, *equal)
            .order_by(Game.played_at.desc(), Game.id.desc())
            .limit(WEAKNESS_GAMES)
        ).all()
        goals = session.execute(
            select(*GOAL_COLUMNS)
            .where(RatingGoal.user_id == user_id)
            .order_by(RatingGoal.site, RatingGoal.time_class)
        ).all()
    return list(rows), [Goal.model_validate(goal) for goal in goals]


@router.get("")
async def get_weaknesses(
    request: Request,
    user_id: UserId,
    site: Site | None = None,
    time_class: TimeClass | None = None,
) -> Envelope[Weaknesses]:
    limiter: RateLimiter = request.app.state.limiter
    await limiter.check(
        f"rl:user:{user_id}:weaknesses", WEAKNESSES_PER_MINUTE, read=False
    )
    rows, goals = await run_in_threadpool(
        read_games, request.app.state.database, user_id, site, time_class
    )
    return ok(await run_in_threadpool(summarize, rows, goals))
