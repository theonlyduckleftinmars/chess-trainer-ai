import random
from typing import Any

import chess

from app.limits import MAX_HALF_MOVES

WHITE_AHEAD = 150
EVEN = 0
LINE_PERCENTS = (40, 20, 9)
GROUPS = 11
FIRST_LINE = 11  # the first odd half-move after the tenth


def played_game(
    half_moves: int, seed: int
) -> tuple[list[chess.Move], list[chess.Board]]:
    """The moves of a legal game of `half_moves` moves that never ends early, and the
    position before each of them and after the last. It prefers moves that take
    nothing, so most pieces stay on the board, which is the slow case for the judge
    and the explanations.
    """
    rng = random.Random(seed)  # noqa: S311 - test data
    board = chess.Board()
    moves: list[chess.Move] = []
    positions = [board.copy(stack=False)]
    while len(moves) < half_moves:
        legal = list(board.legal_moves)
        quiet = [move for move in legal if not board.is_capture(move)]
        choices = quiet or legal
        rng.shuffle(choices)
        for move in choices:
            board.push(move)
            if not (board.is_checkmate() or board.is_stalemate()):
                moves.append(move)
                break
            board.pop()
        positions.append(board.copy(stack=False))
    return moves, positions


def worst_game(
    half_moves: int = MAX_HALF_MOVES, seed: int = 1, color: str = "white"
) -> dict[str, Any]:
    """A game in which the judge flags every move of both players but a forced one,
    with a line of Maia-2's moves for each of the user's moves after the tenth, as the
    review query returns it. The score is 150 centipawns for White before every White
    move and 0 after it.
    """
    moves, positions = played_game(half_moves, seed)
    played = [move.uci() for move in moves]
    evals = []
    for number, board in enumerate(positions):
        legal = [move.uci() for move in board.legal_moves]
        move = played[number] if number < len(played) else None
        best = next((uci for uci in legal if uci != move), legal[0])
        evals.append({"cp": WHITE_AHEAD if number % 2 == 0 else EVEN, "best": best})
    lines = []
    first = FIRST_LINE if color == "white" else FIRST_LINE + 1
    for ply in range(first, half_moves + 1, 2):
        legal = sorted(move.uci() for move in positions[ply - 1].legal_moves)
        picks = [[uci, pct] for uci, pct in zip(legal, LINE_PERCENTS, strict=False)]
        lines.append({"ply": ply, "buckets": [picks] * GROUPS})
    return {"moves": " ".join(played), "evals": evals, "human_moves": lines}
