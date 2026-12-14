from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKeyConstraint,
    SmallInteger,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NEW_UUID = text("gen_random_uuid()")


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, datetime: DateTime(timezone=True)}


class ChessAccount(Base):
    __tablename__ = "chess_accounts"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NEW_UUID)
    user_id: Mapped[UUID]
    site: Mapped[str]
    username: Mapped[str]
    last_synced_at: Mapped[datetime | None]
    auto_sync_until: Mapped[datetime | None]
    verified_at: Mapped[datetime | None]


class RatingGoal(Base):
    __tablename__ = "rating_goals"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NEW_UUID)
    user_id: Mapped[UUID]
    site: Mapped[str]
    time_class: Mapped[str]
    current_rating: Mapped[int]
    goal_rating: Mapped[int]


class AccountRating(Base):
    __tablename__ = "account_ratings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "site"],
            ["chess_accounts.user_id", "chess_accounts.site"],
            ondelete="CASCADE",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    site: Mapped[str] = mapped_column(primary_key=True)
    time_class: Mapped[str] = mapped_column(primary_key=True)
    rating: Mapped[int]
    provisional: Mapped[bool] = mapped_column(server_default="false")
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "site"],
            ["chess_accounts.user_id", "chess_accounts.site"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NEW_UUID)
    user_id: Mapped[UUID]
    site: Mapped[str]
    external_id: Mapped[str]
    played_at: Mapped[datetime]
    time_class: Mapped[str]
    user_color: Mapped[str]
    result: Mapped[str]
    user_rating: Mapped[int]
    opponent_rating: Mapped[int]
    moves: Mapped[str]
    analysis_status: Mapped[str] = mapped_column(server_default="none")
    analysis_started_at: Mapped[datetime | None]
    analysis_error: Mapped[str | None]
    opening_eco: Mapped[str | None]
    opening_name: Mapped[str | None]
    book_exit_ply: Mapped[int | None] = mapped_column(SmallInteger)
    book_exit_by: Mapped[str | None]


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["game_id", "user_id"],
            ["games.id", "games.user_id"],
            ondelete="CASCADE",
        ),
    )

    game_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID]
    engine: Mapped[str]
    node_limit: Mapped[int]
    evals: Mapped[list[Any]] = mapped_column(JSONB)
    human_moves: Mapped[list[Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Explanation(Base):
    __tablename__ = "explanations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["game_id", "user_id"],
            ["games.id", "games.user_id"],
            ondelete="CASCADE",
        ),
    )

    game_id: Mapped[UUID] = mapped_column(primary_key=True)
    half_move: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    user_id: Mapped[UUID]
    facts_sha256: Mapped[str]
    text: Mapped[str]
    provider: Mapped[str]
    model: Mapped[str]
    prompt_version: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PuzzleProgress(Base):
    __tablename__ = "puzzle_progress"
    __table_args__ = (
        ForeignKeyConstraint(
            ["game_id", "user_id"],
            ["games.id", "games.user_id"],
            ondelete="CASCADE",
        ),
    )

    game_id: Mapped[UUID] = mapped_column(primary_key=True)
    half_move: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    user_id: Mapped[UUID]
    step: Mapped[int] = mapped_column(SmallInteger)
    due_at: Mapped[datetime]
    last_result: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class BoardVisionProgress(Base):
    __tablename__ = "board_vision_progress"

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    skill: Mapped[str] = mapped_column(primary_key=True)
    side: Mapped[str] = mapped_column(primary_key=True)
    item: Mapped[str] = mapped_column(primary_key=True)
    state: Mapped[str]
    run: Mapped[int] = mapped_column(SmallInteger)
    run_days: Mapped[int] = mapped_column(SmallInteger)
    last_day: Mapped[date | None]
    due_on: Mapped[date]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SyncJob(Base):
    __tablename__ = "sync_jobs"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NEW_UUID)
    user_id: Mapped[UUID]
    site: Mapped[str]
    status: Mapped[str]
    imported_count: Mapped[int] = mapped_column(server_default="0")
    skipped_count: Mapped[int] = mapped_column(server_default="0")
    error_code: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class BotGame(Base):
    __tablename__ = "bot_games"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NEW_UUID)
    user_id: Mapped[UUID]
    site: Mapped[str]
    time_class: Mapped[str]
    model: Mapped[str]
    your_color: Mapped[str]
    your_source: Mapped[str]
    your_rating: Mapped[int]
    goal_rating: Mapped[int]
    seed: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str]
    error_code: Mapped[str | None]
    moves: Mapped[str | None]
    result: Mapped[str | None]
    ending: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
