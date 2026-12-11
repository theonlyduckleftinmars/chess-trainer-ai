import math

import numpy as np
import pytest

from shadow.stats import (
    BETTER,
    NOT_SHOWN,
    TOO_FEW,
    Interval,
    enough,
    paired_interval,
    t_quantile,
    verdict,
)


@pytest.mark.parametrize(
    ("df", "critical"),
    [
        (1, 12.7062),
        (2, 4.3027),
        (3, 3.1824),
        (4, 2.7764),
        (5, 2.5706),
        (10, 2.2281),
        (29, 2.0452),
        (30, 2.0423),
        (99, 1.9842),
        (100, 1.9840),
        (120, 1.9799),
    ],
)
def test_the_critical_value_is_the_published_one_for_odd_and_even_degrees(
    df: int, critical: float
) -> None:
    assert t_quantile(df) == pytest.approx(critical, abs=5e-5)


def test_at_thirty_games_the_t_value_is_about_four_percent_over_1_96() -> None:
    assert t_quantile(29) / 1.96 == pytest.approx(1.0435, abs=1e-3)


def test_a_hand_built_set_of_three_games_gives_the_cluster_robust_interval() -> None:
    diffs = np.array([1, 1, 0, -1, 0, 1], dtype=np.float64)
    games = np.array([7, 7, 3, 9, 9, 9])

    interval = paired_interval(diffs, games)

    mean = 2 / 6
    spread = (2 - mean * 2) ** 2 + (0 - mean * 1) ** 2 + (0 - mean * 3) ** 2
    half = 4.302653 * math.sqrt(1.5 * spread / 36)
    assert interval.mean == pytest.approx(mean)
    assert interval.low == pytest.approx(mean - half, abs=1e-4)
    assert interval.high == pytest.approx(mean + half, abs=1e-4)


def test_games_with_one_position_each_give_the_plain_mean_and_standard_error() -> None:
    diffs = np.array([1.0, 0.0, 0.0, 1.0, 1.0])

    interval = paired_interval(diffs, np.arange(5))

    standard_error = diffs.std(ddof=1) / math.sqrt(5)
    assert interval.mean == pytest.approx(0.6)
    assert interval.high - interval.mean == pytest.approx(
        t_quantile(4) * standard_error
    )


def test_a_game_with_more_positions_counts_as_one_unit_not_as_many() -> None:
    same = np.array([1.0] * 40 + [0.0] * 40)
    by_position = paired_interval(same, np.arange(80))
    by_game = paired_interval(same, np.repeat(np.arange(8), 10))

    assert by_game.mean == by_position.mean
    assert by_game.high - by_game.low > 2 * (by_position.high - by_position.low)


def test_one_game_cannot_give_an_interval() -> None:
    with pytest.raises(ValueError, match="at least two games"):
        paired_interval(np.array([1.0, 0.0]), np.array([4, 4]))


def interval(low: float, mean: float) -> Interval:
    return Interval(mean, low, mean + 0.01)


def test_the_shadow_is_better_only_when_every_part_of_the_rule_holds() -> None:
    assert verdict(30, 1000, interval(0.001, 0.02), interval(-0.02, 0.0)) == BETTER
    assert verdict(30, 1000, interval(0.0, 0.02), interval(-0.02, 0.0)) == NOT_SHOWN
    assert verdict(30, 1000, interval(-0.01, 0.02), interval(0.0, 0.01)) == NOT_SHOWN
    assert (
        verdict(30, 1000, interval(0.001, 0.02), interval(-0.02, -0.0001)) == NOT_SHOWN
    )
    assert verdict(29, 5000, interval(0.001, 0.02), interval(0.0, 0.01)) == TOO_FEW
    assert verdict(90, 999, interval(0.001, 0.02), interval(0.0, 0.01)) == TOO_FEW


def test_enough_needs_both_thirty_games_and_a_thousand_positions() -> None:
    assert enough(30, 1000)
    assert not enough(29, 1000)
    assert not enough(30, 999)
