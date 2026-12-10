from collections.abc import Sequence
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

from app.judging import MAIA_BUCKETS, bucket
from ml.settings import TIME_CLASSES

SEED = 20_261_210
MIN_PER_CELL = 10_000
STOCKFISH_PER_CELL = 500


class Picks(NamedTuple):
    rows: NDArray[np.int64]
    stockfish: NDArray[np.bool_]


def cells_of(
    time_classes: Sequence[str], mover_ratings: Sequence[int]
) -> NDArray[np.int64]:
    """The cell of each row: its time class and its mover's rating group, as one
    number from 0 to 21.
    """
    classes = {name: n for n, (name, _, _) in enumerate(TIME_CLASSES)}
    return np.array(
        [
            classes[c] * MAIA_BUCKETS + bucket(r)
            for c, r in zip(time_classes, mover_ratings, strict=True)
        ],
        np.int64,
    )


def pick(
    cells: NDArray[np.int64], per_cell: int | None, stockfish_per_cell: int
) -> Picks:
    """A fixed subsample for every model: each cell's rows in a seeded shuffle, the
    first `per_cell` of them, or all of them for `None`. The first
    `stockfish_per_cell` of those are the ones Stockfish plays too. The same rows
    come back for the same data, whatever else has run.
    """
    chosen: list[NDArray[np.int64]] = []
    engine: list[NDArray[np.int64]] = []
    for cell in np.unique(cells):
        members = np.flatnonzero(cells == cell)
        order = members[
            np.random.default_rng([SEED, int(cell)]).permutation(len(members))
        ]
        kept = order if per_cell is None else order[:per_cell]
        chosen.append(kept)
        engine.append(kept[:stockfish_per_cell])
    rows = np.sort(np.concatenate(chosen)) if chosen else np.zeros(0, np.int64)
    flags = np.isin(rows, np.concatenate(engine)) if engine else np.zeros(0, np.bool_)
    return Picks(rows, flags)
