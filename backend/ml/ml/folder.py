import hashlib
import re
from pathlib import Path
from typing import NamedTuple

import pyarrow.parquet as pq

from ml.batches import DataError
from ml.manifest import load

CARD = "data_card.txt"
TRAINING_SPLITS = ("train", "validation")
SHARD_NAME = re.compile(r"(train|validation|test)/shard-\d{5}\.parquet")


class DataFolder(NamedTuple):
    card_sha256: str
    train: list[Path]
    validation: list[Path]


def _says_complete(card: str) -> bool:
    status = next((n for n in card.splitlines() if n.startswith("Status:")), "")
    return status.removeprefix("Status:").strip().startswith("COMPLETE")


def _rows(path: Path) -> int:
    rows: int = pq.ParquetFile(path).metadata.num_rows
    return rows


def check_folder(data_dir: Path) -> DataFolder:
    """Training starts only from a finished data job whose files are all there. Every
    train and validation shard the manifest lists must hold the rows it records. The
    test shards are only looked for, never opened.
    """
    manifest = load(data_dir)
    if manifest is None:
        raise DataError("The data folder has no manifest")
    card = data_dir / CARD
    if not card.is_file():
        raise DataError("The data folder has no data card")
    text = card.read_bytes()
    if not manifest.complete or not _says_complete(text.decode()):
        raise DataError("The data card says PARTIAL. Run the data job to the end")
    listed: dict[str, list[Path]] = {split: [] for split in TRAINING_SPLITS}
    for name, rows in sorted(manifest.files.items()):
        found = SHARD_NAME.fullmatch(name)
        if found is None:
            raise DataError("The manifest lists a file that is not a shard")
        path = data_dir / name
        if not path.is_file():
            raise DataError(f"The shard {name} is missing")
        if found.group(1) in listed:
            if _rows(path) != rows:
                raise DataError(f"The shard {name} does not hold {rows} rows")
            listed[found.group(1)].append(path)
    for split, files in listed.items():
        if not files:
            raise DataError(f"The manifest lists no {split} shards")
        if set((data_dir / split).glob("shard-*.parquet")) != set(files):
            raise DataError(f"The {split} folder holds shards the manifest lacks")
    return DataFolder(
        hashlib.sha256(text).hexdigest(), listed["train"], listed["validation"]
    )
