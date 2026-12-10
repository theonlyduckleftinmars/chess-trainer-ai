import math

import pytest

from ml.interval import Interval
from ml.scoring import Metrics, Summary
from ml.verdict import (
    BEATS,
    WITHIN,
    WORSE,
    Comparison,
    Target,
    compare,
    judge,
    points,
    target_of,
)


def summary(
    top1: dict[int, float], top3: float = 0.8, far: float | None = None
) -> Summary:
    cells = {n: Metrics(100, value, top3, 2.0) for n, value in top1.items()}
    macro = Metrics(
        100 * len(cells),
        sum(top1.values()) / len(top1),
        top3,
        2.0,
    )
    far_macro = None if far is None else Metrics(10, far, top3, 2.0)
    return Summary(cells, {}, macro, far_macro)


MAIA = summary({0: 0.50, 1: 0.52, 2: 0.54}, far=0.50)


CLEAR = Interval(1.0, 0.4, 1.6)
NOT_CLEAR = Interval(0.3, -0.5, 1.1)


def around(ours: Summary, half_width: float = 0.6) -> Interval:
    assert ours.macro is not None and MAIA.macro is not None
    gap = points(ours.macro.top1, MAIA.macro.top1)
    return Interval(gap, gap - half_width, gap + half_width)


def verdict_of(ours: Summary, interval: Interval | None = None) -> str:
    found = interval or around(ours)
    return judge(compare(ours, MAIA, found, found))


def test_points_are_hundredths_and_do_not_wobble_at_the_edge() -> None:
    assert points(0.51, 0.52) == -1.0
    assert points(0.5 + 0.02, 0.5) == 2.0


def test_higher_macro_top_one_with_nothing_worse_beats_maia() -> None:
    ours = summary({0: 0.51, 1: 0.53, 2: 0.55}, far=0.51)

    assert verdict_of(ours) == BEATS


def test_equal_or_slightly_lower_macro_is_within_a_point() -> None:
    same = summary({0: 0.50, 1: 0.52, 2: 0.54}, far=0.50)
    just_under = summary({0: 0.495, 1: 0.515, 2: 0.535}, far=0.50)

    assert verdict_of(same) == WITHIN
    assert verdict_of(just_under) == WITHIN


def test_exactly_one_point_down_is_still_within_and_more_is_worse() -> None:
    edge = summary({0: 0.49, 1: 0.51, 2: 0.53}, far=0.50)
    over = summary({0: 0.489, 1: 0.509, 2: 0.529}, far=0.50)

    assert verdict_of(edge) == WITHIN
    assert verdict_of(over) == WORSE


def test_one_cell_more_than_two_points_down_is_worse_even_when_the_macro_is_ahead() -> (
    None
):
    ours = summary({0: 0.47, 1: 0.58, 2: 0.58}, far=0.50)

    found = compare(ours, MAIA, CLEAR, CLEAR)

    assert found.top1 > 0 and found.worst_cell == -3.0
    assert judge(found) == WORSE


def test_a_cell_exactly_two_points_down_does_not_make_it_worse() -> None:
    ours = summary({0: 0.48, 1: 0.56, 2: 0.56}, far=0.50)

    assert judge(compare(ours, MAIA, CLEAR, CLEAR)) == BEATS


def test_top_three_more_than_a_point_down_is_worse_and_a_little_down_is_no_win() -> (
    None
):
    better = {0: 0.51, 1: 0.53, 2: 0.55}

    assert verdict_of(summary(better, top3=0.78, far=0.51)) == WORSE
    assert verdict_of(summary(better, top3=0.795, far=0.51)) == WITHIN
    assert verdict_of(summary(better, top3=0.80, far=0.51)) == BEATS


def test_the_far_positions_more_than_two_points_down_make_it_worse() -> None:
    ours = summary({0: 0.51, 1: 0.53, 2: 0.55}, far=0.47)

    assert verdict_of(ours) == WORSE
    assert verdict_of(summary({0: 0.51, 1: 0.53, 2: 0.55}, far=0.48)) == BEATS


def test_without_far_positions_that_rule_does_not_apply() -> None:
    maia = summary({0: 0.50, 1: 0.52, 2: 0.54})
    ours = summary({0: 0.51, 1: 0.53, 2: 0.55})

    assert compare(ours, maia, CLEAR, CLEAR).far is None
    assert judge(compare(ours, maia, CLEAR, CLEAR)) == BEATS


def test_there_is_no_verdict_without_positions() -> None:
    empty = Summary({}, {}, None, None)

    with pytest.raises(ValueError, match="no positions"):
        compare(empty, MAIA, CLEAR, CLEAR)


def test_the_comparison_names_its_four_numbers() -> None:
    assert Comparison(1.0, 2.0, -3.0, None, CLEAR, CLEAR)._fields == (
        "top1",
        "top3",
        "worst_cell",
        "far",
        "top1_interval",
        "top3_interval",
    )


def test_equal_models_with_a_small_positive_gap_are_within_a_point_not_beating() -> (
    None
):
    ours = summary({0: 0.503, 1: 0.523, 2: 0.543}, far=0.50)

    assert compare(ours, MAIA, NOT_CLEAR, NOT_CLEAR).top1 == 0.3
    assert verdict_of(ours, NOT_CLEAR) == WITHIN


def test_beating_needs_the_lower_end_of_the_top_one_interval_strictly_above_zero() -> (
    None
):
    ours = summary({0: 0.51, 1: 0.53, 2: 0.55}, far=0.51)

    assert verdict_of(ours, Interval(1.0, 1e-9, 2.0)) == BEATS
    assert verdict_of(ours, Interval(1.0, 0.0, 2.0)) == WITHIN
    assert verdict_of(ours, Interval(1.0, -math.inf, math.inf)) == WITHIN


def test_a_worse_rule_still_wins_over_a_clear_interval() -> None:
    ours = summary({0: 0.47, 1: 0.58, 2: 0.58}, far=0.50)

    assert verdict_of(ours, Interval(5.0, 3.0, 7.0)) == WORSE


def test_only_the_top_one_interval_decides_and_the_top_three_one_is_reported() -> None:
    ours = summary({0: 0.51, 1: 0.53, 2: 0.55}, far=0.51)
    found = compare(ours, MAIA, CLEAR, NOT_CLEAR)

    assert found.top3_interval == NOT_CLEAR
    assert judge(found) == BEATS


def test_the_target_is_macro_top_one_of_48_and_no_group_below_44() -> None:
    exact = target_of(summary({0: 0.48, 1: 0.48, 2: 0.48}))
    spread = target_of(summary({0: 0.44, 1: 0.52, 2: 0.52}))

    assert exact is not None and exact.met and exact.lowest == 0.48
    assert spread is not None and spread.met and spread.lowest == 0.44
    assert spread.macro == pytest.approx(0.493333)
    assert isinstance(exact, Target)


def test_a_macro_just_under_48_or_a_group_just_under_44_misses_the_target() -> None:
    low_macro = target_of(summary({0: 0.479, 1: 0.479, 2: 0.479}))
    low_group = target_of(summary({0: 0.4399, 1: 0.55, 2: 0.55}))

    assert low_macro is not None and not low_macro.met
    assert low_group is not None and not low_group.met
    assert low_group.lowest == 0.4399


def test_the_target_is_not_judged_without_positions() -> None:
    assert target_of(Summary({}, {}, None, None)) is None
