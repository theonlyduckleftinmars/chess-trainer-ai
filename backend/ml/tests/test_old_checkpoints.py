import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import torch

from ml.checkpoint import load_file
from ml.export import build_model, export
from ml.export_record import read_record
from ml.model import parameter_count
from tests.eval_support import FIXTURE_PATH
from tests.training_support import CODE

STATE_KEYS = json.loads(
    (Path(__file__).parent / "fixtures" / "state_keys.json").read_text()
)
OLD_SETTINGS = {
    "plan": "b",
    "epochs": 3,
    "batch_size": 1024,
    "embedding_size": 6,
    "learning_rate": 1e-3,
    "weight_decay": 1e-2,
    "warmup_steps": 1000,
    "seed": 20_261_209,
}


@pytest.fixture(autouse=True)
def two_threads() -> Iterator[None]:
    before = torch.get_num_threads()
    torch.set_num_threads(2)
    yield
    torch.set_num_threads(before)


def old_state(plan: str) -> dict[str, torch.Tensor]:
    generator = torch.Generator().manual_seed(0)
    state = {}
    for key, (shape, _) in STATE_KEYS[plan].items():
        kind = key.rsplit(".", 1)[-1]
        if kind == "num_batches_tracked":
            state[key] = torch.zeros(shape, dtype=torch.long)
        elif kind == "running_var" or (kind == "weight" and len(shape) == 1):
            state[key] = torch.ones(shape)
        elif kind in ("running_mean", "bias"):
            state[key] = torch.zeros(shape)
        else:
            state[key] = torch.randn(shape, generator=generator) * 0.02
    return state


def old_best(path: Path) -> Path:
    """A best.pt as plan B's run wrote it, from the state-dict names the code had
    before the gate and the wide head, pinned in fixtures/state_keys.json.
    """
    payload = {
        "model": old_state("b"),
        "settings": OLD_SETTINGS,
        "epoch": 3,
        "validation_loss": 2.1,
        "validation_top1": 0.5,
    }
    torch.save(payload, path)
    return path


def test_a_best_model_from_plan_b_before_the_gate_still_loads(tmp_path: Path) -> None:
    payload = load_file(old_best(tmp_path / "best.pt"))

    model = build_model(payload)

    assert parameter_count(model) == 3_961_592
    assert not model.training


def test_a_best_model_from_plan_b_before_the_gate_still_exports_and_passes_parity(
    tmp_path: Path,
) -> None:
    out = tmp_path / "drive"

    export(
        old_best(tmp_path / "best.pt"),
        FIXTURE_PATH,
        out,
        tmp_path / "disk",
        CODE,
        log=lambda _: None,
    )

    record = read_record(out)
    assert record["checkpoint"]["parameters"] == 3_961_592
    assert all(entry["passed"] for entry in record["parity"].values())
