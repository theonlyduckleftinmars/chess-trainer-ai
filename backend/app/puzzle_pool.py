from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, NamedTuple
from uuid import UUID

from app.explain import MistakeType
from app.weakness_tags import GameTags, Phase, Spot, Tagged

PUZZLE_DAYS = (1, 3, 7, 14, 30)
LAST_STEP = len(PUZZLE_DAYS) - 1
SEVERITY_ORDER = {"blunder": 0, "mistake": 1, "inaccuracy": 2}

Outcome = Literal["clean", "helped", "missed"]
Key = tuple[UUID, int]


@dataclass(frozen=True)
class Progress:
    step: int
    due_at: datetime


class Entry(NamedTuple):
    row: Any
    tag: Tagged
    spot: Spot


@dataclass(frozen=True)
class Line:
    due: list[Entry]
    new: list[Entry]
    next_due_at: datetime | None


def schedule(step: int | None, outcome: Outcome) -> tuple[int, int]:
    """The step after a finished try and the days until the puzzle comes back, which
    are the days of the new step. A puzzle never tried is at step 0.
    """
    current = step or 0
    if outcome == "clean":
        new = min(current + 1, LAST_STEP)
    elif outcome == "helped":
        new = current
    else:
        new = 0
    return new, PUZZLE_DAYS[new]


def line_up(
    taken: Sequence[tuple[Any, GameTags]],
    progress: Mapping[Key, Progress],
    kind: MistakeType | None,
    phase: Phase | None,
    now: datetime,
) -> Line:
    """The puzzles that can be served, from games that come newest first: those tried
    before and due, the earliest due first, then those never tried, blunders first,
    then mistakes, then inaccuracies, the newest game first and the earlier move first.
    A puzzle tried before and not yet due waits, and one with no usable best move is
    never counted.
    """
    due: list[Entry] = []
    new: list[Entry] = []
    waiting: list[datetime] = []
    for row, game in taken:
        for tag in game.flagged:
            if tag.spot is None:
                continue
            if kind is not None and tag.type != kind:
                continue
            if phase is not None and tag.phase != phase:
                continue
            seen = progress.get((row.id, tag.half_move))
            if seen is None:
                new.append(Entry(row, tag, tag.spot))
            elif seen.due_at <= now:
                due.append(Entry(row, tag, tag.spot))
            else:
                waiting.append(seen.due_at)
    due.sort(key=lambda found: progress[(found.row.id, found.tag.half_move)].due_at)
    new.sort(key=lambda found: SEVERITY_ORDER[found.tag.severity])
    return Line(due, new, min(waiting, default=None))
