import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.engine import NODE_LIMIT
from app.weakness_tags import PHASE_VERSION
from scripts.reference_config import (
    CONFIDENCE,
    GROUP_EDGES,
    RESAMPLES,
    ROWS,
    SEED,
    SITE,
    TIME_CLASSES,
    TOLERANCE,
    WEIGHTS,
)
from scripts.reference_review import SEVERITIES, cutoffs_of

FORMAT_VERSION = 1


@dataclass(frozen=True)
class RowStats:
    games: int
    moves: int
    flagged: Mapping[str, int]
    rate: float | None
    low: float | None
    high: float | None
    within: bool


def weighted(counts: Sequence[int]) -> int:
    """3 points for a blunder, 2 for a mistake and 1 for an inaccuracy; `counts` is
    in `SEVERITIES` order.
    """
    return sum(WEIGHTS[name] * count for name, count in zip(SEVERITIES, counts))


def pooled_rate(moves: int, points: int) -> float | None:
    return None if moves == 0 else 100 * points / moves


def bootstrap_range(
    moves: Sequence[int],
    points: Sequence[int],
    seed: Sequence[int],
    resamples: int = RESAMPLES,
    confidence: float = CONFIDENCE,
) -> tuple[float, float] | None:
    """The middle `confidence` of the pooled rate when the games are drawn again
    with replacement, as many as there are, `resamples` times.
    """
    count = len(moves)
    seen = np.asarray(moves, dtype=np.int64)
    scored = np.asarray(points, dtype=np.int64)
    if count == 0 or seen.sum() == 0:
        return None
    picks = np.random.default_rng(list(seed)).integers(0, count, (resamples, count))
    moves_each = seen[picks].sum(axis=1)
    usable = moves_each > 0
    rates = 100 * scored[picks].sum(axis=1)[usable] / moves_each[usable]
    edge = (1 - confidence) / 2 * 100
    low, high = np.percentile(rates, [edge, 100 - edge])
    return float(low), float(high)


def within_tolerance(
    rate: float | None,
    low: float | None,
    high: float | None,
    tolerance: float = TOLERANCE,
) -> bool:
    """Condition 6: the whole range lies within the tolerance of the rate."""
    if rate is None or low is None or high is None:
        return False
    return rate * (1 - tolerance) <= low and high <= rate * (1 + tolerance)


def row_stats(
    records: Sequence[Mapping[str, Any]], row: str, seed: Sequence[int]
) -> RowStats:
    cells = [record["rows"][row] for record in records]
    moves = [cell[0] for cell in cells]
    points = [weighted(cell[1:]) for cell in cells]
    rate = pooled_rate(sum(moves), sum(points))
    found = bootstrap_range(moves, points, seed)
    low, high = found if found else (None, None)
    return RowStats(
        games=len(records),
        moves=sum(moves),
        flagged={
            name: sum(cell[1 + index] for cell in cells)
            for index, name in enumerate(SEVERITIES)
        },
        rate=rate,
        low=low,
        high=high,
        within=within_tolerance(rate, low, high),
    )


def finished(records: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The reviewed games, each key once, the last record of a key winning."""
    return [r for r in {r["key"]: r for r in records}.values() if "rows" in r]


def constants() -> dict[str, Any]:
    return {
        "format": FORMAT_VERSION,
        "site": SITE,
        "phase_version": PHASE_VERSION,
        "node_limit": NODE_LIMIT,
        "weights": dict(WEIGHTS),
        "group_edges": list(GROUP_EDGES),
        "time_classes": list(TIME_CLASSES),
        "confidence": CONFIDENCE,
        "tolerance": TOLERANCE,
        "rows": list(ROWS),
    }


def _cutoffs(group: int) -> dict[str, float | None]:
    cutoffs = cutoffs_of(group)
    return {
        "inaccuracy": cutoffs.inaccuracy,
        "mistake": cutoffs.mistake,
        "blunder": cutoffs.blunder,
    }


def build_output(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The shippable reference: the constants it was made with, and for every group and
    time class that has games, each row's counts, rate and range. Nothing here says
    which game, player, day or page any of it came from.
    """
    games = finished(records)
    cells = []
    for group in GROUP_EDGES[:-1]:
        for index, time_class in enumerate(TIME_CLASSES):
            mine = [
                r
                for r in games
                if r["group"] == group and r["time_class"] == time_class
            ]
            if not mine:
                continue
            rows = {
                row: row_stats(mine, row, (SEED, group, index, ROWS.index(row)))
                for row in ROWS
            }
            cells.append(
                {
                    "group": group,
                    "time_class": time_class,
                    "cutoffs": _cutoffs(group),
                    "games": len(mine),
                    "rows": {
                        row: {
                            "moves": stats.moves,
                            "flagged": dict(stats.flagged),
                            "rate": stats.rate,
                            "low": stats.low,
                            "high": stats.high,
                            "within": stats.within,
                        }
                        for row, stats in rows.items()
                    },
                }
            )
    return {**constants(), "cells": cells}


def check_constants(data: Mapping[str, Any]) -> list[str]:
    """What in a data file's constants differs from the code, one line for each."""
    now = constants()
    problems = [
        f"{name}: file has {data.get(name)!r}, code has {value!r}"
        for name, value in now.items()
        if data.get(name) != value
    ]
    for cell in data.get("cells", []):
        if cell.get("cutoffs") != _cutoffs(cell.get("group", 0)):
            problems.append(
                f"cutoffs of group {cell.get('group')} differ from the code"
            )
    return problems


def dumps(data: Mapping[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"
