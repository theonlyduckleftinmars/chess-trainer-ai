from typing import NamedTuple

from ml.interval import Interval
from ml.scoring import Summary

POINT = 1.0
CELL = 2.0
FAR = 2.0
TARGET_MACRO = 0.48
TARGET_GROUP = 0.44
BEATS, WITHIN, WORSE = "beats", "within a point", "worse"


class Comparison(NamedTuple):
    """Ours minus Maia-2's, in percentage points. `worst_cell` is the lowest top-1
    difference over the rating groups, `far` the macro top-1 difference where the two
    players' groups are 2 or more apart (None when there are no such positions). The
    intervals are the 95% intervals of the two macro differences.
    """

    top1: float
    top3: float
    worst_cell: float
    far: float | None
    top1_interval: Interval
    top3_interval: Interval


def points(ours: float, theirs: float) -> float:
    return round(100 * (ours - theirs), 6)


def compare(ours: Summary, maia: Summary, top1: Interval, top3: Interval) -> Comparison:
    if ours.macro is None or maia.macro is None:
        raise ValueError("There are no positions to compare")
    cells = [points(ours.cells[n].top1, maia.cells[n].top1) for n in ours.cells]
    far = None
    if ours.far_macro is not None and maia.far_macro is not None:
        far = points(ours.far_macro.top1, maia.far_macro.top1)
    return Comparison(
        points(ours.macro.top1, maia.macro.top1),
        points(ours.macro.top3, maia.macro.top3),
        min(cells),
        far,
        top1,
        top3,
    )


def judge(found: Comparison) -> str:
    """Section 7's rules as ruled, one time class at a time. Worse: macro top-1 or
    top-3 more than a point down, a cell more than 2 points down, or the far
    positions more than 2 points down. Beats (D73, the only verdict that qualifies for
    replacing Maia-2): none of that, macro top-3 not below Maia-2's, and the lower end
    of the 95% interval of the macro top-1 difference above zero, so a gap that
    chance could have made is not a win. Anything else is within a point.
    """
    far_worse = found.far is not None and found.far < -FAR
    if (
        found.top1 < -POINT
        or found.top3 < -POINT
        or found.worst_cell < -CELL
        or far_worse
    ):
        return WORSE
    return BEATS if found.top1_interval.low > 0 and found.top3 >= 0 else WITHIN


class Target(NamedTuple):
    """Design section 6, for our model alone: macro top-1 of at least 48% and no rating
    group below 44%.
    """

    met: bool
    macro: float
    lowest: float


def target_of(ours: Summary) -> Target | None:
    if ours.macro is None:
        return None
    lowest = min(found.top1 for found in ours.cells.values())
    met = round(ours.macro.top1, 6) >= TARGET_MACRO and round(lowest, 6) >= TARGET_GROUP
    return Target(met, ours.macro.top1, lowest)
