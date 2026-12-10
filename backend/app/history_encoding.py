import chess

HISTORY_MOVES = 8


def read_move(board: chess.Board, move: chess.Move) -> tuple[str, bool]:
    """A move's UCI text and whether it captures, en passant included. Read it on the
    board the move is about to be played on: after the push the answer is lost.
    """
    return move.uci(), board.is_capture(move)
