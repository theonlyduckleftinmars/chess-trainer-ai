import json
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest
import torch

from ml.config import Settings
from ml.model import ARCHITECTURES, Architecture, MoveNet

BACKEND = Path(__file__).resolve().parents[2]
FIXTURE_PATH = BACKEND / "tests" / "fixtures" / "maia2_reference.json"
REFERENCE: dict[str, Any] = json.loads(FIXTURE_PATH.read_text())


@pytest.fixture(scope="module")
def tiny_architecture() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(ARCHITECTURES, "a", Architecture(1, 8))
        yield


def tiny_model(seed: int = 0) -> MoveNet:
    """A small model that has seen some boards, so its batch norm statistics are not
    the untouched defaults and eval mode differs from train mode.
    """
    torch.manual_seed(seed)
    model = MoveNet(ARCHITECTURES["a"], Settings().embedding_size)
    boards = (torch.rand(32, 18, 8, 8) > 0.8).float()
    buckets = torch.randint(0, 11, (32,))
    model(boards, buckets, buckets.flip(0), torch.randint(0, 2, (32,)))
    return model.eval()


def checkpoint_payload(model: MoveNet) -> dict[str, Any]:
    return {
        "model": model.state_dict(),
        "settings": asdict(Settings()),
        "epoch": 2,
        "validation_loss": 2.5,
        "validation_top1": 0.4,
    }


def write_checkpoint(path: Path, seed: int = 0) -> Path:
    torch.save(checkpoint_payload(tiny_model(seed)), path)
    return path
