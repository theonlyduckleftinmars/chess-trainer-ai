import io
from dataclasses import dataclass
from datetime import UTC, datetime

import chess
import chess.pgn

from app.limits import MAX_HALF_MOVES, MAX_PGN_CHARS, MAX_RATING, MIN_RATING
from app.vocab import Color, GameResult, TimeClass

FINISHED = frozenset({"1-0", "0-1", "1/2-1/2"})
LINE_ENDINGS = str.maketrans("", "", "\t\r\n")


@dataclass(frozen=True)
class ImportedGame:
    external_id: str
    played_at: datetime
    time_class: TimeClass
    user_color: Color
    result: GameResult
    user_rating: int
    opponent_rating: int
    moves: str


class _Refused(Exception):
    pass


class _Mainline(chess.pgn.GameBuilder[chess.pgn.Game]):
    def __init__(self) -> None:
        super().__init__()
        self._half_moves = 0

    def begin_variation(self) -> chess.pgn.SkipType:  # type: ignore[override]
        return chess.pgn.SKIP

    def end_variation(self) -> None:
        pass

    def visit_comment(self, comment: str | list[str]) -> None:
        pass

    def visit_nag(self, nag: int) -> None:
        pass

    def visit_move(self, board: chess.Board, move: chess.Move) -> None:
        self._half_moves += 1
        if not move or self._half_moves > MAX_HALF_MOVES:
            raise _Refused
        super().visit_move(board, move)

    def handle_error(self, error: Exception) -> None:
        raise _Refused from error


def _plain_text(text: object) -> str | None:
    # str.isspace() is true for characters that python-chess takes as a blank line,
    # so anything but printable text and ordinary line endings is refused
    if not isinstance(text, str) or len(text) > MAX_PGN_CHARS:
        return None
    return text if text.translate(LINE_ENDINGS).isprintable() else None


def standard_game(pgn: object) -> chess.pgn.Game | None:
    text = _plain_text(pgn)
    if text is None:
        return None
    try:
        game = chess.pgn.read_game(io.StringIO(text), Visitor=_Mainline)
    except _Refused:
        return None
    if (
        game is None
        or "FEN" in game.headers
        or game.next() is None
        or game.headers["Result"] not in FINISHED
    ):
        return None
    board = game.board()
    return game if board.uci_variant == "chess" and not board.chess960 else None


def uci_moves(game: chess.pgn.Game) -> str:
    return " ".join(move.uci() for move in game.mainline_moves())


def uci_from_san(moves: object) -> str | None:
    text = _plain_text(moves)
    if text is None or text.count(" ") >= MAX_HALF_MOVES:
        return None
    board = chess.Board()
    played: list[str] = []
    for san in text.split(" "):
        try:
            move = board.parse_san(san)
        except ValueError:
            return None
        if not move:
            return None
        played.append(move.uci())
        board.push(move)
    return " ".join(played)


def rating(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if MIN_RATING <= value <= MAX_RATING else None


def result_for(color: Color, winner: Color | None) -> GameResult:
    if winner is None:
        return "draw"
    return "win" if winner == color else "loss"


def timestamp(value: object, per_second: int = 1) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / per_second, UTC)
    except (OverflowError, OSError, ValueError):
        return None
