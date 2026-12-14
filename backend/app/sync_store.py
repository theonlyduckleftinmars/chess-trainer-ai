from collections.abc import Sequence
from datetime import datetime
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import (
    SmallInteger,
    Text,
    Uuid,
    cast,
    column,
    delete,
    func,
    select,
    update,
    values,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db import Database
from app.game_check import ImportedGame
from app.limits import MAX_GAMES_PER_USER
from app.logs import FOREIGN_KEY_VIOLATION, PROBLEMS, sqlstate
from app.models import AccountRating, ChessAccount, Game, RatingGoal, SyncJob
from app.openings import tag_game
from app.ratings import SiteRating
from app.sync_state import ACTIVE, DEAD
from app.vocab import GATED_SITE, Site


class NewGame(NamedTuple):
    id: UUID
    played_at: datetime


class SyncGone(Exception):
    pass


class AccountGone(Exception):
    pass


class AccountNotVerified(Exception):
    pass


def _insert_games(
    session: Session, user_id: UUID, site: Site, games: Sequence[ImportedGame]
) -> list[NewGame]:
    added = session.execute(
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
                    **tag_game(game.moves, game.user_color)._asdict(),
                }
                for game in games
            ]
        )
        .on_conflict_do_nothing(
            index_elements=[Game.user_id, Game.site, Game.external_id]
        )
        .returning(Game.id, Game.played_at)
    ).all()
    oldest = (
        select(Game.id)
        .where(Game.user_id == user_id)
        .order_by(Game.played_at.desc(), Game.id.desc())
        .offset(MAX_GAMES_PER_USER)
    )
    dropped = set(
        session.scalars(
            delete(Game)
            .where(Game.user_id == user_id, Game.id.in_(oldest))
            .returning(Game.id)
        ).all()
    )
    return [NewGame(row.id, row.played_at) for row in added if row.id not in dropped]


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

    def tag_untagged(self, user_id: UUID) -> None:
        with self._database.transaction(user_id) as session:
            rows = session.execute(
                select(Game.id, Game.moves, Game.user_color).where(
                    Game.user_id == user_id, Game.opening_name.is_(None)
                )
            ).all()
            found = []
            skipped = 0
            for row in rows:
                try:
                    found.append((row.id, *tag_game(row.moves, row.user_color)))
                except ValueError:
                    skipped += 1
            if skipped:
                PROBLEMS.warning(
                    "games skipped when labelling openings count=%d", skipped
                )
            if not found:
                return
            tags = values(
                column("id", Uuid),
                column("opening_eco", Text),
                column("opening_name", Text),
                column("book_exit_ply", SmallInteger),
                column("book_exit_by", Text),
                name="tags",
            ).data(found)
            session.execute(
                update(Game)
                .where(Game.id == tags.c.id, Game.user_id == user_id)
                .values(
                    opening_eco=tags.c.opening_eco,
                    opening_name=tags.c.opening_name,
                    book_exit_ply=cast(tags.c.book_exit_ply, SmallInteger),
                    book_exit_by=tags.c.book_exit_by,
                )
                .execution_options(synchronize_session=False)
            )

    def username(self, user_id: UUID, site: Site) -> str | None:
        with self._database.transaction(user_id) as session:
            row = session.execute(
                select(ChessAccount.username, ChessAccount.verified_at).where(
                    ChessAccount.user_id == user_id, ChessAccount.site == site
                )
            ).one_or_none()
        if row is None:
            return None
        if site == GATED_SITE and row.verified_at is None:
            raise AccountNotVerified
        username: str = row.username
        return username

    def last_synced_at(self, user_id: UUID, site: Site) -> datetime | None:
        with self._database.transaction(user_id) as session:
            return session.scalar(
                select(ChessAccount.last_synced_at).where(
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
    ) -> list[NewGame]:
        with self._database.transaction(user_id) as session:
            try:
                kept = _insert_games(session, user_id, site, games) if games else []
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
                    imported_count=SyncJob.imported_count + len(kept),
                    skipped_count=SyncJob.skipped_count + skipped,
                    updated_at=func.now(),
                )
                .returning(SyncJob.id)
            )
            if counted is None:
                raise SyncGone
            return kept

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

    def save_ratings(
        self, user_id: UUID, site: Site, ratings: Sequence[SiteRating]
    ) -> None:
        if not ratings:
            return
        new = insert(AccountRating).values(
            [
                {
                    "user_id": user_id,
                    "site": site,
                    "time_class": found.time_class,
                    "rating": found.rating,
                    "provisional": found.provisional,
                }
                for found in ratings
            ]
        )
        with self._database.transaction(user_id) as session:
            session.execute(
                new.on_conflict_do_update(
                    index_elements=[
                        AccountRating.user_id,
                        AccountRating.site,
                        AccountRating.time_class,
                    ],
                    set_={
                        "rating": new.excluded.rating,
                        "provisional": new.excluded.provisional,
                        "updated_at": func.now(),
                    },
                )
            )
            session.execute(
                update(RatingGoal)
                .where(
                    RatingGoal.user_id == user_id,
                    RatingGoal.site == site,
                    AccountRating.user_id == RatingGoal.user_id,
                    AccountRating.site == RatingGoal.site,
                    AccountRating.time_class == RatingGoal.time_class,
                    RatingGoal.current_rating != AccountRating.rating,
                )
                .values(current_rating=AccountRating.rating)
                .execution_options(synchronize_session=False)
            )

    def fail(
        self,
        user_id: UUID,
        sync_id: UUID,
        code: str,
        switch_off: Site | None = None,
    ) -> None:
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
            if switch_off is not None:
                session.execute(
                    update(ChessAccount)
                    .where(
                        ChessAccount.user_id == user_id,
                        ChessAccount.site == switch_off,
                    )
                    .values(auto_sync_until=None)
                )
