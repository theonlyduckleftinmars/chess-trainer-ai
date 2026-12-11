from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import chess
import pytest

from app.explain import MistakeType
from app.puzzle_pool import (
    LAST_STEP,
    PUZZLE_DAYS,
    Key,
    Outcome,
    Progress,
    line_up,
    schedule,
)
from app.weakness_tags import GameTags, Phase, Spot, Tagged

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
SPOT = Spot(chess.Board(), chess.Move.from_uci("e2e4"))


def tag(
    half_move: int,
    severity: Any = "blunder",
    kind: MistakeType = "other",
    phase: Phase = "opening",
    spot: Spot | None = SPOT,
) -> Tagged:
    return Tagged(half_move, severity, kind, phase, "unknown", spot)


def game(*tags: Tagged) -> tuple[Any, GameTags]:
    return SimpleNamespace(id=uuid4()), GameTags({}, tags)


def keys(found: Any) -> list[tuple[Any, int]]:
    return [(entry.row.id, entry.tag.half_move) for entry in found]


def due_in(days: float) -> Progress:
    return Progress(0, NOW + timedelta(days=days))


@pytest.mark.parametrize(
    ("outcome", "step", "wanted"),
    [
        ("clean", None, (1, 3)),
        ("clean", 0, (1, 3)),
        ("clean", 1, (2, 7)),
        ("clean", 2, (3, 14)),
        ("clean", 3, (4, 30)),
        ("clean", 4, (4, 30)),
        ("helped", None, (0, 1)),
        ("helped", 0, (0, 1)),
        ("helped", 1, (1, 3)),
        ("helped", 2, (2, 7)),
        ("helped", 3, (3, 14)),
        ("helped", 4, (4, 30)),
        ("missed", None, (0, 1)),
        ("missed", 0, (0, 1)),
        ("missed", 1, (0, 1)),
        ("missed", 2, (0, 1)),
        ("missed", 3, (0, 1)),
        ("missed", 4, (0, 1)),
    ],
)
def test_the_next_step_and_the_days_are_those_of_the_new_step(
    outcome: Outcome, step: int | None, wanted: tuple[int, int]
) -> None:
    assert schedule(step, outcome) == wanted


def test_the_schedule_is_one_four_seven_fourteen_and_thirty_days() -> None:
    assert PUZZLE_DAYS == (1, 3, 7, 14, 30)
    assert LAST_STEP == 4


def test_new_puzzles_come_blunders_first_then_newest_game_then_earlier_move() -> None:
    newest = game(tag(9, "inaccuracy"), tag(5, "blunder"), tag(7, "blunder"))
    older = game(tag(3, "mistake"), tag(1, "blunder"))

    line = line_up([newest, older], {}, None, None, NOW)

    assert keys(line.new) == [
        (newest[0].id, 5),
        (newest[0].id, 7),
        (older[0].id, 1),
        (older[0].id, 3),
        (newest[0].id, 9),
    ]
    assert line.due == []
    assert line.next_due_at is None


def test_due_puzzles_come_first_the_earliest_due_first_and_the_rest_wait() -> None:
    first, second = game(tag(1), tag(3)), game(tag(5), tag(7))
    progress: dict[Key, Progress] = {
        (first[0].id, 1): due_in(-1),
        (first[0].id, 3): due_in(2),
        (second[0].id, 5): due_in(-3),
        (second[0].id, 7): due_in(1),
    }

    line = line_up([first, second], progress, None, None, NOW)

    assert keys(line.due) == [(second[0].id, 5), (first[0].id, 1)]
    assert line.new == []
    assert line.next_due_at == NOW + timedelta(days=1)


def test_a_puzzle_due_this_very_moment_is_due() -> None:
    found = game(tag(1))

    line = line_up([found], {(found[0].id, 1): Progress(2, NOW)}, None, None, NOW)

    assert keys(line.due) == [(found[0].id, 1)]
    assert line.next_due_at is None


def test_a_puzzle_never_tried_stays_new_beside_one_that_waits() -> None:
    found = game(tag(1), tag(3, "mistake"))

    line = line_up([found], {(found[0].id, 1): due_in(5)}, None, None, NOW)

    assert keys(line.new) == [(found[0].id, 3)]
    assert line.next_due_at == NOW + timedelta(days=5)


def test_the_type_and_phase_filters_narrow_due_new_and_waiting_alike() -> None:
    found = game(
        tag(1, kind="left_piece", phase="opening"),
        tag(3, kind="left_piece", phase="endgame"),
        tag(5, kind="other", phase="endgame"),
        tag(7, kind="left_piece", phase="endgame"),
        tag(9, kind="left_piece", phase="endgame"),
    )
    progress: dict[Key, Progress] = {
        (found[0].id, 7): due_in(-1),
        (found[0].id, 9): due_in(4),
        (found[0].id, 5): due_in(2),
    }

    line = line_up([found], progress, "left_piece", "endgame", NOW)

    assert keys(line.new) == [(found[0].id, 3)]
    assert keys(line.due) == [(found[0].id, 7)]
    assert line.next_due_at == NOW + timedelta(days=4)
    everything = line_up([found], progress, None, None, NOW)
    assert (len(everything.due), len(everything.new)) == (1, 2)
    assert everything.next_due_at == NOW + timedelta(days=2)


def test_a_move_with_no_usable_best_move_is_counted_nowhere() -> None:
    found = game(tag(1, spot=None), tag(3, spot=None), tag(5))
    progress: dict[Key, Progress] = {
        (found[0].id, 1): due_in(-1),
        (found[0].id, 3): due_in(3),
    }

    line = line_up([found], progress, None, None, NOW)

    assert keys(line.new) == [(found[0].id, 5)]
    assert line.due == []
    assert line.next_due_at is None


def test_progress_of_another_move_in_the_same_game_does_not_count() -> None:
    found = game(tag(1), tag(3))

    line = line_up([found], {(found[0].id, 5): due_in(-1)}, None, None, NOW)

    assert keys(line.new) == [(found[0].id, 1), (found[0].id, 3)]
