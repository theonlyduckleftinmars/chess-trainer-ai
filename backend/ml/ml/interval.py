import math
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

Z95 = 1.96


class Interval(NamedTuple):
    """A macro difference between two models and its 95% interval, in points."""

    difference: float
    low: float
    high: float


def paired_interval(
    ours: NDArray[np.bool_],
    theirs: NDArray[np.bool_],
    groups: NDArray[np.int64],
    games: NDArray[np.int64],
) -> Interval:
    """The macro difference in hits between two models on the same positions, with a
    normal 95% interval. Within each rating group the game is the unit, because the
    positions of one game are not independent: the group's variance is the ratio
    estimator's, built from each game's summed differences. The groups hold different
    positions and are taken as independent, and the macro averages them, so its
    variance is the sum of theirs over the square of their number. A group with fewer
    than two games gives an open interval.
    """
    if len(ours) == 0:
        raise ValueError("There are no positions to compare")
    differences = ours.astype(np.float64) - theirs.astype(np.float64)
    means: list[float] = []
    variance = 0.0
    estimable = True
    for group in np.unique(groups):
        mine = groups == group
        mean = float(differences[mine].mean())
        means.append(mean)
        _, game = np.unique(games[mine], return_inverse=True)
        sums = np.bincount(game, weights=differences[mine])
        sizes = np.bincount(game)
        if len(sizes) < 2:
            estimable = False
            continue
        residuals = sums - mean * sizes
        variance += (
            len(sizes)
            / (len(sizes) - 1)
            * float((residuals**2).sum())
            / mine.sum() ** 2
        )
    macro = 100 * sum(means) / len(means)
    if not estimable:
        return Interval(macro, -math.inf, math.inf)
    error = 100 * math.sqrt(variance) / len(means)
    return Interval(macro, macro - Z95 * error, macro + Z95 * error)
