import json
import shutil
from dataclasses import asdict, dataclass
from os import replace
from pathlib import Path

from ml.shard import Counts

VERSION = 2
READABLE = (1, 2)
TRAIN_FIELDS = (
    "train_chunk_cap",
    "frozen_card_sha256",
    "frozen_commit",
    "frozen_rows",
    "frozen_digests",
)
NAME = "manifest.json"


class ManifestError(Exception):
    pass


@dataclass(frozen=True)
class Manifest:
    version: int
    month: str
    source_bytes: int
    source_sha256: str
    zip_sha256: str
    commit: str
    shards: int
    games_read: int
    complete: bool
    first_game: str | None
    last_game: str | None
    files: dict[str, int]
    counts: Counts
    train_chunk_cap: int | None = None
    frozen_card_sha256: str | None = None
    frozen_commit: str | None = None
    frozen_rows: dict[str, int] | None = None
    frozen_digests: dict[str, str] | None = None


def merge_counts(first: Counts, second: Counts) -> Counts:
    merged: Counts = {}
    for name in first.keys() | second.keys():
        one, two = first.get(name, {}), second.get(name, {})
        merged[name] = {key: one.get(key, 0) + two.get(key, 0) for key in one | two}
    return merged


def publish(source: Path, destination: Path) -> None:
    """Copies a file from the VM disk to its place on Drive under a temporary name,
    then renames it, so a reader never finds half a file.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    shutil.copyfile(source, temporary)
    replace(temporary, destination)


def save(manifest: Manifest, work_dir: Path, out_dir: Path) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    local = work_dir / NAME
    local.write_text(json.dumps(asdict(manifest), indent=1, sort_keys=True) + "\n")
    publish(local, out_dir / NAME)


def load(out_dir: Path) -> Manifest | None:
    path = out_dir / NAME
    if not path.exists():
        return None
    try:
        manifest = Manifest(**json.loads(path.read_text()))
    except (TypeError, ValueError) as error:
        raise ManifestError("The manifest cannot be read") from error
    if manifest.version not in READABLE:
        raise ManifestError(f"The manifest is version {manifest.version}")
    if manifest.version == VERSION and any(
        getattr(manifest, name) is None for name in TRAIN_FIELDS
    ):
        raise ManifestError("The version 2 manifest lacks the train rule's fields")
    return manifest
