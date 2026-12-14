import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.board_vision_rules import (
    CHECK_EVERY_DAYS,
    ITEMS,
    KINDS,
    QUICK_MS,
    SQUARES,
    STAGES,
    TOTAL_ITEMS,
    Answer,
    Key,
    Progress,
    StageLocked,
    apply_answers,
    next_check_at,
    next_progress,
    stage_open,
    valid_item,
)

BASE = date(2026, 12, 1)
CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "board_vision_rules.json").read_text()
)["cases"]
FIND_WHITE = ("find", "white")
SOME_DAY = date(2026, 12, 10)
MASTERED = Progress("mastered", 3, 3, SOME_DAY, SOME_DAY + timedelta(days=21))
KNOWN = Progress("known", 3, 1, SOME_DAY, SOME_DAY + timedelta(days=1))
LEARNING = Progress("learning", 1, 1, SOME_DAY, SOME_DAY)


def day(offset: int) -> date:
    return BASE + timedelta(days=offset)


def as_offsets(row: Progress) -> dict[str, Any]:
    return {
        "state": row.state,
        "run": row.run,
        "run_days": row.run_days,
        "last_day": None if row.last_day is None else (row.last_day - BASE).days,
        "due_on": (row.due_on - BASE).days,
    }


def stage_rows(stage: int, row: Progress) -> dict[Key, Progress]:
    skill, side = STAGES[stage]
    return {Key(skill, side, item): row for item in ITEMS[skill]}


def mastered_through(stage: int) -> dict[Key, Progress]:
    return {
        key: row
        for earlier in range(stage + 1)
        for key, row in stage_rows(earlier, MASTERED).items()
    }


def answer(
    skill: Any, side: Any, item: str, right: bool = True, ms: int = 500
) -> Answer:
    return Answer(skill, side, item, right, ms)


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_shared_sequences_give_the_expected_states_item_by_item(
    case: dict[str, Any],
) -> None:
    row: Progress | None = None
    for step, expected in zip(case["answers"], case["after"], strict=True):
        row = next_progress(row, step["right"], step["ms"], day(step["day"]))

        assert as_offsets(row) == expected


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_shared_sequences_give_the_same_states_through_apply_answers(
    case: dict[str, Any],
) -> None:
    key = Key("find", "white", "e4")
    rows: dict[Key, Progress] = {}
    for step, expected in zip(case["answers"], case["after"], strict=True):
        touched = apply_answers(
            rows,
            [answer("find", "white", "e4", step["right"], step["ms"])],
            day(step["day"]),
        )
        rows = {**rows, **touched}

        assert list(touched) == [key]
        assert as_offsets(rows[key]) == expected


def test_the_shared_file_has_the_cases_the_client_must_also_pass() -> None:
    names = [case["name"] for case in CASES]

    assert len(names) == len(set(names)) >= 15
    assert {step["state"] for case in CASES for step in case["after"]} == {
        "learning",
        "known",
        "mastered",
    }
    assert any(step["day"] != 0 for case in CASES for step in case["answers"])


def test_the_item_counts_are_261_in_five_stages() -> None:
    assert len(SQUARES) == 64
    assert KINDS == ("pawn", "piece", "capture", "castle", "check")
    assert [len(ITEMS[skill]) for skill, _ in STAGES] == [64, 64, 64, 64, 5]
    assert TOTAL_ITEMS == 261
    assert STAGES == (
        ("find", "white"),
        ("name", "white"),
        ("find", "black"),
        ("name", "black"),
        ("move", "white"),
    )


@pytest.mark.parametrize("skill", ["find", "name"])
@pytest.mark.parametrize("side", ["white", "black"])
def test_a_square_skill_takes_every_square_on_either_side(
    skill: str, side: str
) -> None:
    assert all(valid_item(skill, side, square) for square in SQUARES)


@pytest.mark.parametrize(
    "item",
    ["", "i1", "a9", "a0", "E4", "e44", "e", "4e", " e4", "e4 ", "e4\n", *KINDS],
)
@pytest.mark.parametrize("skill", ["find", "name"])
def test_a_square_skill_refuses_anything_but_a_square(skill: str, item: str) -> None:
    assert not valid_item(skill, "white", item)
    assert not valid_item(skill, "black", item)


