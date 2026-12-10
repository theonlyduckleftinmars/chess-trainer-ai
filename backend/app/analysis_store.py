from collections.abc import Sequence
from typing import NamedTuple, cast
from uuid import UUID

from sqlalchemy import case, delete, exists, func, insert, or_, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.sql.selectable import Exists

from app.analysis_state import ACTIVE, DEAD
from app.db import Database
from app.engine import ENGINE_NAME, NODE_LIMIT
from app.evals import Position
from app.human_moves import HUMAN_MOVES, HumanPly
from app.logs import FOREIGN_KEY_VIOLATION, sqlstate
from app.models import Analysis, Game
from app.vocab import Color, Site, TimeClass


class GameGone(Exception):
    pass


class Claimed(NamedTuple):
    moves: str
    drawn: bool
    color: Color
    site: Site
    time_class: TimeClass
    opponent_rating: int


def current_review() -> Exists:
    """Whether the game has a review by this engine, at this node limit, that has its
    lines. One test for reserving a review, for its status and for `review_outdated`.
    """
    return (
        exists()
        .where(
            Analysis.game_id == Game.id,
            Analysis.engine == ENGINE_NAME,
            Analysis.node_limit == NODE_LIMIT,
            Analysis.human_moves.is_not(None),
        )
        .correlate_except(Analysis)
    )


class AnalysisStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    def claim(self, user_id: UUID, game_id: UUID) -> Claimed | None:
        with self._database.transaction(user_id) as session:
            row = session.execute(
                update(Game)
                .where(
                    Game.id == game_id,
                    Game.user_id == user_id,
                    Game.analysis_status == "queued",
                    ~DEAD,
                )
                .values(analysis_status="running", analysis_started_at=func.now())
                .returning(
                    Game.moves,
                    Game.result,
                    Game.user_color,
                    Game.site,
                    Game.time_class,
                    Game.opponent_rating,
                )
            ).one_or_none()
            if row is None:
                return None
            moves, result, color, site, time_class, opponent_rating = row
            return Claimed(
                moves,
                result == "draw",
                cast(Color, color),
                cast(Site, site),
                cast(TimeClass, time_class),
                opponent_rating,
            )

    def save(
        self,
        user_id: UUID,
        game_id: UUID,
        positions: Sequence[Position],
        human_moves: Sequence[HumanPly],
    ) -> None:
        running = exists().where(
            Game.id == game_id,
            Game.user_id == user_id,
            Game.analysis_status == "running",
        )
        # Its own transaction: waiting for the user's row while holding the old review's
        # row deadlocks with deleting the account, which takes them the other way round.
        # Only reads take part in the check, so it holds no lock. The review goes only
        # while the game is running, so a late second job leaves the first one's review
        with self._database.transaction(user_id) as session:
            if not session.scalar(select(running)):
                raise GameGone
            session.execute(
                delete(Analysis).where(Analysis.game_id == game_id, running)
            )
        with self._database.transaction(user_id) as session:
            try:
                session.execute(
                    insert(Analysis).values(
                        game_id=game_id,
                        user_id=user_id,
                        engine=ENGINE_NAME,
                        node_limit=NODE_LIMIT,
                        evals=[p.model_dump(exclude_none=True) for p in positions],
                        human_moves=HUMAN_MOVES.dump_python(
                            list(human_moves), mode="json"
                        ),
                    )
                )
            except DBAPIError as error:
                if sqlstate(error) == FOREIGN_KEY_VIOLATION:
                    raise GameGone from None
                raise
            done = session.scalar(
                update(Game)
                .where(
                    Game.id == game_id,
                    Game.user_id == user_id,
                    Game.analysis_status == "running",
                )
                .values(analysis_status="done", analysis_error=None)
                .returning(Game.id)
            )
            if done is None:
                raise GameGone

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None:
        with self._database.transaction(user_id) as session:
            session.execute(
                update(Game)
                .where(
                    Game.id == game_id,
                    Game.user_id == user_id,
                    Game.analysis_status.in_(ACTIVE),
                )
                .values(analysis_status="failed", analysis_error=code)
            )

    def reserve(self, user_id: UUID, game_id: UUID) -> bool:
        with self._database.transaction(user_id) as session:
            reserved = session.scalar(
                update(Game)
                .where(
                    Game.id == game_id,
                    Game.user_id == user_id,
                    or_(Game.analysis_status.not_in(ACTIVE), DEAD),
                    ~current_review(),
                )
                .values(
                    analysis_status="queued",
                    analysis_started_at=func.now(),
                    analysis_error=None,
                )
                .returning(Game.id)
            )
            return reserved is not None

    def status(self, user_id: UUID, game_id: UUID) -> tuple[str, bool] | None:
        with self._database.transaction(user_id) as session:
            row = session.execute(
                select(
                    case((DEAD, "failed"), else_=Game.analysis_status),
                    current_review(),
                ).where(Game.id == game_id, Game.user_id == user_id)
            ).one_or_none()
            return None if row is None else (row[0], row[1])
