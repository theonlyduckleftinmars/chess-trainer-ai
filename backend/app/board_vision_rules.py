from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, NamedTuple

Skill = Literal["find", "name", "move"]
Side = Literal["white", "black"]
State = Literal["learning", "known", "mastered"]

QUICK_MS = 3000
RUN_CAP = 3
DAYS_CAP = 3
DAYS_TO_MASTER = 2
KNOWN_DUE_DAYS = 1
MASTERED_DUE_DAYS = 21
CHECK_EVERY_DAYS = 21

SQUARES = tuple(f"{file}{rank}" for file in "abcdefgh" for rank in "12345678")
KINDS = ("pawn", "piece", "capture", "castle", "check")
STAGES: tuple[tuple[Skill, Side], ...] = (
    ("find", "white"),
    ("name", "white"),
    ("find", "black"),
    ("name", "black"),
    ("move", "white"),
)
ITEMS: dict[str, tuple[str, ...]] = {
    "find": SQUARES,
    "name": SQUARES,
    "move": KINDS,
}
TOTAL_ITEMS = sum(len(ITEMS[skill]) for skill, _ in STAGES)


class Key(NamedTuple):
    skill: Skill
    side: Side
    item: str


class Answer(NamedTuple):
    skill: Skill
    side: Side
    item: str
    right: bool
    ms: int


@dataclass(frozen=True)
class Progress:
    state: State
    run: int
    run_days: int
    last_day: date | None
    due_on: date


class StageLocked(Exception):
    pass


def valid_item(skill: str, side: str, item: str) -> bool:
    if skill == "move" and side != "white":
        return False
    return item in ITEMS[skill]


def next_progress(
    prior: Progress | None, right: bool, ms: int, played_on: date
) -> Progress:
    if not right:
        return Progress("learning", 0, 0, None, played_on)
    if ms > QUICK_MS:
        return prior or Progress("learning", 0, 0, None, played_on)
    before = prior or Progress("learning", 0, 0, None, played_on)
    new_day = before.last_day is None or played_on > before.last_day
    run = min(before.run + 1, RUN_CAP)
    run_days = min(before.run_days + int(new_day), DAYS_CAP)
    last_day = played_on if new_day else before.last_day
    if run < RUN_CAP:
        state: State = "learning"
        wait = 0
    elif run_days >= DAYS_TO_MASTER:
        state = "mastered"
        wait = MASTERED_DUE_DAYS
    else:
        state = "known"
        wait = KNOWN_DUE_DAYS
    return Progress(state, run, run_days, last_day, played_on + timedelta(days=wait))


def stage_started(rows: Mapping[Key, Progress], stage: int) -> bool:
    skill, side = STAGES[stage]
    return any(key.skill == skill and key.side == side for key in rows)


def stage_mastered(rows: Mapping[Key, Progress], stage: int) -> bool:
    skill, side = STAGES[stage]
    mastered = sum(
        1
        for key, row in rows.items()
        if key.skill == skill and key.side == side and row.state == "mastered"
    )
    return mastered == len(ITEMS[skill])


def stage_open(rows: Mapping[Key, Progress], stage: int) -> bool:
    return stage_started(rows, stage) or all(
        stage_mastered(rows, earlier) for earlier in range(stage)
    )


def apply_answers(
    rows: Mapping[Key, Progress], answers: Sequence[Answer], played_on: date
) -> dict[Key, Progress]:
    current = dict(rows)
    touched: dict[Key, Progress] = {}
    for answer in answers:
        key = Key(answer.skill, answer.side, answer.item)
        if not stage_open(current, STAGES.index((answer.skill, answer.side))):
            raise StageLocked
        updated = next_progress(current.get(key), answer.right, answer.ms, played_on)
        current = {**current, key: updated}
        touched = {**touched, key: updated}
    return touched


def next_check_at(
    rows: Mapping[Key, Progress], latest_update: datetime | None
) -> datetime | None:
    everything_mastered = len(rows) == TOTAL_ITEMS and all(
        row.state == "mastered" for row in rows.values()
    )
    if not everything_mastered or latest_update is None:
        return None
    return latest_update + timedelta(days=CHECK_EVERY_DAYS)
