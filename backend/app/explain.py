from dataclasses import dataclass

import chess

from app.evals import Position

GENERAL = "This move made your position worse."
VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}
PIECES = frozenset({chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN})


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
    def general(self) -> str:
        if self.reply is None:
            return self.better(GENERAL)
        reply = self.after_board.san(self.reply)
        text = f"{GENERAL} Your opponent's best reply is {reply}."
        if reply == self.best_san:
            return f"{text} Better was {reply} for you."
        return self.better(text)


def _legal(board: chess.Board, uci: str | None) -> chess.Move | None:
    if uci is None:
        return None
    move = chess.Move.from_uci(uci)
    return move if board.is_legal(move) else None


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
    """A capture of a knight, bishop, rook or queen, and what it wins once the other
    side has answered it. A promotion is never described, and an en passant capture
    only ever takes a pawn.
    """
    victim = board.piece_type_at(move.to_square)
    attacker = board.piece_type_at(move.from_square)
    if victim not in PIECES or attacker is None or move.promotion:
        return None
    ahead = board.copy(stack=False)
    ahead.push(move)
    retaken = any(
        ahead.is_capture(reply) and reply.to_square == move.to_square
        for reply in ahead.legal_moves
    )
    return _Capture(victim, attacker, move.to_square, retaken)


def _missed_mate(m: _Move) -> str | None:
    moves = _mate_for(m.before, m.user)
    if moves is None or moves <= 0:
        return None
    if moves == 1:
        if not _gives_mate(m.board, m.best):
            return m.general
        return m.better("You could have given checkmate.")
    return m.better(f"You had a forced checkmate in {moves} moves.")


def _allowed_mate(m: _Move) -> str | None:
    mate = _mate_for(m.after, m.user)
    if mate is None or mate >= 0:
        return None
    if mate == -1:
        if not _gives_mate(m.after_board, m.reply):
            return m.general
        return m.better("This move lets your opponent give checkmate next move.")
    return m.better(f"This move lets your opponent force checkmate in {-mate} moves.")


def _left_piece(m: _Move) -> str | None:
    capture = None if m.reply is None else _capture(m.after_board, m.reply)
    if capture is None:
        return None
    if not capture.free or capture.net <= _gain(m.board, m.played):
        return m.general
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


def _missed_piece(m: _Move) -> str | None:
    capture = None if m.best is None else _capture(m.board, m.best)
    if capture is None:
        return None
    if not capture.free or capture.net <= _gain(m.board, m.played):
        return m.general
    victim = chess.piece_name(capture.victim)
    if not capture.retaken:
        where = chess.square_name(capture.square)
        return m.better(f"You missed a chance to win a free {victim} on {where}.")
    taker = chess.piece_name(capture.attacker)
    return m.better(f"You missed a chance to win a {victim} for a {taker}.")


TEMPLATES = (_missed_mate, _allowed_mate, _left_piece, _missed_piece)


def explain(
    board: chess.Board, played: chess.Move, before: Position, after: Position
) -> str:
    """Why the move played, from `board`, cost winning chances. `before` and `after`
    are what the engine said about the position before and after the move. The first
    template whose situation is there decides, and if what it claims does not check
    out on the board, the answer is the general message. Every move named is legal.
    """
    best = _legal(board, before.best)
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
        reply=_legal(after_board, after.best),
        user=board.turn,
    )
    for template in TEMPLATES:
        text = template(moment)
        if text is not None:
            return text
    return moment.general
