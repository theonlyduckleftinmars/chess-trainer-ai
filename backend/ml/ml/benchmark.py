import json
from pathlib import Path
from typing import Any, NamedTuple

import chess

from app.history_encoding import read_move
from ml.rows import history_fields
from ml.settings import FIRST_HALF_MOVE
from ml.stockfish import ENGINE_NAME, NODE_LIMIT

MODEL_OF = {"bullet": "blitz", "blitz": "blitz"}


class BenchmarkError(Exception):
    pass


class Benchmark(NamedTuple):
    """The positions of the benchmark games from half-move 11 on, as rows like the
    test split's, with the model each game is read by and Stockfish's saved choice.
    """

    rows: dict[str, list[Any]]
    models: list[str]
    stockfish: list[str]
    games: int


def load(path: Path) -> Benchmark:
    rows: dict[str, list[Any]] = {
        key: []
        for key in (
            "fen",
            "move",
            "mover_rating",
            "opponent_rating",
            "history",
            "history_captures",
        )
    }
    models: list[str] = []
    stockfish: list[str] = []
    try:
        document = json.loads(path.read_text())
        made_by, nodes = document["engine"], document["node_limit"]
        games = document["games"]
        for game in games:
            moves = game["moves"].split()
            if len(game["evals"]) != len(moves) + 1:
                raise BenchmarkError("A benchmark game has no engine move per position")
            ratings = (game["white_rating"], game["black_rating"])
            board = chess.Board()
            played: list[tuple[str, bool]] = []
            for ply, text in enumerate(moves):
                move = board.parse_uci(text)
                uci, captured = read_move(board, move)
                if ply >= FIRST_HALF_MOVE - 1:
                    history, marks = history_fields(played)
                    rows["fen"].append(board.fen())
                    rows["move"].append(uci)
                    rows["history"].append(history)
                    rows["history_captures"].append(marks)
                    rows["mover_rating"].append(ratings[ply % 2])
                    rows["opponent_rating"].append(ratings[1 - ply % 2])
                    models.append(MODEL_OF.get(game["time_class"], "rapid"))
                    stockfish.append(game["evals"][ply]["best"])
                played.append((uci, captured))
                board.push(move)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise BenchmarkError("The benchmark file cannot be read") from error
    if (made_by, nodes) != (ENGINE_NAME, NODE_LIMIT):
        raise BenchmarkError(
            f"The benchmark file's engine moves were not made by {ENGINE_NAME} "
            f"at {NODE_LIMIT:,} nodes"
        )
    return Benchmark(rows, models, stockfish, len(games))
