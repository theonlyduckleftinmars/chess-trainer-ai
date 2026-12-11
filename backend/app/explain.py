from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Literal, NamedTuple

import chess

from app.evals import Position
from app.judging import white_score

GENERAL = "This move made your position worse."
VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}
PIECES = frozenset({chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN})
PAWNS = frozenset({chess.PAWN})
PAWN_DROP_LIMIT = 200

MistakeType = Literal[
    "stalemate",
    "missed_mate",
    "allowed_mate",
    "left_piece",
    "missed_piece",
    "left_pawn",
    "missed_pawn",
    "other",
]


class Explanation(NamedTuple):
    text: str
    type: MistakeType


@dataclass(frozen=True)
class _Capture:
    victim: int
    attacker: int
    square: int
    retaken: bool

    @property
    def free(self) -> bool:
        return not self.retaken or VALUES[self.attacker] < VALUES[self.victim]

    @property
    def net(self) -> int:
        cost = VALUES[self.attacker] if self.retaken else 0
        return VALUES[self.victim] - cost


@dataclass(frozen=True)
class _Move:
    board: chess.Board
    played: chess.Move
    best: chess.Move | None
    best_san: str | None
    before: Position
    after: Position
    after_board: chess.Board
    reply: chess.Move | None
    user: chess.Color

    def better(self, sentence: str) -> str:
        return (
            sentence
            if self.best_san is None
            else f"{sentence} Better was {self.best_san}."
        )

    @property
    def drop(self) -> int:
        white = self.user == chess.WHITE
        before = white_score(self.before, white_to_move=white)
        after = white_score(self.after, white_to_move=not white)
        return before - after if white else after - before

    @property
    def general(self) -> str:
        if self.reply is None:
            return self.better(GENERAL)
        reply = self.after_board.san(self.reply)
        text = f"{GENERAL} Your opponent's best reply is {reply}."
        if reply == self.best_san:
            return f"{text} Better was {reply} for you."
        return self.better(text)


def _gives_mate(board: chess.Board, move: chess.Move | None) -> bool:
    if move is None:
        return False
    ahead = board.copy(stack=False)
    ahead.push(move)
    return ahead.is_checkmate()


def _mate_for(position: Position, user: chess.Color) -> int | None:
    if position.mate is None:
        return None
    return position.mate if user == chess.WHITE else -position.mate


def _taken(board: chess.Board, move: chess.Move) -> int | None:
    if board.is_en_passant(move):
        return chess.PAWN
    return board.piece_type_at(move.to_square)


def _gain(board: chess.Board, move: chess.Move) -> int:
    taken = _taken(board, move)
    return VALUES[taken] if taken else 0


def _capture(board: chess.Board, move: chess.Move) -> _Capture | None:
    """A capture of a pawn, knight, bishop, rook or queen, and what it wins once the
    other side has answered it. A promotion is never described, and an en passant
    capture is not described either.
    """
    victim = board.piece_type_at(move.to_square)
    attacker = board.piece_type_at(move.from_square)
    if victim not in VALUES or attacker is None or move.promotion:
        return None
    ahead = board.copy(stack=False)
    ahead.push(move)
    retaken = any(
        ahead.is_capture(reply) and reply.to_square == move.to_square
        for reply in ahead.legal_moves
    )
    return _Capture(victim, attacker, move.to_square, retaken)


def _wins(capture: _Capture, m: _Move) -> bool:
    if capture.victim in PAWNS and m.drop >= PAWN_DROP_LIMIT:
        return False
    return capture.free and capture.net > _gain(m.board, m.played)


def _stalemate(m: _Move) -> str | None:
    if not m.after_board.is_stalemate():
        return None
    return m.better("This move is stalemate, so the game is a draw.")


def _missed_mate(m: _Move) -> str | None:
    moves = _mate_for(m.before, m.user)
    if moves is None or moves <= 0:
        return None
    if moves == 1:
        if not _gives_mate(m.board, m.best):
            return None
        return m.better("You could have given checkmate.")
    return m.better(f"You had a forced checkmate in {moves} moves.")


def _allowed_mate(m: _Move) -> str | None:
    mate = _mate_for(m.after, m.user)
    if mate is None or mate >= 0:
        return None
    if mate == -1:
        if not _gives_mate(m.after_board, m.reply):
            return None
        return m.better("This move lets your opponent give checkmate next move.")
    return m.better(f"This move lets your opponent force checkmate in {-mate} moves.")


