import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

LEVEL = 0.975
MIN_GAMES = 30
MIN_POSITIONS = 1000
BETTER = "better"
NOT_SHOWN = "not shown to be better"
TOO_FEW = "too few games to tell"


@dataclass(frozen=True)
class Interval:
    mean: float
    low: float
    high: float


def _t_cdf(t: float, df: int) -> float:
    """Student's t distribution function for t > 0, from the closed form that holds
    for whole degrees of freedom (Abramowitz and Stegun 26.7.3 and 26.7.4).
    """
    angle = math.atan(t / math.sqrt(df))
    cos2 = math.cos(angle) ** 2
    if df % 2:
        term = total = math.cos(angle) if df > 1 else 0.0
        for j in range(1, (df - 1) // 2):
            term *= cos2 * 2 * j / (2 * j + 1)
            total += term
        spread = 2 / math.pi * (angle + math.sin(angle) * total)
    else:
        term = total = 1.0
        for j in range(1, df // 2):
            term *= cos2 * (2 * j - 1) / (2 * j)
            total += term
        spread = math.sin(angle) * total
    return 0.5 + spread / 2


def t_quantile(df: int) -> float:
    """The two-sided 95% critical value of Student's t, by bisection."""
    low, high = 0.0, 1000.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if _t_cdf(middle, df) < LEVEL else (low, middle)
    return (low + high) / 2


def paired_interval(diffs: NDArray[np.float64], games: NDArray[np.int64]) -> Interval:
    """The mean of the per-position differences, with the 95% interval that takes the
    game as the unit: the cluster-robust variance of the position mean over games,
    and Student's t with one fewer degree of freedom than there are games.
    """
    _, group = np.unique(games, return_inverse=True)
    count = np.bincount(group)
    total = np.bincount(group, weights=diffs)
    positions, clusters = int(count.sum()), len(count)
    if clusters < 2:
        raise ValueError("an interval needs at least two games")
    mean = float(total.sum()) / positions
    spread = float(np.sum((total - mean * count) ** 2))
    variance = clusters / (clusters - 1) * spread / positions**2
    half = t_quantile(clusters - 1) * math.sqrt(variance)
    return Interval(mean, mean - half, mean + half)


def enough(games: int, positions: int) -> bool:
    return games >= MIN_GAMES and positions >= MIN_POSITIONS


def verdict(games: int, positions: int, top1: Interval, top3: Interval) -> str:
    if not enough(games, positions):
        return TOO_FEW
    return BETTER if top1.low > 0 and top3.mean >= 0 else NOT_SHOWN
