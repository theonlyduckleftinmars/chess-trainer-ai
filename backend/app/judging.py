from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from app.vocab import Color, Site

if TYPE_CHECKING:
    from app.evals import Position

Severity = Literal["inaccuracy", "mistake", "blunder"]

SCORE_CAP = 1000
SLOPE = 0.00368208


@dataclass(frozen=True)
class Cutoffs:
    inaccuracy: float | None
    mistake: float
    blunder: float


LOW = Cutoffs(None, 15, 25)
MIDDLE = Cutoffs(None, 10, 20)
HIGH = Cutoffs(5, 10, 15)
# The goal rating where the middle row starts, then the one where the high row starts
GOAL_BANDS: dict[Site, tuple[int, int]] = {
    "chesscom": (1000, 1600),
    "lichess": (1400, 1800),
}


MAIA_BUCKETS = 11
MAIA_FIRST_BUCKET_FROM = 1000
MAIA_BUCKET_WIDTH = 100


@dataclass(frozen=True)
class Flag:
    half_move: int
    severity: Severity
    chance_before: float
    chance_after: float


def capped(centipawns: int) -> int:
    return max(-SCORE_CAP, min(SCORE_CAP, centipawns))


def win_chance(centipawns: int) -> float:
    return 50 + 50 * (2 / (1 + math.exp(-SLOPE * capped(centipawns))) - 1)


def white_score(position: Position, white_to_move: bool) -> int:
    """The position in centipawns from White's side, capped. A draw is 0, and a mate
    or a checkmate counts as the cap for the side that gives it.
    """
    if position.end == "draw":
        return 0
    if position.end == "checkmate":
        return -SCORE_CAP if white_to_move else SCORE_CAP
    if position.mate is not None:
        return SCORE_CAP if position.mate > 0 else -SCORE_CAP
    return capped(position.cp or 0)


def _white_chance(position: Position, white_to_move: bool) -> float:
    return win_chance(white_score(position, white_to_move))


def chances(evals: Sequence[Position], color: Color) -> list[float]:
    """The player's chance of winning in every position, starting position first."""
    whites = [
        _white_chance(position, white_to_move=index % 2 == 0)
        for index, position in enumerate(evals)
    ]
    return whites if color == "white" else [100 - chance for chance in whites]


def lichess_rating(site: Site, rating: int) -> int:
    """The rating on the Lichess scale, which Maia-2 was trained on. The conversion
    maps the chess.com band edges in GOAL_BANDS onto the Lichess ones.
    """
    return rating if site == "lichess" else round(1400 + (rating - 1000) * 2 / 3)


def bucket(rating: int) -> int:
    """Maia-2's rating group for a Lichess rating, from 0 (under 1100) to 10."""
    return min(
        MAIA_BUCKETS - 1,
        max(0, (rating - MAIA_FIRST_BUCKET_FROM) // MAIA_BUCKET_WIDTH),
    )


def cutoffs_for(site: Site, goal_rating: int | None) -> Cutoffs:
    if goal_rating is None:
        return MIDDLE
    middle_from, high_from = GOAL_BANDS[site]
    if goal_rating < middle_from:
        return LOW
    return MIDDLE if goal_rating < high_from else HIGH


def severity(drop: float, cutoffs: Cutoffs) -> Severity | None:
    if drop >= cutoffs.blunder:
        return "blunder"
    if drop >= cutoffs.mistake:
        return "mistake"
    if cutoffs.inaccuracy is not None and drop >= cutoffs.inaccuracy:
        return "inaccuracy"
    return None


def judge(
    evals: Sequence[Position], moves: Sequence[str], color: Color, cutoffs: Cutoffs
) -> list[Flag]:
    """The player's moves that cost enough winning chance, never the engine's own best
    move. `half_move` counts from 1, so the move leads from position `half_move - 1`
    to position `half_move`.
    """
    chance = chances(evals, color)
    flags = []
    for before in range(0 if color == "white" else 1, len(chance) - 1, 2):
        found = severity(chance[before] - chance[before + 1], cutoffs)
        if found is None or evals[before].best == moves[before]:
            continue
        flags.append(Flag(before + 1, found, chance[before], chance[before + 1]))
    return flags
