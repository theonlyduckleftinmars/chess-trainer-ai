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
from ml.settings import TIME_CLASSES

COLUMNS = ["fen", "move", "mover_rating", "opponent_rating", "time_class"]


class DataError(Exception):
    pass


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


def _widen(table: pa.Table) -> pa.Table:
    """The `fen` text with 64-bit offsets, so one chunk can hold more than 2 GiB."""
    at = table.schema.get_field_index("fen")
    return table.cast(table.schema.set(at, pa.field("fen", pa.large_string())))


def read_shards(files: Sequence[Path]) -> pa.Table:
    """One chunk per column. Looking rows up in a table of many chunks joins them all
    first, a copy of the whole table for every batch.
    """
    table = pa.concat_tables(
        [_widen(pq.read_table(f, columns=COLUMNS)) for f in files]
    ).combine_chunks()
    pa.default_memory_pool().release_unused()
    return table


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
    return np.random.default_rng([seed, epoch]).permutation(rows).astype(np.int64)


class BatchSource(Dataset[Batch]):
    """Item `n` is the `n`th batch of `order`, encoded when asked for. Encoding is the
    slow part of training, so it happens here, where data loader workers can share it.
    """

    def __init__(
        self,
        table: pa.Table,
        order: NDArray[np.int64],
        batch_size: int,
        drop_last: bool,
    ) -> None:
        self._table = table
        self._order = order
        self._batch_size = batch_size
        whole, rest = divmod(len(order), batch_size)
        self._count = whole + (1 if rest and not drop_last else 0)

    def __len__(self) -> int:
        return self._count

    def __getitem__(self, n: int) -> Batch:
        start = n * self._batch_size
        numbers = self._order[start : start + self._batch_size]
        rows = self._table.take(pa.array(numbers)).to_pydict()
        return encode_rows(rows, numbers.tolist())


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
