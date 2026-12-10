import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import torch
from torch import nn

import ml.train
from ml.config import Settings
from ml.data import Code, run
from ml.settings import Plan
from ml.tracking import AVERAGED, RAW, Progress
from ml.train import Metrics, Options, Trainer, train
from tests.frozen_support import write_frozen
from tests.pipeline_support import many_games, served

CODE = Code("a" * 64, "b" * 40)
SETTINGS = Settings(epochs=2, batch_size=16, warmup_steps=5, ema_decay=0.9)
TOP1 = {RAW: 0.3, AVERAGED: 0.35}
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


def go(
    data_dir: Path,
    tmp_path: Path,
    name: str = "run",
    settings: Settings = SETTINGS,
    code: Code = CODE,
    **options: Any,
) -> Progress:
    return train(
        settings,
        data_dir,
        tmp_path / name / "drive",
        tmp_path / name / "disk",
        code,
        Options(**{"workers": 0, **options}),
        log=lambda _: None,
    )


def read_run(tmp_path: Path, name: str = "run") -> dict[str, Any]:
    found: dict[str, Any] = json.loads(
        (tmp_path / name / "drive" / "run.json").read_text()
    )
    return found


def scripted(
    monkeypatch: pytest.MonkeyPatch, raw: Sequence[float], averaged: Sequence[float]
) -> None:
    """Validation that gives each epoch the next loss in the list for the raw weights
    and in the other for the averaged weights, and refuses any other model.
    """
    queues = {RAW: iter(raw), AVERAGED: iter(averaged)}

    def validate(trainer: Trainer, model: nn.Module, loader: object) -> Metrics:
        weights = RAW if model is trainer.model else AVERAGED
        assert weights == RAW or model is trainer.average.module
        return Metrics(next(queues[weights]), TOP1[weights])

    monkeypatch.setattr(ml.train, "evaluate", validate)


def same_tensors(first: Any, second: Any) -> bool:
    if isinstance(first, torch.Tensor):
        return torch.equal(first, second)
    if isinstance(first, dict):
        return first.keys() == second.keys() and all(
            same_tensors(first[k], second[k]) for k in first
        )
    if isinstance(first, list | tuple):
        return len(first) == len(second) and all(
            same_tensors(a, b) for a, b in zip(first, second, strict=True)
        )
    return bool(first == second)
