import sys
from pathlib import Path

import pytest

from ml.data import Code, run
from ml.settings import Plan
from tests.frozen_support import write_frozen
from tests.pipeline_support import many_games, served

CODE = Code("a" * 64, "b" * 40)
LINUX_ONLY = pytest.mark.skipif(
    sys.platform != "linux", reason="data loader workers are tested where Colab runs"
)
DATA_PLAN = Plan(
    shard_games=60,
    chunk_games=20,
    chunk_cap=4,
    cell_target=1000,
    train_chunk_cap=4,
    train_cell_target=1000,
)


def build_data(
    tmp_path: Path,
    games: int = 230,
    plan: Plan = DATA_PLAN,
    max_shards: int | None = None,
) -> Path:
    """The data folder the data job writes, made from the test sample."""
    text = many_games(games)
    opener, source = served(text)
    folder = tmp_path / "data"
    run(
        plan,
        source,
        opener,
        folder,
        tmp_path / "disk",
        CODE,
        write_frozen(tmp_path / "frozen", text, plan, source),
        max_shards,
        log=lambda _: None,
    )
    return folder
