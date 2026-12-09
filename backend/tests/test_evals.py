from typing import Any

import pytest
from pydantic import ValidationError

from app.evals import EVALS, Position

VALID: list[dict[str, Any]] = [
    {"cp": 34, "best": "e2e4"},
    {"cp": -1200, "best": "a7a8q"},
    {"mate": 3, "best": "d1h5"},
    {"mate": -1, "best": "g8h8"},
    {"end": "checkmate"},
    {"end": "draw"},
]
INVALID: list[dict[str, Any]] = [
    {},
    {"best": "e2e4"},
    {"cp": 1},
    {"cp": 1, "mate": 2, "best": "e2e4"},
    {"mate": 0, "best": "e2e4"},
    {"cp": 1, "best": "e2e4", "end": "draw"},
    {"end": "draw", "best": "e2e4"},
    {"end": "draw", "cp": 0},
    {"end": "stalemate"},
    {"cp": "1", "best": "e2e4"},
    {"cp": True, "best": "e2e4"},
    {"cp": 1.0, "best": "e2e4"},
    {"cp": 1, "best": "e2e9"},
    {"cp": 1, "best": "E2E4"},
    {"cp": 1, "best": "e2e4 "},
    {"cp": 1, "best": "e2e4\n"},
    {"cp": 1, "best": "e2e4k"},
    {"cp": 1, "best": "e2e4x"},
    {"cp": 1, "best": "e2e4", "extra": 1},
    {"cp": None, "best": None},
]


@pytest.mark.parametrize("entry", VALID)
def test_every_kind_of_entry_survives_a_round_trip(entry: dict[str, Any]) -> None:
    position = Position.model_validate(entry)

    assert position.model_dump(exclude_none=True) == entry


@pytest.mark.parametrize("entry", INVALID)
def test_an_entry_that_is_not_exactly_one_kind_is_refused(
    entry: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        Position.model_validate(entry)


def test_a_stored_list_is_checked_entry_by_entry() -> None:
    assert [p.cp for p in EVALS.validate_python(VALID[:2])] == [34, -1200]

    with pytest.raises(ValidationError):
        EVALS.validate_python([VALID[0], INVALID[1]])
    with pytest.raises(ValidationError):
        EVALS.validate_python({"cp": 1, "best": "e2e4"})
