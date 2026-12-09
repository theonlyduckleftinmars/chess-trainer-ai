from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db import Database
from app.game_check import ImportedGame
from app.limits import MAX_GAMES_PER_USER
from app.logs import FOREIGN_KEY_VIOLATION, sqlstate
from app.models import ChessAccount, Game, SyncJob
from app.sync_state import ACTIVE, DEAD
from app.vocab import Site


class SyncGone(Exception):
    pass


class AccountGone(Exception):
    pass


def _insert_games(
    session: Session, user_id: UUID, site: Site, games: Sequence[ImportedGame]
) -> int:
    added = session.scalars(
        insert(Game)
        .values(
            [
                {
                    "user_id": user_id,
                    "site": site,
                    "external_id": game.external_id,
                    "played_at": game.played_at,
                    "time_class": game.time_class,
                    "user_color": game.user_color,
                    "result": game.result,
                    "user_rating": game.user_rating,
                    "opponent_rating": game.opponent_rating,
                    "moves": game.moves,
                }
                for game in games
            ]
        )
        .on_conflict_do_nothing(
            index_elements=[Game.user_id, Game.site, Game.external_id]
        )
        .returning(Game.id)
    ).all()
    oldest = (
        select(Game.id)
        .where(Game.user_id == user_id)
        .order_by(Game.played_at.desc(), Game.id.desc())
        .offset(MAX_GAMES_PER_USER)
    )
    dropped = session.scalars(
        delete(Game)
        .where(Game.user_id == user_id, Game.id.in_(oldest))
        .returning(Game.id)
    ).all()
    return len(set(added) - set(dropped))


class SyncStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    def claim(self, user_id: UUID, sync_id: UUID) -> Site | None:
        with self._database.transaction(user_id) as session:
            site: Site | None = session.scalar(
                update(SyncJob)
                .where(
                    SyncJob.id == sync_id,
                    SyncJob.user_id == user_id,
                    SyncJob.status == "queued",
                    ~DEAD,
                )
                .values(status="running", updated_at=func.now())
                .returning(SyncJob.site)
            )
            return site

    def username(self, user_id: UUID, site: Site) -> str | None:
        with self._database.transaction(user_id) as session:
            return session.scalar(
                select(ChessAccount.username).where(
                    ChessAccount.user_id == user_id, ChessAccount.site == site
                )
            )

    def save(
        self,
        user_id: UUID,
        sync_id: UUID,
        site: Site,
        games: Sequence[ImportedGame],
        skipped: int,
    ) -> None:
        with self._database.transaction(user_id) as session:
            try:
                imported = _insert_games(session, user_id, site, games) if games else 0
            except DBAPIError as error:
                if sqlstate(error) == FOREIGN_KEY_VIOLATION:
                    raise AccountGone from None
                raise
            counted = session.scalar(
                update(SyncJob)
                .where(
                    SyncJob.id == sync_id,
                    SyncJob.user_id == user_id,
                    SyncJob.status == "running",
                )
                .values(
                    imported_count=SyncJob.imported_count + imported,
                    skipped_count=SyncJob.skipped_count + skipped,
                    updated_at=func.now(),
                )
                .returning(SyncJob.id)
            )
            if counted is None:
                raise SyncGone

    def finish(self, user_id: UUID, sync_id: UUID, site: Site) -> None:
        with self._database.transaction(user_id) as session:
            done = session.scalar(
                update(SyncJob)
                .where(
                    SyncJob.id == sync_id,
                    SyncJob.user_id == user_id,
                    SyncJob.status == "running",
                )
                .values(status="done", updated_at=func.now())
                .returning(SyncJob.id)
            )
            if done is None:
                raise SyncGone
            session.execute(
                update(ChessAccount)
                .where(ChessAccount.user_id == user_id, ChessAccount.site == site)
                .values(last_synced_at=func.now())
            )

    def fail(self, user_id: UUID, sync_id: UUID, code: str) -> None:
        with self._database.transaction(user_id) as session:
            session.execute(
                update(SyncJob)
                .where(
                    SyncJob.id == sync_id,
                    SyncJob.user_id == user_id,
                    SyncJob.status.in_(ACTIVE),
                )
                .values(status="failed", error_code=code, updated_at=func.now())
            )
