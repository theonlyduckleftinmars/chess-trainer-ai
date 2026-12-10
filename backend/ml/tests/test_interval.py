import math
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from ml.interval import Z95, Interval, paired_interval


def arrays(*values: list[int]) -> tuple[NDArray[Any], ...]:
    return tuple(np.array(v) for v in values)


def test_one_group_with_two_games_matches_the_hand_worked_numbers() -> None:
    ours, maia, groups, games = arrays(
        [1, 1, 0, 0], [0, 0, 0, 1], [0] * 4, [0, 0, 1, 1]
    )

    found = paired_interval(ours.astype(bool), maia.astype(bool), groups, games)

    # differences 1, 1, 0, -1: mean 0.25. Game sums 2 and -1 over 2 positions each, so
    # residuals 1.5 and -1.5, variance 2 / 1 * 4.5 / 16 = 0.5625, standard error 0.75
    assert found.difference == pytest.approx(25.0)
    assert found.low == pytest.approx(100 * (0.25 - Z95 * 0.75))
    assert found.high == pytest.approx(100 * (0.25 + Z95 * 0.75))
    assert Z95 == 1.96


def test_groups_are_combined_like_the_macro_with_independent_variances() -> None:
    ours, maia, groups, games = arrays(
        [1, 1, 0, 0, 1, 1, 1, 1],
        [0, 0, 0, 1, 0, 0, 0, 0],
        [0, 0, 0, 0, 1, 1, 1, 1],
        [0, 0, 1, 1, 2, 2, 3, 3],
    )

    found = paired_interval(ours.astype(bool), maia.astype(bool), groups, games)

    macro = (0.25 + 1.0) / 2
    error = math.sqrt(0.5625 + 0.0) / 2
    assert found.difference == pytest.approx(100 * macro)
    assert found.low == pytest.approx(100 * (macro - Z95 * error))
    assert found.high == pytest.approx(100 * (macro + Z95 * error))


def test_a_group_with_a_single_game_cannot_be_estimated_so_the_interval_is_open() -> (
    None
):
    ours, maia, groups, games = arrays([1, 1], [0, 0], [0, 0], [7, 7])

    found = paired_interval(ours.astype(bool), maia.astype(bool), groups, games)

    assert found.difference == pytest.approx(100.0)
    assert found.low == -math.inf and found.high == math.inf


def test_one_games_positions_count_once_so_the_interval_is_wider_than_naive() -> None:
    wins = np.repeat([True] * 30 + [False] * 20, 10)
    nobody = np.zeros(500, np.bool_)
    groups = np.zeros(500, np.int64)
    by_game = np.repeat(np.arange(50), 10)

    clustered = paired_interval(wins, nobody, groups, by_game)
    naive = paired_interval(wins, nobody, groups, np.arange(500))

    assert clustered.difference == naive.difference == pytest.approx(60.0)
    assert (clustered.high - clustered.low) > 2 * (naive.high - naive.low)


def simulate(gap: float, seed: int) -> Interval:
    rng = np.random.default_rng(seed)
    count = 4_000
    games = np.repeat(np.arange(400), 10)
    groups = np.tile(np.repeat([0, 1], 5), 400)
    ours = rng.random(count) < 0.5 + gap / 2
    maia = rng.random(count) < 0.5 - gap / 2
    return paired_interval(ours, maia, groups, games)


def test_two_equally_accurate_models_almost_never_show_a_lower_end_above_zero() -> None:
    above = sum(simulate(0.0, seed).low > 0 for seed in range(300))

    assert above <= 18


def test_a_small_gap_is_mostly_not_separated_from_zero_and_a_big_one_always() -> None:
    small = sum(simulate(0.003, seed).low > 0 for seed in range(100))
    large = sum(simulate(0.06, seed).low > 0 for seed in range(100))

    assert small < 30
    assert large == 100


def test_no_positions_give_no_interval() -> None:
    empty = np.zeros(0, np.bool_)

    with pytest.raises(ValueError, match="no positions"):
        paired_interval(empty, empty, np.zeros(0, np.int64), np.zeros(0, np.int64))
