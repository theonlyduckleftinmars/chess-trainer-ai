import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ml.folder import DataError, finished
from ml.lichess import Source
from ml.manifest import ManifestError
from ml.rows import SCHEMA
from ml.settings import SPLITS

FIELDS = SCHEMA.names[:8]
FROZEN_SPLITS = ("validation", "test")


def _digest(table: pa.Table) -> str:
    return hashlib.sha256(repr(table.to_pylist()).encode()).hexdigest()


def _disjoint(number: int, tables: Mapping[str, pa.Table]) -> None:
    keys = {
        split: tables[split].column("game_hash").combine_chunks() for split in SPLITS
    }
    for first, second in combinations(SPLITS, 2):
        if pc.any(pc.is_in(keys[first], value_set=keys[second])).as_py():
            raise DataError(f"A game is in both {first} and {second} in shard {number}")


@dataclass(frozen=True)
class Frozen:
    """The D86 folder: the validation and test rows every shard must reproduce."""

    folder: Path
    card_sha256: str
    commit: str
    shards: int
    rows: dict[str, int]

    def check(self, number: int, tables: Mapping[str, pa.Table]) -> dict[str, str]:
        """Before shard `number` is published: its validation and test rows must equal
        D86's, on D86's 8 fields, and no game may sit in two splits. Returns a SHA-256
        of each of those shards. A failure names the split and the shard, nothing else.
        """
        if number >= self.shards:
            raise DataError(f"The frozen folder has no shard {number}")
        digests: dict[str, str] = {}
        for split in FROZEN_SPLITS:
            name = f"{split}/shard-{number:05d}"
            try:
                old = pq.read_table(self.folder / f"{name}.parquet").select(FIELDS)
            except (OSError, KeyError, pa.ArrowException) as error:
                raise DataError(
                    f"The frozen {split} shard {number} cannot be read"
                ) from error
            new = tables[split].select(FIELDS)
            if not old.equals(new):
                raise DataError(f"The {split} shard {number} differs from D86's")
            digests[name] = _digest(new)
        _disjoint(number, tables)
        return digests

    def check_end(self, shards: int) -> None:
        if shards != self.shards:
            raise DataError(
                f"The frozen folder holds {self.shards} shards and this one {shards}"
            )


def open_frozen(folder: Path, source: Source) -> Frozen:
    """The `--frozen-from` folder, if it is the finished job over the same file."""
    try:
        manifest, card = finished(folder)
    except (DataError, ManifestError) as error:
        raise DataError(f"The frozen folder is refused: {error}") from error
    if (manifest.month, manifest.source_bytes, manifest.source_sha256) != (
        source.month,
        source.size,
        source.sha256,
    ):
        raise DataError("The frozen folder was made from another month or file")
    rows = {
        split: sum(
            n for name, n in manifest.files.items() if name.startswith(split + "/")
        )
        for split in SPLITS
    }
    return Frozen(
        folder, hashlib.sha256(card).hexdigest(), manifest.commit, manifest.shards, rows
    )
