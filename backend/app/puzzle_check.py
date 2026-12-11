from dataclasses import dataclass
from typing import Literal

import chess

from app import judging
from app.evals import Position
from app.vocab import Color

Verdict = Literal["solved", "game_move", "not_good", "revealed", "not_checked"]
NotChecked = Literal["no_engine"]


@dataclass(frozen=True)
class Setup:
    """A puzzle's position, replayed from the game: `board` is the position before
    the move with its move stack, and `before` and `after` are what the engine said
    about the position before and after the move played.
    """

    board: chess.Board
    color: Color
    flag: judging.Flag
    best: chess.Move
    played: chess.Move
    before: Position
    after: Position


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    chance_after: float | None
    reply: str | None
    reason: NotChecked | None = None


def _ending(board: chess.Board, guess: chess.Move, color: Color) -> float | None:
    """The user's chance of winning after a guess that ends the game by checkmate,
    stalemate or insufficient material, or None when the game goes on. The ending is
    scored from the side to move after the guess, not from the list index that
    `judging.chances` would use.
    """
    ahead = board.copy(stack=False)
    ahead.push(guess)
    if ahead.is_checkmate():
        ending = Position(end="checkmate")
    elif ahead.is_stalemate() or ahead.is_insufficient_material():
        ending = Position(end="draw")
    else:
        return None
    white = judging.win_chance(
        judging.white_score(ending, white_to_move=ahead.turn == chess.WHITE)
    )
    return white if color == "white" else 100 - white


def _reply(setup: Setup) -> str | None:
    ahead = setup.board.copy(stack=False)
    ahead.push(setup.played)
    reply = setup.after.best_move(ahead)
    return None if reply is None else ahead.san(reply)


def decide(setup: Setup, guess: chess.Move) -> Decision:
    """Decides a legal guess from stored data alone: the engine's move solves the
    puzzle, the game's move does not, and a move that ends the game is scored from
    the board. Solved is the judge's own test at its strictest cutoffs, so a drop of
    exactly 5 points is not solved. Any other guess needs a search.
    """
    if guess == setup.best:
        return Decision("solved", setup.flag.chance_before, None)
    if guess == setup.played:
        return Decision("game_move", setup.flag.chance_after, _reply(setup))
    after = _ending(setup.board, guess, setup.color)
    if after is None:
        return Decision("not_checked", None, None, "no_engine")
    drop = setup.flag.chance_before - after
    solved = judging.severity(drop, judging.HIGH) is None
    return Decision("solved" if solved else "not_good", after, None)
