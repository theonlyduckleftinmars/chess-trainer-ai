from pathlib import Path

from ml.data import Code, run
from ml.settings import Plan
from tests.pipeline_support import many_games, served

CODE = Code("a" * 64, "b" * 40)
DATA_PLAN = Plan(shard_games=60, chunk_games=20, chunk_cap=4, cell_target=1000)


def build_data(
    tmp_path: Path,
    games: int = 230,
    plan: Plan = DATA_PLAN,
    max_shards: int | None = None,
) -> Path:
    """The data folder the data job writes, made from the test sample."""
    opener, source = served(many_games(games))
    folder = tmp_path / "data"
    run(
        plan,
        source,
        opener,
        folder,
        tmp_path / "disk",
        CODE,
        max_shards,
        log=lambda _: None,
    )
    return folder
