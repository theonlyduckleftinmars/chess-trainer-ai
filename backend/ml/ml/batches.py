import functools
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import chess
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import torch
from numpy.typing import NDArray
from torch.utils.data import DataLoader, Dataset

from app.judging import bucket
from app.maia_encoding import (
    PLANES,
    VOCABULARY_SIZE,
    Encoded,
    encode,
    mirror_move,
    vocabulary,
)
from ml.folder import DataError
from ml.settings import TIME_CLASSES

COLUMNS = ["fen", "move", "mover_rating", "opponent_rating", "time_class"]


class RowError(DataError):
    pass


class LabelError(RowError):
    pass


class Batch(NamedTuple):
    boards: torch.Tensor
    elo_self: torch.Tensor
    elo_oppo: torch.Tensor
    time_class: torch.Tensor
    legal: torch.Tensor
    labels: torch.Tensor


@functools.cache
def _move_index() -> dict[str, int]:
    return {move: n for n, move in enumerate(vocabulary())}


class Shards:
    """Every shard as its own table, so no copy of all the rows is ever made. Row `n` of
    the split is row `n - starts[k]` of shard `k`.
    """

    def __init__(self, tables: Sequence[pa.Table]) -> None:
        self.tables = tuple(tables)
        self._starts = np.cumsum([0, *(t.num_rows for t in tables)], dtype=np.int64)

    @property
    def num_rows(self) -> int:
        return int(self._starts[-1])

    def take(self, numbers: NDArray[np.int64]) -> dict[str, list[Any]]:
        """The rows `numbers` name, in that order. Each shard is asked once for its own
        rows, and the joined rows are put back in the order asked for.
        """
        shard = np.searchsorted(self._starts, numbers, side="right") - 1
        grouped = np.argsort(shard, kind="stable")
        cuts = np.searchsorted(shard[grouped], np.arange(len(self.tables) + 1))
        parts = [
            table.take(pa.array(numbers[grouped[low:high]] - start))
            for table, start, low, high in zip(
                self.tables, self._starts[:-1], cuts[:-1], cuts[1:], strict=True
            )
            if high > low
        ]
        if sum(part.num_rows for part in parts) != len(numbers):
            raise IndexError("A row number is outside the shards")
        joined = pa.concat_tables(parts) if parts else self.tables[0].slice(0, 0)
        return dict(joined.take(pa.array(np.argsort(grouped))).to_pydict())


def read_shards(files: Sequence[Path]) -> Shards:
    """One chunk per column in each shard. Looking rows up in a table of many chunks
    joins them all first, a copy of the whole table for every batch.
    """
    shards = Shards([pq.read_table(f, columns=COLUMNS).combine_chunks() for f in files])
    pa.default_memory_pool().release_unused()
    return shards


def _position(fen: str, number: int) -> Encoded:
    try:
        return encode(chess.Board(fen))
    except ValueError:
        raise RowError(f"Row {number}: the position cannot be read") from None


def _label(move: str, mirrored: bool) -> int | None:
    try:
        return _move_index().get(mirror_move(move) if mirrored else move)
    except (ValueError, IndexError, TypeError):
        return None


def _column(
    values: Sequence[Any],
    numbers: Sequence[int],
    convert: Callable[[Any], int],
    what: str,
) -> list[int]:
    converted = []
    for value, number in zip(values, numbers, strict=True):
        try:
            converted.append(convert(value))
        except (KeyError, TypeError):
            raise RowError(f"Row {number}: the {what} cannot be read") from None
    return converted


def encode_rows(rows: Mapping[str, Sequence[Any]], numbers: Sequence[int]) -> Batch:
    """Boards, ratings and labels for rows of the data folder. `numbers` are the rows'
    places in their split, for error messages that never show a position.
    """
    classes = {name: n for n, (name, _, _) in enumerate(TIME_CLASSES)}
    count = len(numbers)
    boards = np.zeros((count, PLANES, 8, 8), np.float32)
    legal = np.zeros((count, VOCABULARY_SIZE), np.bool_)
    labels = np.zeros(count, np.int64)
    for n, (fen, move, number) in enumerate(
        zip(rows["fen"], rows["move"], numbers, strict=True)
    ):
        encoded = _position(fen, number)
        boards[n] = encoded.planes
        legal[n, encoded.legal] = True
        label = _label(move, encoded.mirrored)
        if label is None or not legal[n, label]:
            raise LabelError(f"Row {number}: the move is not legal in its position")
        labels[n] = label
    return Batch(
        torch.from_numpy(boards),
        torch.tensor(_column(rows["mover_rating"], numbers, bucket, "rating")),
        torch.tensor(_column(rows["opponent_rating"], numbers, bucket, "rating")),
        torch.tensor(
            _column(rows["time_class"], numbers, classes.__getitem__, "time class")
        ),
        torch.from_numpy(legal),
        torch.from_numpy(labels),
    )


def epoch_order(rows: int, seed: int, epoch: int) -> NDArray[np.int64]:
    order = np.random.default_rng([seed, epoch]).permutation(rows)
    return order.astype(np.int64, copy=False)


class BatchSource(Dataset[Batch]):
    """Item `n` is the `n`th batch of `order`, encoded when asked for. Encoding is the
    slow part of training, so it happens here, where data loader workers can share it.
    """

    def __init__(
        self,
        shards: Shards,
        order: NDArray[np.int64],
        batch_size: int,
        drop_last: bool,
    ) -> None:
        self._shards = shards
        self._order = order
        self._batch_size = batch_size
        whole, rest = divmod(len(order), batch_size)
        self._count = whole + (1 if rest and not drop_last else 0)

    def __len__(self) -> int:
        return self._count

    def __getitem__(self, n: int) -> Batch:
        start = n * self._batch_size
        numbers = self._order[start : start + self._batch_size]
        return encode_rows(self._shards.take(numbers), numbers.tolist())


def loader_of(
    source: BatchSource, start: int, workers: int, pin: bool
) -> DataLoader[Batch]:
    return DataLoader(
        source,
        batch_size=None,
        sampler=range(start, len(source)),
        num_workers=workers,
        pin_memory=pin,
        multiprocessing_context="fork" if workers and sys.platform == "linux" else None,
    )
