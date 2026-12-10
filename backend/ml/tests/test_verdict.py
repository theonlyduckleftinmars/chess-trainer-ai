import pytest

from ml.scoring import Metrics, Summary
from ml.verdict import BEATS, WITHIN, WORSE, Comparison, compare, judge, points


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


def verdict_of(ours: Summary) -> str:
    return judge(compare(ours, MAIA))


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

    found = compare(ours, MAIA)

    assert found.top1 > 0 and found.worst_cell == -3.0
    assert judge(found) == WORSE


def test_a_cell_exactly_two_points_down_does_not_make_it_worse() -> None:
    ours = summary({0: 0.48, 1: 0.56, 2: 0.56}, far=0.50)

    assert judge(compare(ours, MAIA)) == BEATS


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

    assert compare(ours, maia).far is None
    assert judge(compare(ours, maia)) == BEATS


def test_there_is_no_verdict_without_positions() -> None:
    empty = Summary({}, {}, None, None)

    with pytest.raises(ValueError, match="no positions"):
        compare(empty, MAIA)


def test_the_comparison_names_its_four_numbers() -> None:
    assert Comparison(1.0, 2.0, -3.0, None)._fields == (
        "top1",
        "top3",
        "worst_cell",
        "far",
    )
