from dataclasses import dataclass
from typing import Literal

import chess

from app import judging
from app.evals import Position
from app.vocab import Color

Verdict = Literal["solved", "game_move", "not_good", "revealed", "not_checked"]
NotChecked = Literal["busy", "engine_failed"]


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


def after_guess(setup: Setup, guess: chess.Move) -> chess.Board:
    """The position after a guess, with the whole game before it, as the engine needs
    it to see repetitions the way the stored scores did.
    """
    ahead = setup.board.copy()
    ahead.push(guess)
    return ahead


def _ending(ahead: chess.Board) -> Position | None:
    if ahead.is_checkmate():
        return Position(end="checkmate")
    if ahead.is_stalemate() or ahead.is_insufficient_material():
        return Position(end="draw")
    return None


def _san(ahead: chess.Board, found: Position) -> str | None:
    reply = found.best_move(ahead)
    return None if reply is None else ahead.san(reply)


def judged(setup: Setup, ahead: chess.Board, found: Position) -> Decision:
    """Scores a guess from what the engine said about the position after it. The
    score is read from the side to move after the guess, not from a list index that
    `judging.chances` would use. Solved is the judge's own test at its strictest
    cutoffs, so a drop of exactly 5 points is not solved.
    """
    white = judging.win_chance(
        judging.white_score(found, white_to_move=ahead.turn == chess.WHITE)
    )
    after = white if setup.color == "white" else 100 - white
    drop = setup.flag.chance_before - after
    solved = judging.severity(drop, judging.HIGH) is None
    return Decision("solved" if solved else "not_good", after, _san(ahead, found))


def decide(setup: Setup, guess: chess.Move) -> Decision | None:
    """Decides a legal guess from stored data alone: the engine's move solves the
    puzzle, the game's move does not, and a move that ends the game is scored from
    the board. Any other guess is None, and needs a search.
    """
    if guess == setup.best:
        return Decision("solved", setup.flag.chance_before, None)
    ahead = after_guess(setup, guess)
    if guess == setup.played:
        return Decision("game_move", setup.flag.chance_after, _san(ahead, setup.after))
    ending = _ending(ahead)
    return None if ending is None else judged(setup, ahead, ending)
