import os
import shutil
from dataclasses import dataclass

import chess
import chess.engine

STOCKFISH_PATH_ENV = "STOCKFISH_PATH"
DEFAULT_DEPTH = 12


class EngineNotFoundError(RuntimeError):
    pass


@dataclass(frozen=True)
class Evaluation:
    """Score from the point of view of the side to move."""

    best_move: str
    centipawns: int | None
    mate_in: int | None


def find_stockfish() -> str:
    command = os.environ.get(STOCKFISH_PATH_ENV) or "stockfish"
    path = shutil.which(command)
    if path is None:
        raise EngineNotFoundError(
            f"Stockfish not found at '{command}'. "
            f"Install it or set {STOCKFISH_PATH_ENV} to the binary's path."
        )
    return path


def evaluate(fen: str, depth: int = DEFAULT_DEPTH) -> Evaluation:
    try:
        board = chess.Board(fen)
    except ValueError as error:
        raise ValueError(f"Invalid FEN: {error}") from error
    if not board.is_valid():
        raise ValueError("The position is not a legal chess position")
    if board.is_game_over():
        raise ValueError("The game is already over in this position")

    with chess.engine.SimpleEngine.popen_uci(find_stockfish()) as engine:
        info = engine.analyse(board, chess.engine.Limit(depth=depth))

    score = info["score"].relative
    return Evaluation(
        best_move=info["pv"][0].uci(),
        centipawns=score.score(),
        mate_in=score.mate(),
    )
