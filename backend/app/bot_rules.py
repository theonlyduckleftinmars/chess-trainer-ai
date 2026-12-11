from collections.abc import Sequence
from typing import Literal, NamedTuple

import chess

BOT_GAME_HALF_MOVES = 300
BotResult = Literal["white", "black", "draw"]
Ending = Literal[
    "checkmate",
    "stalemate",
    "repetition",
    "fifty_moves",
    "insufficient_material",
    "move_cap",
]
ENDINGS: dict[chess.Termination, Ending] = {
    chess.Termination.CHECKMATE: "checkmate",
    chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "insufficient_material",
    chess.Termination.FIVEFOLD_REPETITION: "repetition",
    chess.Termination.SEVENTYFIVE_MOVES: "fifty_moves",
}


class Finished(NamedTuple):
    result: BotResult
    ending: Ending


def finished(board: chess.Board) -> Finished | None:
    """How the game ended, or None while it goes on. Only the endings that need no
    claim count: five occurrences of a position (`repetition`) and 75 moves without a
    capture or pawn move (`fifty_moves`), because a claimable threefold ends a game of
    two bots shuffling a knight within a few moves. A game of 300 half-moves that has
    not ended is a draw by the move cap.
    """
    outcome = board.outcome()
    if outcome is not None:
        winner: BotResult = "draw"
        if outcome.winner is not None:
            winner = "white" if outcome.winner == chess.WHITE else "black"
        return Finished(winner, ENDINGS[outcome.termination])
    if len(board.move_stack) >= BOT_GAME_HALF_MOVES:
        return Finished("draw", "move_cap")
    return None


def replay(moves: Sequence[str]) -> Finished:
    """The ending of a whole game played again from the start, so a stored game is
    always legal, never continues past its end and always has one.
    """
    board = chess.Board()
    for uci in moves:
        if finished(board) is not None:
            raise ValueError("A move comes after the end of the game")
        move = chess.Move.from_uci(uci)
        if not board.is_legal(move):
            raise ValueError("A move is not legal")
        board.push(move)
    ended = finished(board)
    if ended is None:
        raise ValueError("The game has not ended")
    return ended
