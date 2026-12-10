import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple

import numpy as np
from numpy.typing import NDArray

from ml.evaluate import Scored
from ml.interval import Interval, paired_interval
from ml.report import group_label, interval_text, pct
from ml.scoring import Metrics, banded, labels_of, summarize
from ml.settings import HALF_MOVE_BANDS

Field = Literal["top1", "top3"]

TITLE = "Chess Coach validation scoring"
INTRO = (
    "This is the validation split. It is not the test split, and nothing here is a",
    "verdict. It scores Maia-2 and one export on the same validation positions, to",
    "compare candidates while they are being chosen. It decides nothing about",
    "replacing Maia-2.",
)
GUARDS = (
    "Using these numbers (D99)",
    "  - The test split is not read here and stays sealed until its one final scoring.",
    "  - One validation scoring per finished training run, of the best.pt that",
    "    training chose by validation loss. Log every result in the plan with the",
    "    checkpoint hash above, the ones that lose too.",
    "  - Maia-2's answers here never become training input: no label, loss weight,",
    "    sampling rule or stopping rule may come from its per-position results.",
    "  - A difference inside its own interval is not a reason to change the design.",
    "  - Validation and the test split share the training month, so an advantage that",
    "    only holds for that month looks the same in both. Only a later month could",
    "    check it, and that is the owner's call.",
)


class Line(NamedTuple):
    """One row of a table: both models' hit rate and the paired difference, ours minus
    Maia-2, in points, with its 95% interval.
    """

    label: str
    n: int
    ours: float
    maia: float
    interval: Interval


@dataclass(frozen=True)
class ClassResult:
    name: str
    positions: int
    groups: int
    top1: Line
    top3: Line
    far: Line | None
    by_group: list[Line]
    by_band: list[Line]

    def lines(self) -> list[Line]:
        return [self.top1, self.top3, *self.by_group, *self.by_band] + (
            [] if self.far is None else [self.far]
        )


def _interval(
    part: Scored, field: Field, mask: NDArray[np.bool_], groups: NDArray[np.int64]
) -> Interval:
    return paired_interval(
        getattr(part.ours, field)[mask],
        getattr(part.maia, field)[mask],
        groups[mask],
        part.games[mask],
    )


def _pair(
    label: str, ours: Metrics, maia: Metrics, field: Field, interval: Interval
) -> Line:
    return Line(label, ours.n, getattr(ours, field), getattr(maia, field), interval)


def _bands(part: Scored) -> list[Line]:
    values = part.rows["half_move"]
    labels = labels_of(values, HALF_MOVE_BANDS)
    theirs = banded(part.maia, values, HALF_MOVE_BANDS)
    pooled = np.zeros(len(labels), np.int64)
    return [
        _pair(
            label,
            found,
            theirs[label],
            "top1",
            _interval(part, "top1", labels == label, pooled),
        )
        for label, found in banded(part.ours, values, HALF_MOVE_BANDS).items()
    ]


def class_result(part: Scored) -> ClassResult:
    """One time class, every interval from `paired_interval` on that class's arrays,
    with the game as the unit within each rating group. A rating group's interval is
    on its positions alone and a half-move band's on the band's positions pooled over
    the groups, as `banded` pools them.
    """
    ours, maia = summarize(part.ours, part.groups), summarize(part.maia, part.groups)
    if ours.macro is None or maia.macro is None:
        raise ValueError("There are no positions to compare")
    groups = part.groups.bucket
    everyone = np.ones(len(groups), np.bool_)
    far = None
    if ours.far_macro is not None and maia.far_macro is not None:
        far = _pair(
            "far positions, macro top-1",
            ours.far_macro,
            maia.far_macro,
            "top1",
            _interval(part, "top1", part.groups.far, groups),
        )
    return ClassResult(
        part.name,
        len(groups),
        len(ours.cells),
        _pair(
            "macro top-1",
            ours.macro,
            maia.macro,
            "top1",
            _interval(part, "top1", everyone, groups),
        ),
        _pair(
            "macro top-3",
            ours.macro,
            maia.macro,
            "top3",
            _interval(part, "top3", everyone, groups),
        ),
        far,
        [
            _pair(
                group_label(number),
                found,
                maia.cells[number],
                "top1",
                _interval(part, "top1", groups == number, groups),
            )
            for number, found in ours.cells.items()
        ],
        _bands(part),
    )


def _head(first: str) -> str:
    return (
        f"  {first:<27} {'n':>7}   {'ours':>6}   {'Maia-2':>6}   {'diff':>6}"
        "   95% interval of the diff"
    )


def _row(found: Line) -> str:
    return (
        f"  {found.label:<27} {found.n:>7}   {pct(found.ours)}   {pct(found.maia)}"
        f"   {found.interval.difference:+6.2f}   {interval_text(found.interval)}"
    )


def _table(title: str, first: str, rows: Sequence[str]) -> list[str]:
    return [title, _head(first), *rows]


def _class_lines(result: ClassResult) -> list[str]:
    lowest = min(result.by_group, key=lambda found: found.interval.difference)
    quantities = [
        _row(result.top1),
        _row(result.top3),
        "  far positions, macro top-1: no such positions"
        if result.far is None
        else _row(result.far),
        _row(lowest._replace(label=f"lowest group, {lowest.label}")),
    ]
    lines = [
        f"== {result.name}: {result.positions} positions, "
        f"{result.groups} of 11 rating groups ==",
        "",
    ]
    lines += _table(
        "D84's quantities (hit rates in %, differences in points)", "", quantities
    )
    lines += [""] + _table(
        "Top-1 by the mover's rating group",
        "group",
        [_row(found) for found in result.by_group],
    )
    lines += [""] + _table(
        "Top-1 by half-move band (positions pooled over the rating groups)",
        "band",
        [_row(found) for found in result.by_band],
    )
    return lines


def _finite(found: Interval) -> bool:
    return math.isfinite(found.low) and math.isfinite(found.high)


def _count_line(results: Sequence[ClassResult]) -> str:
    count = sum(_finite(line.interval) for r in results for line in r.lines())
    return (
        f"This report prints {count} intervals, each a 95% interval. About 1 in 20 "
        "excludes zero by chance alone, so with this many, one or two doing so means "
        "nothing. Only the two macro top-1 intervals, one per time class, are D84's "
        "statistic."
    )


def _overall_lines(results: Sequence[ClassResult]) -> list[str]:
    cells = [line for result in results for line in result.by_group]
    ours = sum(line.ours for line in cells) / len(cells)
    maia = sum(line.maia for line in cells) / len(cells)
    return [
        f"Overall top-1: the macro over the {len(cells)} cells (rating group by time "
        "class). Not a D84 quantity, which is judged per time class. No interval.",
        f"  ours {pct(ours)} %   Maia-2 {pct(maia)} %   "
        f"diff {100 * (ours - maia):+.2f}",
    ]


def render(facts: Sequence[tuple[str, str]], results: Sequence[ClassResult]) -> str:
    lines = [TITLE, *INTRO, ""]
    lines += [f"{key}: {value}" for key, value in facts] + [""]
    lines += [_count_line(results), ""]
    for result in results:
        lines += _class_lines(result) + [""]
    lines += _overall_lines(results) + [""] + [*GUARDS]
    return "\n".join(lines) + "\n"