@pytest.mark.parametrize("kind", KINDS)
def test_play_the_move_takes_each_kind_for_white_only(kind: str) -> None:
    assert valid_item("move", "white", kind)
    assert not valid_item("move", "black", kind)


@pytest.mark.parametrize("item", ["", "e4", "Pawn", "pawns", "knight", "pawn "])
def test_play_the_move_refuses_anything_but_a_kind(item: str) -> None:
    assert not valid_item("move", "white", item)


def test_a_quick_answer_is_3000_ms_or_less() -> None:
    assert QUICK_MS == 3000


def test_the_rules_never_change_the_row_they_are_given() -> None:
    before = Progress("learning", 2, 1, SOME_DAY, SOME_DAY)

    after = next_progress(before, True, 500, SOME_DAY)

    assert before == Progress("learning", 2, 1, SOME_DAY, SOME_DAY)
    assert after == Progress("known", 3, 1, SOME_DAY, SOME_DAY + timedelta(days=1))


def test_the_stored_rows_are_not_changed_by_applying_answers() -> None:
    rows = {Key("find", "white", "e4"): LEARNING}

    touched = apply_answers(rows, [answer("find", "white", "e4", False)], SOME_DAY)

    assert rows == {Key("find", "white", "e4"): LEARNING}
    assert touched[Key("find", "white", "e4")].run == 0


def test_a_batch_returns_each_touched_item_once_in_its_final_state() -> None:
    answers = [
        answer("find", "white", "e4"),
        answer("find", "white", "d4"),
        answer("find", "white", "e4"),
    ]

    touched = apply_answers({}, answers, SOME_DAY)

    assert list(touched) == [Key("find", "white", "e4"), Key("find", "white", "d4")]
    assert touched[Key("find", "white", "e4")].run == 2
    assert touched[Key("find", "white", "d4")].run == 1


def test_a_batch_that_spans_midnight_counts_as_one_day() -> None:
    answers = [answer("find", "white", "e4") for _ in range(3)]

    touched = apply_answers({}, answers, SOME_DAY)

    assert touched[Key("find", "white", "e4")] == Progress(
        "known", 3, 1, SOME_DAY, SOME_DAY + timedelta(days=1)
    )


def test_the_same_batch_applied_twice_gives_a_valid_state_and_no_extra_day() -> None:
    answers = [answer("find", "white", "e4") for _ in range(2)]
    first = apply_answers({}, answers, SOME_DAY)

    again = apply_answers(first, answers, SOME_DAY)

    row = again[Key("find", "white", "e4")]
    assert (row.state, row.run, row.run_days) == ("known", 3, 1)
    assert row.last_day == SOME_DAY


def test_the_first_stage_is_always_open() -> None:
    assert stage_open({}, 0)
    assert not stage_open({}, 1)


@pytest.mark.parametrize("stage", range(1, 5))
def test_a_stage_opens_when_every_earlier_stage_is_fully_mastered(stage: int) -> None:
    assert stage_open(mastered_through(stage - 1), stage)


@pytest.mark.parametrize("stage", range(1, 5))
def test_a_stage_stays_shut_while_one_item_of_an_earlier_stage_is_not_mastered(
    stage: int,
) -> None:
    rows = mastered_through(stage - 1)
    skill, side = STAGES[stage - 1]
    rows[Key(skill, side, ITEMS[skill][-1])] = KNOWN

    assert not stage_open(rows, stage)


def test_a_stage_stays_shut_when_an_item_of_an_earlier_stage_has_no_row() -> None:
    rows = mastered_through(0)
    del rows[Key("find", "white", "h8")]

    assert not stage_open(rows, 1)


def test_the_last_stage_needs_all_four_square_stages_mastered() -> None:
    rows = mastered_through(3)
    skill, side = STAGES[1]
    rows[Key(skill, side, "a1")] = KNOWN

    assert not stage_open(rows, 4)
    assert stage_open(mastered_through(3), 4)


@pytest.mark.parametrize("stage", range(1, 5))
def test_a_stage_that_has_a_row_stays_open_after_an_earlier_miss(stage: int) -> None:
    rows = mastered_through(stage - 1)
    skill, side = STAGES[stage - 1]
    rows[Key(skill, side, ITEMS[skill][0])] = LEARNING
    own_skill, own_side = STAGES[stage]
    rows[Key(own_skill, own_side, ITEMS[own_skill][0])] = LEARNING

    assert stage_open(rows, stage)


