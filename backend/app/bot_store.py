from typing import NamedTuple, cast
from uuid import UUID

from sqlalchemy import func, update

from app.bot_rules import BotResult, Ending
from app.bot_state import ACTIVE, DEAD
from app.db import Database
from app.human_moves import ModelName
from app.models import BotGame
from app.vocab import Color, Site


class BotGameGone(Exception):
    pass


class Claimed(NamedTuple):
    model: ModelName
    site: Site
    your_color: Color
    your_rating: int
    goal_rating: int
    seed: int


class BotStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    def claim(self, user_id: UUID, game_id: UUID) -> Claimed | None:
        with self._database.transaction(user_id) as session:
            row = session.execute(
                update(BotGame)
                .where(
                    BotGame.id == game_id,
                    BotGame.user_id == user_id,
                    BotGame.status == "queued",
                    ~DEAD,
                )
                .values(status="running", updated_at=func.now())
                .returning(
                    BotGame.model,
                    BotGame.site,
                    BotGame.your_color,
                    BotGame.your_rating,
                    BotGame.goal_rating,
                    BotGame.seed,
                )
            ).one_or_none()
            if row is None:
                return None
            model, site, color, your_rating, goal_rating, seed = row
            return Claimed(
                cast(ModelName, model),
                cast(Site, site),
                cast(Color, color),
                your_rating,
                goal_rating,
                seed,
            )

    def save(
        self,
        user_id: UUID,
        game_id: UUID,
        moves: str,
        result: BotResult,
        ending: Ending,
    ) -> None:
        with self._database.transaction(user_id) as session:
            done = session.scalar(
                update(BotGame)
                .where(
                    BotGame.id == game_id,
                    BotGame.user_id == user_id,
                    BotGame.status == "running",
                )
                .values(
                    status="done",
                    error_code=None,
                    moves=moves,
                    result=result,
                    ending=ending,
                    updated_at=func.now(),
                )
                .returning(BotGame.id)
            )
            if done is None:
                raise BotGameGone

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None:
        with self._database.transaction(user_id) as session:
            session.execute(
                update(BotGame)
                .where(
                    BotGame.id == game_id,
                    BotGame.user_id == user_id,
                    BotGame.status.in_(ACTIVE),
                )
                .values(status="failed", error_code=code, updated_at=func.now())
            )
