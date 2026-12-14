import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Column, Table, insert
from sqlalchemy.exc import DBAPIError

from app.db import Database
from app.models import (
    AccountRating,
    Analysis,
    Base,
    BoardVisionProgress,
    BotGame,
    ChessAccount,
    Explanation,
    Game,
    PuzzleProgress,
    RatingGoal,
    SyncJob,
)

TABLES = (
    "chess_accounts",
    "account_ratings",
    "rating_goals",
    "games",
    "analyses",
    "explanations",
    "puzzle_progress",
    "board_vision_progress",
    "sync_jobs",
    "bot_games",
)
SHARED_KEYS = frozenset({"account_ratings", "board_vision_progress"})
DELETABLE = frozenset(TABLES) - {
    "puzzle_progress",
    "account_ratings",
    "board_vision_progress",
}
GAME_KEYED = ("analyses", "explanations", "puzzle_progress")
UPDATABLE_COLUMNS = {
    "chess_accounts": frozenset({"last_synced_at", "auto_sync_until"}),
    "account_ratings": frozenset({"rating", "provisional", "updated_at"}),
    "rating_goals": frozenset({"current_rating", "goal_rating"}),
    "games": frozenset(
        {
            "analysis_status",
            "analysis_started_at",
            "analysis_error",
            "opening_eco",
            "opening_name",
            "book_exit_ply",
            "book_exit_by",
        }
    ),
    "analyses": frozenset[str](),
    "explanations": frozenset[str](),
    "puzzle_progress": frozenset({"step", "due_at", "last_result", "updated_at"}),
    "board_vision_progress": frozenset(
        {"state", "run", "run_days", "last_day", "due_on", "updated_at"}
    ),
    "sync_jobs": frozenset(
        {"status", "imported_count", "skipped_count", "error_code", "updated_at"}
    ),
    "bot_games": frozenset(
        {"status", "error_code", "moves", "result", "ending", "updated_at"}
    ),
}
INSERTABLE_COLUMNS = {"chess_accounts": frozenset({"user_id", "site", "username"})}
FIRST_SITE = "chesscom"
SECOND_SITE = "lichess"
SOME_MOVES = "e2e4 e7e5 g1f3"
SOME_DAY = datetime(2024, 1, 1, tzinfo=UTC)
SOME_DATE = date(2024, 1, 1)
FIRST_SQUARE = "e4"
SECOND_SQUARE = "d5"

INSUFFICIENT_PRIVILEGE = "42501"
QUERY_CANCELED = "57014"
FOREIGN_KEY_VIOLATION = "23503"
UNIQUE_VIOLATION = "23505"
CHECK_VIOLATION = "23514"


def table(name: str) -> Table:
    return Base.metadata.tables[name]


def key_column(name: str) -> Column[Any]:
    if name == "account_ratings":
        return table(name).c["site"]
    if name == "board_vision_progress":
        return table(name).c["item"]
    return table(name).c["game_id" if name in GAME_KEYED else "id"]


def pg_error(error: DBAPIError) -> dict[str, str]:
    fields = error.orig.args[0] if error.orig is not None else None
    assert isinstance(fields, dict), f"Not a database error: {error!r}"
    return fields


