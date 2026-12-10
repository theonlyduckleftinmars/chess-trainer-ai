import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

import chess
import numpy as np
from numpy.typing import NDArray

from app.judging import MAIA_BUCKETS, bucket
from app.maia_encoding import Encoded, encode, top_moves
from ml.onnx_runtime import Infer
from ml.rows import Bands, band

BATCH = 256
FLOOR = 1e-12
FAR_APART = 2
TOP = 3


LOG_SECONDS = 30.0


class ScoringError(Exception):
    pass


@dataclass(frozen=True)
class Progress:
    """Where to say how far a job has come: a line every `every` seconds with the
    rate and the time left, so a run that will not fit a session shows it early.
    `before` is how many positions were done in an earlier session: they count as done
    but not toward the rate.
    """

    log: Callable[[str], None]
    label: str
    clock: Callable[[], float] = time.monotonic
    every: float = LOG_SECONDS
    before: int = 0


class Scores(NamedTuple):
    """One entry per position: whether the played move was the model's first choice,
    among its first three, and the log-loss of its chance (in nats).
    """

    top1: NDArray[np.bool_]
    top3: NDArray[np.bool_]
    loss: NDArray[np.float64]

    def select(self, mask: NDArray[np.bool_]) -> "Scores":
        return Scores(self.top1[mask], self.top3[mask], self.loss[mask])


class Groups(NamedTuple):
    bucket: NDArray[np.int64]
    far: NDArray[np.bool_]

    def select(self, mask: NDArray[np.bool_]) -> "Groups":
        return Groups(self.bucket[mask], self.far[mask])


class Metrics(NamedTuple):
    n: int
    top1: float
    top3: float
    loss: float


class Summary(NamedTuple):
    """Scores by the mover's rating group, for every position and for the positions
    where the opponent's group is `FAR_APART` or more away, with the macro average over
    the groups that have positions.
    """

    cells: dict[int, Metrics]
    far: dict[int, Metrics]
    macro: Metrics | None
    far_macro: Metrics | None


def groups_of(rows: Mapping[str, Sequence[Any]]) -> Groups:
    mover = np.array([bucket(r) for r in rows["mover_rating"]], np.int64)
    opponent = np.array([bucket(r) for r in rows["opponent_rating"]], np.int64)
    return Groups(mover, np.abs(mover - opponent) >= FAR_APART)


def _said(
    progress: Progress, done: int, count: int, started: float, now: float
) -> None:
    rate = (done - progress.before) / max(now - started, 1e-9)
    left = math.ceil((count - done) / rate / 60)
    progress.log(
        f"{progress.label}: {done} of {count} positions, {rate:.1f} per second, "
        f"about {left} min left"
    )


def report(
    progress: Progress, done: int, count: int, started: float, last: float
) -> float:
    now = progress.clock()
    if done == count:
        seconds = f"{now - started:.0f} seconds"
        part = f", the last {count - progress.before}" if progress.before else ""
        progress.log(f"{progress.label}: all {count} positions{part} in {seconds}")
    elif now - last >= progress.every:
        _said(progress, done, count, started, now)
        return now
    return last


def _encoded(rows: Mapping[str, Sequence[Any]], numbers: range) -> list[Encoded]:
    found = []
    for n in numbers:
        try:
            found.append(encode(chess.Board(rows["fen"][n])))
        except (ValueError, TypeError):
            raise ScoringError(f"Row {n}: the position cannot be read") from None
    return found


def _outcome(
    found: Encoded, logits: NDArray[np.float32], played: str, number: int
) -> tuple[bool, bool, float]:
    try:
        ranked = top_moves(found, logits, found.legal.size)
    except ValueError as error:
        raise ScoringError(f"Row {number}: the position has no move") from error
    names = [move for move, _ in ranked]
    if played not in names:
        raise ScoringError(f"Row {number}: the move is not legal in its position")
    rank = names.index(played)
    return rank == 0, rank < TOP, -math.log(max(ranked[rank][1], FLOOR))


def score_rows(
    infer: Infer,
    rows: Mapping[str, Sequence[Any]],
    batch: int = BATCH,
    progress: Progress | None = None,
) -> Scores:
    """The one scoring function, for our files and for Maia-2's. Positions go through
    `app.maia_encoding` and the model's answer is read over the legal moves only, with
    ties broken the same way for every model. Errors name a row by its number only.
    """
    count = len(rows["fen"])
    top1 = np.zeros(count, np.bool_)
    top3 = np.zeros(count, np.bool_)
    loss = np.zeros(count, np.float64)
    own = np.array([bucket(r) for r in rows["mover_rating"]], np.int64)
    other = np.array([bucket(r) for r in rows["opponent_rating"]], np.int64)
    started = last = progress.clock() if progress else 0.0
    for start in range(0, count, batch):
        numbers = range(start, min(start + batch, count))
        encoded = _encoded(rows, numbers)
        logits = infer(
            np.stack([e.planes for e in encoded]),
            own[numbers.start : numbers.stop],
            other[numbers.start : numbers.stop],
        )
        for n, found, row in zip(numbers, encoded, logits, strict=True):
            top1[n], top3[n], loss[n] = _outcome(found, row, rows["move"][n], n)
        if progress is not None:
            last = report(progress, numbers.stop, count, started, last)
    return Scores(top1, top3, loss)


def metrics(scores: Scores, mask: NDArray[np.bool_]) -> Metrics | None:
    count = int(mask.sum())
    if count == 0:
        return None
    return Metrics(
        count,
        float(scores.top1[mask].mean()),
        float(scores.top3[mask].mean()),
        float(scores.loss[mask].mean()),
    )


def _macro(cells: dict[int, Metrics]) -> Metrics | None:
    if not cells:
        return None
    parts = list(cells.values())
    return Metrics(
        sum(m.n for m in parts),
        sum(m.top1 for m in parts) / len(parts),
        sum(m.top3 for m in parts) / len(parts),
        sum(m.loss for m in parts) / len(parts),
    )


def summarize(scores: Scores, groups: Groups) -> Summary:
    cells: dict[int, Metrics] = {}
    far: dict[int, Metrics] = {}
    for number in range(MAIA_BUCKETS):
        mine = groups.bucket == number
        for into, mask in ((cells, mine), (far, mine & groups.far)):
            found = metrics(scores, mask)
            if found is not None:
                into[number] = found
    return Summary(cells, far, _macro(cells), _macro(far))


def labels_of(values: Sequence[float], bands: Bands) -> NDArray[np.str_]:
    return np.array([band(value, bands) for value in values], dtype=str)


def banded(scores: Scores, values: Sequence[float], bands: Bands) -> dict[str, Metrics]:
    """Positions pooled by the band their value falls in (half-move number or clock),
    in the order of `bands`, leaving out the bands without positions.
    """
    labels = labels_of(values, bands)
    found = {}
    for label, _, _ in bands:
        pooled = metrics(scores, labels == label)
        if pooled is not None:
            found[label] = pooled
    return found
