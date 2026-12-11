from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

import chess

from app import judging
from app.evals import EVALS
from app.explain import MistakeType, explain
from app.human_moves import TOP_MOVES, HumanPly
from app.human_view import HumanMove, group_for
from app.human_view import human_moves as human_moves_at

Phase = Literal["opening", "middlegame", "endgame"]
GoalTag = Literal["also", "rare", "unknown"]

PHASES: tuple[Phase, ...] = ("opening", "middlegame", "endgame")
PHASE_VERSION = 1
OPENING_HALF_MOVES = 20
ENDGAME_PIECES = 6
COMMON_PERCENT = 10


@dataclass(frozen=True)
class Spot:
    """Where a flagged move can be made a puzzle: the position before it, with the
    move before it on the board's stack, and the engine's best move there.
    """

    board: chess.Board
    best: chess.Move


@dataclass(frozen=True)
class Tagged:
    half_move: int
    severity: judging.Severity
    type: MistakeType
    phase: Phase
    goal: GoalTag
    spot: Spot | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class GameTags:
    your_moves: Mapping[Phase, int]
    flagged: tuple[Tagged, ...]


def phase_of(board: chess.Board, half_move: int) -> Phase:
    """The phase of the position before the move `half_move` (counted from 1): an
    endgame when six or fewer queens, rooks, bishops and knights are left, both sides
    counted, an opening up to half-move 20, and a middlegame after that.
    """
    pieces = chess.popcount(board.queens | board.rooks | board.bishops | board.knights)
    if pieces <= ENDGAME_PIECES:
        return "endgame"
    return "opening" if half_move <= OPENING_HALF_MOVES else "middlegame"


def goal_tag(shown: list[HumanMove] | None, uci: str) -> GoalTag:
    """What the stored top three of the goal's rating group prove about the move
    played. "also" when it is among them at 10% or more, "rare" when it is among them
    under 10% or when it is not and the least likely of three is under 10%, so no
    move outside them can be at 10%, and "unknown" for anything else.
    """
    if shown is None:
        return "unknown"
    for move in shown:
        if move.uci == uci:
            return "also" if move.pct >= COMMON_PERCENT else "rare"
    if len(shown) == TOP_MOVES and min(move.pct for move in shown) < COMMON_PERCENT:
        return "rare"
    return "unknown"


def _lines(raw: list[Any] | None) -> dict[int, Any]:
    return {} if raw is None else {line["ply"]: line for line in raw}


def tag_game(row: Any, goal_rating: int | None) -> GameTags:
    """The user's moves in each phase of one reviewed game, and the type, phase and
    goal tag of each move the judge flags at the cutoffs of the goal. The row has the
    game's site, color and moves and the review's evals and human moves.
    """
    positions = EVALS.validate_python(row.evals)
    moves = row.moves.split(" ")
    flags = {
        flag.half_move: flag
        for flag in judging.judge(
            positions,
            moves,
            row.user_color,
            judging.cutoffs_for(row.site, goal_rating),
        )
    }
    group = None if goal_rating is None else group_for(row.site, goal_rating)
    lines = _lines(row.human_moves) if group is not None else {}
    mine = chess.WHITE if row.user_color == "white" else chess.BLACK
    board = chess.Board()
    played: Counter[Phase] = Counter()
    found = []
    for half_move, uci in enumerate(moves, start=1):
        move = chess.Move.from_uci(uci)
        if board.turn == mine:
            phase = phase_of(board, half_move)
            played[phase] += 1
            flag = flags.get(half_move)
            if flag is not None:
                explained = explain(
                    board, move, positions[half_move - 1], positions[half_move]
                )
                best = positions[half_move - 1].best_move(board)
                line = lines.get(half_move)
                shown = human_moves_at(
                    board,
                    None if line is None else HumanPly.model_validate(line),
                    group,
                )
                found.append(
                    Tagged(
                        half_move,
                        flag.severity,
                        explained.type,
                        phase,
                        goal_tag(shown, uci),
                        None if best is None else Spot(board.copy(stack=1), best),
                    )
                )
        board.push(move)
    return GameTags({phase: played[phase] for phase in PHASES}, tuple(found))