def valid_values(table: str, user_id: UUID, **overrides: Any) -> dict[str, Any]:
    token = uuid.uuid4().hex[:12]
    values: dict[str, dict[str, Any]] = {
        "chess_accounts": {"site": FIRST_SITE, "username": f"user_{token}"},
        "account_ratings": {
            "site": FIRST_SITE,
            "time_class": "blitz",
            "rating": 1500,
            "provisional": False,
        },
        "rating_goals": {
            "site": FIRST_SITE,
            "time_class": "blitz",
            "current_rating": 1000,
            "goal_rating": 1500,
        },
        "games": {
            "site": FIRST_SITE,
            "external_id": token,
            "played_at": SOME_DAY,
            "time_class": "blitz",
            "user_color": "white",
            "result": "win",
            "user_rating": 1000,
            "opponent_rating": 1100,
            "moves": SOME_MOVES,
        },
        "analyses": {
            "engine": "Stockfish 19",
            "node_limit": 250000,
            "evals": [{"cp": 20, "best": "e2e4"}],
            "human_moves": [],
        },
        "explanations": {
            "half_move": 3,
            "facts_sha256": "a" * 64,
            "text": "g4 let your opponent play Qh4, which is checkmate.",
            "provider": "fake",
            "model": "fake-1",
            "prompt_version": 1,
        },
        "puzzle_progress": {
            "half_move": 3,
            "step": 1,
            "due_at": SOME_DAY,
            "last_result": "clean",
        },
        "board_vision_progress": {
            "skill": "find",
            "side": "white",
            "item": FIRST_SQUARE,
            "state": "learning",
            "run": 1,
            "run_days": 1,
            "last_day": SOME_DATE,
            "due_on": SOME_DATE,
        },
        "sync_jobs": {"site": FIRST_SITE, "status": "done"},
        "bot_games": {
            "site": FIRST_SITE,
            "time_class": "blitz",
            "model": "blitz",
            "your_color": "white",
            "your_source": "rating",
            "your_rating": 1000,
            "goal_rating": 1500,
            "seed": 1,
            "status": "done",
            "moves": SOME_MOVES,
            "result": "draw",
            "ending": "move_cap",
        },
    }
    return {"user_id": user_id, **values[table], **overrides}


@dataclass(frozen=True)
class Seeded:
    user_id: UUID
    site: str
    account_id: UUID
    goal_id: UUID
    game_id: UUID
    spare_game_id: UUID
    sync_id: UUID
    bot_game_id: UUID
    square: str

    def ids(self) -> dict[str, UUID | str]:
        return {
            "chess_accounts": self.account_id,
            "account_ratings": self.site,
            "rating_goals": self.goal_id,
            "games": self.game_id,
            "analyses": self.game_id,
            "explanations": self.game_id,
            "puzzle_progress": self.game_id,
            "board_vision_progress": self.square,
            "sync_jobs": self.sync_id,
            "bot_games": self.bot_game_id,
        }


@dataclass(frozen=True)
class World:
    a: Seeded
    b: Seeded


def seed(database: Database, user_id: UUID, site: str = FIRST_SITE) -> Seeded:
    with database.transaction(user_id) as session:
        account_id = session.execute(
            insert(ChessAccount)
            .values(**valid_values("chess_accounts", user_id, site=site))
            .returning(ChessAccount.id)
        ).scalar_one()
        rating = AccountRating(**valid_values("account_ratings", user_id, site=site))
        goal = RatingGoal(**valid_values("rating_goals", user_id, site=site))
        game = Game(**valid_values("games", user_id, site=site))
        spare_game = Game(**valid_values("games", user_id, site=site))
        sync = SyncJob(**valid_values("sync_jobs", user_id, site=site))
        bot_game = BotGame(**valid_values("bot_games", user_id, site=site))
        session.add_all([rating, goal, game, spare_game, sync, bot_game])
        session.flush()
        analysis = Analysis(**valid_values("analyses", user_id, game_id=game.id))
        explanation = Explanation(
            **valid_values("explanations", user_id, game_id=game.id)
        )
        puzzle = PuzzleProgress(
            **valid_values("puzzle_progress", user_id, game_id=game.id)
        )
        square = FIRST_SQUARE if site == FIRST_SITE else SECOND_SQUARE
        vision = BoardVisionProgress(
            **valid_values("board_vision_progress", user_id, item=square)
        )
        session.add_all([analysis, explanation, puzzle, vision])
        session.flush()
        return Seeded(
            user_id,
            site,
            account_id,
            goal.id,
            game.id,
            spare_game.id,
            sync.id,
            bot_game.id,
            square,
        )