def test_after_a_stage_one_miss_stages_already_opened_still_save() -> None:
    rows = {**mastered_through(1), Key("find", "black", "a8"): LEARNING}
    rows[Key("find", "white", "e4")] = Progress("learning", 0, 0, None, SOME_DAY)

    touched = apply_answers(
        rows,
        [
            answer("name", "white", "a1"),
            answer("find", "black", "h8"),
            answer("find", "white", "e4"),
        ],
        SOME_DAY,
    )

    assert set(touched) == {
        Key("name", "white", "a1"),
        Key("find", "black", "h8"),
        Key("find", "white", "e4"),
    }


def test_after_a_stage_one_miss_a_stage_that_was_never_opened_is_refused() -> None:
    rows = {**mastered_through(1)}
    rows[Key("find", "white", "e4")] = Progress("learning", 0, 0, None, SOME_DAY)

    with pytest.raises(StageLocked):
        apply_answers(rows, [answer("name", "black", "a1")], SOME_DAY)


@pytest.mark.parametrize(
    "locked",
    [
        answer("name", "white", "a1"),
        answer("find", "black", "a1"),
        answer("name", "black", "a1"),
        answer("move", "white", "pawn"),
    ],
)
def test_an_answer_for_a_stage_that_is_not_open_is_refused(locked: Answer) -> None:
    with pytest.raises(StageLocked):
        apply_answers({}, [locked], SOME_DAY)


def test_one_locked_answer_refuses_the_whole_batch_even_after_good_ones() -> None:
    answers = [answer("find", "white", "e4"), answer("name", "white", "a1")]

    with pytest.raises(StageLocked):
        apply_answers({}, answers, SOME_DAY)


def test_openness_is_judged_per_answer_in_order() -> None:
    rows = mastered_through(0)
    rows[Key("find", "white", "e4")] = Progress("known", 3, 1, day(-1), day(0))
    finish = answer("find", "white", "e4")
    next_stage = answer("name", "white", "a1")

    touched = apply_answers(rows, [finish, next_stage], SOME_DAY)

    assert touched[Key("find", "white", "e4")].state == "mastered"
    assert Key("name", "white", "a1") in touched
    with pytest.raises(StageLocked):
        apply_answers(rows, [next_stage, finish], SOME_DAY)


def test_a_slow_answer_on_a_closed_stage_is_refused_too() -> None:
    with pytest.raises(StageLocked):
        apply_answers({}, [answer("name", "white", "a1", True, 9000)], SOME_DAY)


def everything(row: Progress) -> dict[Key, Progress]:
    return {key: row for stage in range(len(STAGES)) for key in stage_rows(stage, row)}


LATEST = datetime(2026, 12, 12, 8, 30, tzinfo=UTC)


def test_there_is_no_check_until_all_261_items_are_mastered() -> None:
    rows = everything(MASTERED)
    assert len(rows) == TOTAL_ITEMS

    assert next_check_at(rows, LATEST) == LATEST + timedelta(days=CHECK_EVERY_DAYS)
    one_short = {**rows, Key("move", "white", "check"): KNOWN}
    assert next_check_at(one_short, LATEST) is None
    without_one = {k: v for k, v in rows.items() if k.item != "check"}
    assert next_check_at(without_one, LATEST) is None


def test_a_user_with_nothing_has_no_check() -> None:
    assert next_check_at({}, None) is None
    assert next_check_at({}, LATEST) is None


def test_the_check_is_21_days_after_the_latest_update() -> None:
    assert CHECK_EVERY_DAYS == 21
    later = LATEST + timedelta(days=5)

    assert next_check_at(everything(MASTERED), later) == later + timedelta(days=21)


ALL_STATES: list[Callable[[], Progress]] = [lambda: LEARNING, lambda: KNOWN]


@pytest.mark.parametrize("make", ALL_STATES)
def test_one_item_that_is_not_mastered_means_no_check(
    make: Callable[[], Progress],
) -> None:
    rows = {**everything(MASTERED), Key("find", "white", "a1"): make()}

    assert next_check_at(rows, LATEST) is None
