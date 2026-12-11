import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, get_args

import chess

from app import judging
from app.vocab import Color, Site, TimeClass

Family = Literal["blitz", "rapid"]
FAMILIES: tuple[Family, ...] = ("blitz", "rapid")
MAX_EXPORT_BYTES = 200_000_000
MAX_HALF_MOVES = 600
UNTRAINED_HALF_MOVES = 10
FIRST_TRAINED = UNTRAINED_HALF_MOVES + 1


@dataclass(frozen=True)
class Game:
    key: str
    played_at: datetime
    family: Family
    color: Color
    self_bucket: int
    oppo_bucket: int
    moves: tuple[str, ...]

    def user_half_moves(self, first: int) -> list[int]:
        """Half-move numbers (from 1) of the user's own moves, `first` and later."""
        mine = 1 if self.color == "white" else 0
        return [
            number for number in range(first, len(self.moves) + 1) if number % 2 == mine
        ]


@dataclass(frozen=True)
class Loaded:
    games: tuple[Game, ...]
    unusable: int


def family_of(time_class: TimeClass) -> Family:
    return "blitz" if time_class in ("bullet", "blitz") else "rapid"


def _legal_moves(text: object) -> tuple[str, ...]:
    if not isinstance(text, str):
        raise ValueError("moves are not text")
    tokens = text.split(" ")
    if len(tokens) > MAX_HALF_MOVES:
        raise ValueError("too many moves")
    board = chess.Board()
    for token in tokens:
        move = board.parse_uci(token)
        if not move or move.uci() != token:
            raise ValueError("not a move")
        board.push(move)
    return tuple(tokens)


def _bucket(site: Site, rating: object) -> int:
    if type(rating) is not int:
        raise ValueError("a rating is not a whole number")
    return judging.bucket(judging.lichess_rating(site, rating))


def _parse(row: dict[str, Any]) -> Game:
    site, time_class, color = row["site"], row["time_class"], row["user_color"]
    external_id, played_at = row["external_id"], row["played_at"]
    if (
        site not in get_args(Site)
        or time_class not in get_args(TimeClass)
        or color not in get_args(Color)
        or not isinstance(external_id, str)
        or not external_id
    ):
        raise ValueError("a field is not one of the known values")
    when = datetime.fromisoformat(played_at)
    if when.tzinfo is None:
        raise ValueError("a date has no time zone")
    return Game(
        f"{site}:{external_id}",
        when,
        family_of(time_class),
        color,
        _bucket(site, row["user_rating"]),
        _bucket(site, row["opponent_rating"]),
        _legal_moves(row["moves"]),
    )


def parse_game(row: object) -> Game | None:
    """The game as the shadow bot reads it, or None when the row is not a complete,
    legal game. Nothing from a rejected row is used.
    """
    if not isinstance(row, dict):
        return None
    try:
        return _parse(row)
    except (KeyError, TypeError, ValueError):
        return None


def load_games(path: Path) -> Loaded:
    """The games of the owner's export with at least one user move from half-move 11,
    the only ones a result can rest on. `unusable` counts every other row.
    """
    try:
        if path.stat().st_size > MAX_EXPORT_BYTES:
            raise SystemExit(f"{path} is over {MAX_EXPORT_BYTES} bytes: not read")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"{path} is not a readable JSON file: {error}") from error
    rows = data.get("games") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise SystemExit(f"{path} has no list of games: use the file from Settings")
    parsed = (parse_game(row) for row in rows)
    games = tuple(
        g for g in parsed if g is not None and g.user_half_moves(FIRST_TRAINED)
    )
    return Loaded(games, len(rows) - len(games))