def _still_taken(m: _Move, best: chess.Move, capture: _Capture) -> bool:
    """Whether, after the better move, the piece the reply takes can still be taken at
    least as profitably, counting what each of the two moves took itself. The piece is
    followed from where it stood before the move played to where the better move leaves
    it, so one that moved is not looked for where it was taken, and one the better
    move carries away is not looked for where it stood.
    """
    moved = capture.square == m.played.to_square
    home = m.played.from_square if moved else capture.square
    square = best.to_square if best.from_square == home else home
    loss = capture.net - _gain(m.board, m.played)
    kept = _gain(m.board, best)
    ahead = m.board.copy(stack=False)
    ahead.push(best)
    for reply in ahead.legal_moves:
        found = _capture(ahead, reply) if reply.to_square == square else None
        if found is not None and found.net - kept >= loss:
            return True
    return False


def _left(m: _Move, victims: frozenset[int]) -> str | None:
    capture = None if m.reply is None else _capture(m.after_board, m.reply)
    if capture is None or capture.victim not in victims or not _wins(capture, m):
        return None
    new_piece = m.played.promotion and capture.square == m.played.to_square
    if m.best is None or new_piece or _still_taken(m, m.best, capture):
        return None
    piece = chess.piece_name(capture.victim)
    where = f"your {piece} on {chess.square_name(capture.square)}"
    if not capture.retaken:
        won = _taken(m.board, m.played)
        if won is not None and capture.square == m.played.to_square:
            lead = f"This move takes a {chess.piece_name(won)}, but leaves {where}"
            return m.better(f"{lead} to be taken for free.")
        return m.better(f"This move leaves {where} to be taken for free.")
    taker = chess.piece_name(capture.attacker)
    return m.better(f"This move leaves {where} to be taken by a {taker}.")


def _took_back(board: chess.Board, capture: _Capture) -> bool:
    if not board.move_stack:
        return False
    earlier = board.copy(stack=1)
    last = earlier.pop()
    lost = _taken(earlier, last)
    return (
        last.to_square == capture.square
        and lost is not None
        and VALUES[capture.victim] <= VALUES[lost]
    )


def _missed(m: _Move, victims: frozenset[int]) -> str | None:
    capture = None if m.best is None else _capture(m.board, m.best)
    if capture is None or capture.victim not in victims or not _wins(capture, m):
        return None
    where = chess.square_name(capture.square)
    if _took_back(m.board, capture):
        return m.better(f"You could have taken back on {where}.")
    victim = chess.piece_name(capture.victim)
    if not capture.retaken:
        return m.better(f"You missed a chance to win a free {victim} on {where}.")
    taker = chess.piece_name(capture.attacker)
    return m.better(f"You missed a chance to win a {victim} for a {taker}.")


TEMPLATES: tuple[tuple[MistakeType, Callable[[_Move], str | None]], ...] = (
    ("stalemate", _stalemate),
    ("missed_mate", _missed_mate),
    ("allowed_mate", _allowed_mate),
    ("left_piece", partial(_left, victims=PIECES)),
    ("missed_piece", partial(_missed, victims=PIECES)),
    ("left_pawn", partial(_left, victims=PAWNS)),
    ("missed_pawn", partial(_missed, victims=PAWNS)),
)


def explain(
    board: chess.Board, played: chess.Move, before: Position, after: Position
) -> Explanation:
    """Why the move played, from `board`, cost winning chances, and which kind of
    mistake it was. `before` and `after` are what the engine said about the position
    before and after the move. The first template whose situation is there and checks
    out on the board decides, and if none does the answer is the general message, of
    type "other". Every move named is legal. Taking back what the opponent's last move
    took is said as taking back, not as winning a piece, which needs the moves before
    `board` to be on it.
    """
    best = before.best_move(board)
    after_board = board.copy(stack=False)
    after_board.push(played)
    moment = _Move(
        board=board,
        played=played,
        best=best,
        best_san=None if best is None else board.san(best),
        before=before,
        after=after,
        after_board=after_board,
        reply=after.best_move(after_board),
        user=board.turn,
    )
    for kind, template in TEMPLATES:
        text = template(moment)
        if text is not None:
            return Explanation(text, kind)
    return Explanation(moment.general, "other")
