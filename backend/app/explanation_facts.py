import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import chess

from app.evals import Position
from app.explain import VALUES
from app.human_view import HumanMove
from app.judging import Flag, Severity
from app.vocab import Color

MistakeType = Literal[
    "missed_mate",
    "allowed_mate",
    "left_piece",
    "missed_piece",
    "left_pawn",
    "missed_pawn",
    "stalemate",
    "other",
]

MAX_LOOSE = 4
SQUARE_NAME = re.compile(r"\b[a-h][1-8]\b")


@dataclass(frozen=True)
class GoalMove:
    san: str
    pct: int


@dataclass(frozen=True)
class Piece:
    color: Color
    kind: str


@dataclass(frozen=True)
class NamedSquare:
    """A square the fact sheet names, and the piece on it before and after the move
    played. The check reads the board from here, so it never needs a position.
    """

    name: str
    before: Piece | None
    after: Piece | None


@dataclass(frozen=True)
class Loose:
    kind: str
    square: str


@dataclass(frozen=True)
class BoardFacts:
    """What python-chess says about the board. `your_loose` holds your pieces that are
    attacked and not defended after the move played, and `their_loose` the opponent's
    after the better move. A check is the `+` or `#` on a move.
    """

    took: str | None
    your_loose: tuple[Loose, ...]
    their_loose: tuple[Loose, ...]


@dataclass(frozen=True)
class ExplanationFacts:
    """Everything an explanation may say, built from stored rows and the board, never
    from a request. No FEN, move number, name, ID, rating, date or typed text is in
    it. `squares` is for the check and is not sent.
    """

    side: Color
    played: str
    best: str | None
    reply: str | None
    chance_before: int
    chance_after: int
    severity: Severity
    type: MistakeType
    fact: str
    board_facts: BoardFacts
    goal_moves: tuple[GoalMove, ...]
    squares: tuple[NamedSquare, ...]

    @property
    def allowed_moves(self) -> tuple[str, ...]:
        moves = (self.played, self.best, self.reply, *(m.san for m in self.goal_moves))
        return tuple(dict.fromkeys(move for move in moves if move is not None))


def _piece_at(board: chess.Board, name: str) -> Piece | None:
    piece = board.piece_at(chess.parse_square(name))
    if piece is None:
        return None
    return Piece(
        "white" if piece.color else "black", chess.piece_name(piece.piece_type)
    )


def _took(board: chess.Board, move: chess.Move) -> str | None:
    if board.is_en_passant(move):
        return chess.piece_name(chess.PAWN)
    kind = board.piece_type_at(move.to_square)
    return None if kind is None else chess.piece_name(kind)


def _loose(board: chess.Board, color: chess.Color) -> tuple[Loose, ...]:
    found = sorted(
        (-VALUES[piece.piece_type], square, piece.piece_type)
        for square, piece in board.piece_map().items()
        if piece.color == color
        and piece.piece_type != chess.KING
        and board.is_attacked_by(not color, square)
        and not board.is_attacked_by(color, square)
    )
    return tuple(
        Loose(chess.piece_name(kind), chess.square_name(square))
        for _, square, kind in found[:MAX_LOOSE]
    )


def build_facts(
    board: chess.Board,
    played: chess.Move,
    before: Position,
    after: Position,
    flag: Flag,
    kind: MistakeType,
    fact: str,
    goal_moves: Sequence[HumanMove] | None,
) -> ExplanationFacts:
    """The fact sheet for one flagged move. `board` is the position before the move,
    `kind` and `fact` are the type and the template sentence that explain it, and
    `goal_moves` are Maia-2's moves at the goal's group, as `human_moves` gives them.
    Only their moves and percents are read, and each is written in SAN from `board`.
    """
    user = board.turn
    best = before.best_move(board)
    ahead = board.copy(stack=False)
    ahead.push(played)
    reply = after.best_move(ahead)
    goal = [(board.parse_uci(pick.uci), pick.pct) for pick in goal_moves or ()]
    after_best = board.copy(stack=False)
    if best is not None:
        after_best.push(best)
    board_facts = BoardFacts(
        took=_took(board, played),
        your_loose=_loose(ahead, user),
        their_loose=() if best is None else _loose(after_best, not user),
    )
    moves = [m for m in (played, best, reply, *(m for m, _ in goal)) if m is not None]
    names = {chess.square_name(s) for m in moves for s in (m.from_square, m.to_square)}
    names |= set(SQUARE_NAME.findall(fact))
    names |= {p.square for p in (*board_facts.your_loose, *board_facts.their_loose)}
    return ExplanationFacts(
        side="white" if user else "black",
        played=board.san(played),
        best=None if best is None else board.san(best),
        reply=None if reply is None else ahead.san(reply),
        chance_before=round(flag.chance_before),
        chance_after=round(flag.chance_after),
        severity=flag.severity,
        type=kind,
        fact=fact,
        board_facts=board_facts,
        goal_moves=tuple(GoalMove(board.san(move), pct) for move, pct in goal),
        squares=tuple(
            NamedSquare(name, _piece_at(board, name), _piece_at(ahead, name))
            for name in sorted(names)
        ),
    )
