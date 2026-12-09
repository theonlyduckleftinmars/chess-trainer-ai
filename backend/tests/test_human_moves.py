from typing import Any

import pytest
from pydantic import ValidationError

from app.human_moves import HUMAN_MOVES, MAX_PLIES, model_name
from app.limits import MAX_HALF_MOVES
from app.vocab import TimeClass

LINE = [["e2e4", 41], ["d2d4", 30], ["g1f3", 12]]


def ply(**changes: Any) -> dict[str, Any]:
    return {"ply": 5, "buckets": [LINE] * 11, **changes}


def test_a_stored_line_reads_back_the_same_and_writes_arrays() -> None:
    stored = [ply(), ply(ply=9, buckets=[[]] * 11), ply(ply=MAX_HALF_MOVES)]

    parsed = HUMAN_MOVES.validate_python(stored)

    assert HUMAN_MOVES.dump_python(parsed, mode="json") == stored


def test_an_empty_review_is_stored_as_an_empty_list() -> None:
    assert HUMAN_MOVES.validate_python([]) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"ply": 0},
        {"ply": MAX_HALF_MOVES + 1},
        {"ply": "5"},
        {"ply": 5.0},
        {"ply": True},
        {"buckets": [LINE] * 10},
        {"buckets": [LINE] * 12},
        {"buckets": []},
        {"buckets": [LINE + [["a2a3", 1]]] + [LINE] * 10},
        {"buckets": [[["e2e4", 101]]] + [LINE] * 10},
        {"buckets": [[["e2e4", -1]]] + [LINE] * 10},
        {"buckets": [[["e2e4", "41"]]] + [LINE] * 10},
        {"buckets": [[["e2e4", 41.5]]] + [LINE] * 10},
        {"buckets": [[["e2e4", True]]] + [LINE] * 10},
        {"buckets": [[["e2e9", 41]]] + [LINE] * 10},
        {"buckets": [[["E2E4", 41]]] + [LINE] * 10},
        {"buckets": [[["e2e4", 41, 1]]] + [LINE] * 10},
        {"buckets": [[["e2e4"]]] + [LINE] * 10},
        {"buckets": [[[41, "e2e4"]]] + [LINE] * 10},
        {"buckets": [["e2e4"]] + [LINE] * 10},
        {"extra": 1},
        {"win": 0.5},
    ],
)
def test_a_line_that_does_not_fit_the_shape_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        HUMAN_MOVES.validate_python([ply(**changes)])


@pytest.mark.parametrize("stored", [None, {}, "x", 5, [None], [[]], [5]])
def test_something_that_is_not_a_list_of_lines_is_refused(stored: Any) -> None:
    with pytest.raises(ValidationError):
        HUMAN_MOVES.validate_python(stored)


def test_a_review_holds_at_most_three_hundred_lines() -> None:
    HUMAN_MOVES.validate_python([ply()] * MAX_PLIES)

    with pytest.raises(ValidationError):
        HUMAN_MOVES.validate_python([ply()] * (MAX_PLIES + 1))


def test_a_review_has_no_room_for_more_lines_than_a_player_has_moves() -> None:
    assert MAX_PLIES * 2 == MAX_HALF_MOVES


@pytest.mark.parametrize(
    ("time_class", "name"),
    [
        ("bullet", "blitz"),
        ("blitz", "blitz"),
        ("rapid", "rapid"),
        ("classical", "rapid"),
        ("correspondence", "rapid"),
    ],
)
def test_a_game_uses_the_model_trained_on_its_time_control(
    time_class: TimeClass, name: str
) -> None:
    assert model_name(time_class) == name
