import hashlib
from collections.abc import Sequence
from typing import NamedTuple

import pyarrow as pa

from app.history_encoding import HISTORY_MOVES
from ml.settings import (
    SPLIT_MODULUS,
    TEST_REMAINDER,
    VALIDATION_REMAINDER,
)

Bands = Sequence[tuple[str, int, int | None]]


class Row(NamedTuple):
    fen: str
    move: str
    mover_rating: int
    opponent_rating: int
    clock: float
    time_class: str
    half_move: int
    game_hash: str
    history: str
    history_captures: int


SCHEMA = pa.schema(
    [
        ("fen", pa.string()),
        ("move", pa.string()),
        ("mover_rating", pa.int16()),
        ("opponent_rating", pa.int16()),
        ("clock", pa.float32()),
        ("time_class", pa.string()),
        ("half_move", pa.int16()),
        ("game_hash", pa.string()),
        ("history", pa.string()),
        ("history_captures", pa.uint8()),
    ]
)


def history_fields(played: Sequence[tuple[str, bool]]) -> tuple[str, int]:
    """The last 8 moves played (UCI text and capture mark, oldest first) as a row's
    `history` and `history_captures`, whose bit i marks the i-th of those moves. Fewer
    than 8 is an error: a row never starts before half-move 11.
    """
    window = played[-HISTORY_MOVES:]
    if len(window) != HISTORY_MOVES:
        raise ValueError(
            f"A position has {len(window)} earlier moves, not {HISTORY_MOVES}"
        )
    return (
        " ".join(uci for uci, _ in window),
        sum(captured << bit for bit, (_, captured) in enumerate(window)),
    )


def _digest(game_id: str) -> bytes:
    return hashlib.sha256(game_id.encode()).digest()


def game_hash(game_id: str) -> str:
    return _digest(game_id).hex()[:16]


def split_of(game_id: str) -> str:
    remainder = int.from_bytes(_digest(game_id), "big") % SPLIT_MODULUS
    if remainder == VALIDATION_REMAINDER:
        return "validation"
    return "test" if remainder == TEST_REMAINDER else "train"


def cell_key(time_class: str, group: int) -> str:
    return f"{time_class}/{group}"


def band(value: float, bands: Bands) -> str:
    return next(label for label, _, high in bands if high is None or value < high)


def table_of(rows: Sequence[Row]) -> pa.Table:
    columns = [
        pa.array([row[index] for row in rows], type=field.type)
        for index, field in enumerate(SCHEMA)
    ]
    return pa.Table.from_arrays(columns, schema=SCHEMA)
