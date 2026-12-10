import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import torch
from torch import nn

from ml.average import averaged_copy
from ml.checkpoint import load_file, load_latest
from ml.checkpoint import save_file as real_save_file
from ml.config import Settings
from ml.export import export
from ml.export_record import read_record
from ml.model import ARCHITECTURES, Architecture, MoveNet, parameter_count
from ml.tracking import AVERAGED, RAW
from ml.train import Options, train
from tests.eval_support import FIXTURE_PATH
from tests.training_support import (
    CODE,
    SETTINGS,
    TOP1,
    build_data,
    go,
    read_run,
    same_tensors,
    scripted,
)


@pytest.fixture(autouse=True)
def two_threads() -> Iterator[None]:
    before = torch.get_num_threads()
    torch.set_num_threads(2)
    yield
    torch.set_num_threads(before)


@pytest.fixture
def tiny(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(ARCHITECTURES, "a", Architecture(1, 8))


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_data(tmp_path_factory.mktemp("averaged"))


class Small(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.linear = nn.Linear(2, 2)
        self.norm = nn.BatchNorm1d(2)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out: torch.Tensor = self.norm(self.linear(x))
        return out


def small_model() -> Small:
    torch.manual_seed(0)
    return Small()


def train_once(model: Small) -> None:
    model.train()
    model(torch.randn(8, 2))


def test_the_first_update_copies_the_model_then_each_one_moves_toward_it() -> None:
    model = small_model()
    average = averaged_copy(model, 0.75)

    with torch.no_grad():
        model.linear.weight.fill_(1.0)
    average.update_parameters(model)
    assert torch.equal(average.state_dict()["module.linear.weight"], torch.ones(2, 2))
    with torch.no_grad():
        model.linear.weight.fill_(5.0)
    average.update_parameters(model)

    assert torch.allclose(
        average.state_dict()["module.linear.weight"], torch.full((2, 2), 2.0)
    )
    assert average.n_averaged == 2


def test_batch_norm_statistics_are_averaged_and_the_step_counter_is_copied() -> None:
    model = small_model()
    average = averaged_copy(model, 0.75)
    train_once(model)
    average.update_parameters(model)
    first = model.state_dict()["norm.running_mean"].clone()
    for _ in range(30):
        train_once(model)

    average.update_parameters(model)

    raw, averaged = model.state_dict(), average.module.state_dict()
    expected = 0.75 * first + 0.25 * raw["norm.running_mean"]
    assert torch.allclose(averaged["norm.running_mean"], expected)
    assert not torch.equal(averaged["norm.running_mean"], raw["norm.running_mean"])
    assert raw["norm.num_batches_tracked"] == 31
    assert averaged["norm.num_batches_tracked"] == 31


def test_the_average_keeps_the_model_state_dict_names_and_adds_a_counter() -> None:
    model = small_model()
    average = averaged_copy(model, 0.5)

    assert average.module.state_dict().keys() == model.state_dict().keys()
    assert set(average.state_dict()) - {f"module.{k}" for k in model.state_dict()} == {
        "n_averaged"
    }


@pytest.mark.parametrize("decay", [-0.1, 1.0, 1.5])
def test_a_decay_outside_zero_to_under_one_is_refused(decay: float) -> None:
    with pytest.raises(ValueError, match="decay"):
        Settings(ema_decay=decay)

    assert Settings(ema_decay=0.0).ema_decay == 0.0
    assert Settings().ema_decay == 0.9999


def test_each_epoch_validates_both_weight_sets_and_the_run_file_holds_both(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    go(data_dir, tmp_path)

    found = read_run(tmp_path)
    assert found["settings"]["ema_decay"] == 0.9
    for epoch in found["epochs"]:
        keys = ("validation_loss", "validation_top1", "averaged_loss", "averaged_top1")
        assert all(math.isfinite(epoch[k]) for k in keys)
        assert epoch["averaged_loss"] != epoch["validation_loss"]


def test_a_checkpoint_holds_the_averaged_weights_updated_at_every_step(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    go(data_dir, tmp_path)

    saved = load_latest(tmp_path / "run" / "drive", print) or {}
    average = saved["average"]
    assert average["n_averaged"] == 80
    assert not same_tensors(
        average["module.stem.0.weight"], saved["model"]["stem.0.weight"]
    )
    assert same_tensors(
        average["module.stem.1.num_batches_tracked"],
        saved["model"]["stem.1.num_batches_tracked"],
    )


def module_state(average: dict[str, Any]) -> dict[str, Any]:
    return {
        k.removeprefix("module."): v for k, v in average.items() if k != "n_averaged"
    }


@pytest.mark.parametrize(
    ("raw", "averaged", "weights"),
    [(0.5, 0.4, AVERAGED), (0.4, 0.5, RAW), (0.4, 0.4, RAW)],
)
def test_best_holds_the_weights_with_the_lower_loss_and_their_own_numbers(
    tiny: None,
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    raw: float,
    averaged: float,
    weights: str,
) -> None:
    scripted(monkeypatch, [raw], [averaged])

    go(data_dir, tmp_path, stop_after_epoch=1)

    drive = tmp_path / "run" / "drive"
    best = load_file(drive / "best.pt")
    saved = load_latest(drive, print) or {}
    held = saved["model"] if weights == RAW else module_state(saved["average"])
    assert best["weights"] == weights and best["epoch"] == 1
    assert same_tensors(best["model"], held)
    assert best["validation_loss"] == min(raw, averaged)
    assert best["validation_top1"] == TOP1[weights]
    assert read_run(tmp_path)["best"] == {
        "epoch": 1,
        "weights": weights,
        "validation_loss": min(raw, averaged),
        "validation_top1": TOP1[weights],
        "file": "best.pt",
    }


def test_a_later_epoch_that_beats_neither_leaves_best_alone(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scripted(monkeypatch, [0.5, 0.6], [0.4, 0.45])

    go(data_dir, tmp_path)

    best = load_file(tmp_path / "run" / "drive" / "best.pt")
    assert (best["epoch"], best["weights"]) == (1, AVERAGED)
    found = read_run(tmp_path)
    assert found["epochs"][1]["validation_loss"] == 0.6
    assert found["epochs"][1]["averaged_loss"] == 0.45
    assert found["best"]["epoch"] == 1 and found["complete"] is True


def test_a_later_epoch_can_win_with_either_weight_set(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scripted(monkeypatch, [0.5, 0.45], [0.6, 0.4])

    go(data_dir, tmp_path)

    best = load_file(tmp_path / "run" / "drive" / "best.pt")
    assert (best["epoch"], best["weights"], best["validation_loss"]) == (
        2,
        AVERAGED,
        0.4,
    )


def test_an_averaged_best_lost_in_a_crash_is_written_again_from_the_checkpoint(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scripted(monkeypatch, [0.9, 0.9], [0.5, 0.6])

    def dies(payload: dict[str, Any], name: str, *rest: Path) -> None:
        raise RuntimeError("the session died")

    monkeypatch.setattr("ml.train.save_file", dies)
    with pytest.raises(RuntimeError, match="died"):
        go(data_dir, tmp_path)
    monkeypatch.setattr("ml.train.save_file", real_save_file)

    go(data_dir, tmp_path)

    drive = tmp_path / "run" / "drive"
    best = load_file(drive / "best.pt")
    first = load_file(drive / "checkpoint-000000040.pt")
    assert (best["epoch"], best["weights"]) == (1, AVERAGED)
    assert same_tensors(best["model"], module_state(first["average"]))


def test_a_best_model_from_averaged_weights_exports_and_passes_parity(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scripted(monkeypatch, [0.9], [0.5])
    go(data_dir, tmp_path, stop_after_epoch=1)
    out = tmp_path / "export"

    export(
        tmp_path / "run" / "drive" / "best.pt",
        FIXTURE_PATH,
        out,
        tmp_path / "disk",
        CODE,
        log=lambda _: None,
    )

    record = read_record(out)
    assert record["checkpoint"]["parameters"] == parameter_count(
        MoveNet(Architecture(1, 8), 6)
    )
    assert record["checkpoint"]["validation_top1"] == TOP1[AVERAGED]
    assert all(entry["passed"] for entry in record["parity"].values())


def test_a_run_with_one_folder_for_disk_and_drive_keeps_what_it_writes(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "one"

    train(
        SETTINGS,
        data_dir,
        folder,
        folder,
        CODE,
        Options(workers=0),
        log=lambda _: None,
    )

    assert sorted(p.name for p in folder.iterdir()) == [
        "best.pt",
        "checkpoint-000000040.pt",
        "checkpoint-000000080.pt",
        "run.json",
    ]
