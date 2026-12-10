from collections.abc import Callable
from pathlib import Path

import pyarrow.parquet as pq

from ml.data import Code, run
from ml.lichess import ByteSource, Source
from ml.manifest import Manifest
from ml.settings import SPLITS, Plan
from tests.frozen_support import write_frozen
from tests.pipeline_support import many_games, served

PLAN = Plan(
    shard_games=60,
    chunk_games=20,
    chunk_cap=4,
    cell_target=1000,
    train_chunk_cap=20,
    train_cell_target=5000,
)
CODE = Code("a" * 64, "b" * 40)
TEXT = many_games(230)


def job(
    tmp_path: Path,
    name: str = "run",
    text: str = TEXT,
    max_shards: int | None = None,
    plan: Plan = PLAN,
    code: Code = CODE,
    served_as: tuple[Callable[[], ByteSource], Source] | None = None,
) -> Manifest:
    opener, source = served_as or served(text)
    frozen = tmp_path / name / "frozen"
    if not frozen.exists():
        write_frozen(frozen, text, plan, source)
    return run(
        plan,
        source,
        opener,
        drive_of(tmp_path, name),
        tmp_path / name / "disk",
        code,
        frozen,
        max_shards,
        log=lambda _: None,
    )


def drive_of(tmp_path: Path, name: str = "run") -> Path:
    return tmp_path / name / "drive"


def rows_of(directory: Path) -> dict[str, list[dict[str, object]]]:
    found: dict[str, list[dict[str, object]]] = {}
    for split in SPLITS:
        files = sorted((directory / "drive" / split).glob("shard-*.parquet"))
        found[split] = [row for f in files for row in pq.read_table(f).to_pylist()]
    return found
