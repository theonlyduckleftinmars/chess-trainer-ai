import json
import math
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import torch

import ml.train as trainer
from ml.checkpoint import load_file, load_latest
from ml.checkpoint import save_checkpoint as real_save
from ml.checkpoint import save_file as real_save_file
from ml.config import CHECKPOINT_SECONDS, Settings
from ml.data import Code
from ml.folder import DataError
from ml.lock import LOCK, LockHeld, locked
from ml.manifest import publish as real_publish
from ml.model import ARCHITECTURES, Architecture, MoveNet, parameter_count
from ml.tracking import Progress
from ml.train import (
    Metrics,
    Options,
    ResumeError,
    TrainingError,
    lr_factor,
    masked_cross_entropy,
    pick_device,
    train,
)
from tests.pipeline_support import LineSpy
from tests.training_support import CODE, LINUX_ONLY, build_data

SETTINGS = Settings(epochs=2, batch_size=16, warmup_steps=5)
STEPS_PER_EPOCH = 40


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
    return build_data(tmp_path_factory.mktemp("train"))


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


def test_the_loss_counts_legal_moves_only_and_is_computed_in_float32() -> None:
    logits = torch.tensor([[1.0, 2.0, 100.0]], requires_grad=True)
    legal = torch.tensor([[True, True, False]])

    loss = masked_cross_entropy(logits, legal, torch.tensor([1]))
    torch.autograd.backward(loss)

    expected = -torch.log_softmax(torch.tensor([1.0, 2.0]), 0)[1]
    assert torch.isclose(loss, expected)
    assert logits.grad is not None and logits.grad[0, 2] == 0
    half = masked_cross_entropy(logits.detach().half(), legal, torch.tensor([1]))
    assert half.dtype == torch.float32


def test_the_rate_warms_up_in_a_line_then_follows_a_cosine_to_zero() -> None:
    factors = [lr_factor(n, warmup=4, total=14) for n in range(15)]

    assert factors[:4] == [0.25, 0.5, 0.75, 1.0]
    assert factors[4] == 1.0
    assert math.isclose(factors[9], 0.5)
    assert factors[14] == pytest.approx(0.0, abs=1e-12)
    assert all(a >= b for a, b in zip(factors[3:], factors[4:], strict=False))


def test_a_gpu_is_only_used_when_there_is_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    assert pick_device("auto").type == "cpu"
    assert pick_device("cpu").type == "cpu"
    with pytest.raises(TrainingError, match="GPU"):
        pick_device("cuda")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert pick_device("auto").type == "cuda"
    assert pick_device("cuda").type == "cuda"


def test_a_run_writes_checkpoints_the_best_model_and_the_run_file(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    progress = go(data_dir, tmp_path)

    drive = tmp_path / "run" / "drive"
    assert progress.step == 2 * STEPS_PER_EPOCH
    assert sorted(p.name for p in drive.iterdir()) == [
        "best.pt",
        "checkpoint-000000040.pt",
        "checkpoint-000000080.pt",
        "run.json",
    ]
    found = read_run(tmp_path)
    assert found["complete"] is True and found["steps"] == 80
    assert [e["epoch"] for e in found["epochs"]] == [1, 2]
    assert all(math.isfinite(e[k]) for e in found["epochs"] for k in e if k != "epoch")
    assert found["commit"] == CODE.commit and found["zip_sha256"] == CODE.zip_sha256
    assert len(found["data_card_sha256"]) == 64
    assert found["parameters"] == parameter_count(MoveNet(Architecture(1, 8), 6))
    assert load_file(drive / "best.pt")["epoch"] in (1, 2)


def test_the_best_epoch_is_the_one_with_the_lowest_validation_loss_only(
    tiny: None,
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    losses = iter([0.5, 0.4, 0.45])
    monkeypatch.setattr(trainer, "evaluate", lambda *_: Metrics(next(losses), 0.3))

    go(data_dir, tmp_path, settings=Settings(epochs=3, batch_size=16, warmup_steps=5))

    best = read_run(tmp_path)["best"]
    assert best["epoch"] == 2 and best["validation_loss"] == 0.4
    assert load_file(tmp_path / "run" / "drive" / "best.pt")["epoch"] == 2


def test_the_test_split_is_never_read(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    copied = tmp_path / "copy"
    shutil.copytree(data_dir, copied)
    for path in (copied / "test").glob("shard-*.parquet"):
        path.write_bytes(b"not parquet")

    progress = go(copied, tmp_path)

    assert progress.step == 80


def straight_and_stopped(
    data_dir: Path, tmp_path: Path, stops: list[int]
) -> tuple[dict[str, Any], dict[str, Any]]:
    go(data_dir, tmp_path, "straight")
    for stop in stops:
        go(data_dir, tmp_path, "stopped", max_steps=stop)
    go(data_dir, tmp_path, "stopped")
    return (
        load_latest(tmp_path / "straight" / "drive", print) or {},
        load_latest(tmp_path / "stopped" / "drive", print) or {},
    )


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


@pytest.mark.parametrize("stops", [[30], [40], [15, 60]])
def test_n_steps_straight_equal_stopping_part_way_and_resuming_bit_for_bit(
    tiny: None, data_dir: Path, tmp_path: Path, stops: list[int]
) -> None:
    straight, resumed = straight_and_stopped(data_dir, tmp_path, stops)

    assert straight["step"] == resumed["step"] == 80
    for part in ("model", "optimizer", "schedule", "scaler", "history", "running"):
        assert same_tensors(straight[part], resumed[part]), part
    assert (
        read_run(tmp_path, "straight")["epochs"]
        == read_run(tmp_path, "stopped")["epochs"]
    )


def test_a_stopped_run_leaves_a_checkpoint_to_continue_from(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    progress = go(data_dir, tmp_path, max_steps=7)

    assert progress.step == 7
    assert read_run(tmp_path)["complete"] is False
    saved = load_latest(tmp_path / "run" / "drive", print)
    assert saved is not None and saved["step"] == 7 and saved["epoch_step"] == 7


def test_stopping_after_epoch_one_writes_that_epochs_line_and_the_best_model(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    said: list[str] = []

    progress = train(
        SETTINGS,
        data_dir,
        tmp_path / "run" / "drive",
        tmp_path / "run" / "disk",
        CODE,
        Options(workers=0, stop_after_epoch=1),
        log=said.append,
    )

    found = read_run(tmp_path)
    assert progress.epoch == 1 and progress.step == STEPS_PER_EPOCH
    assert found["complete"] is False and found["steps"] == STEPS_PER_EPOCH
    assert [e["epoch"] for e in found["epochs"]] == [1]
    assert all(math.isfinite(v) for v in found["epochs"][0].values())
    assert found["best"]["epoch"] == 1
    assert found["settings"]["epochs"] == 2
    assert said[-1].startswith("Epoch 1 of 2")
    saved = load_latest(tmp_path / "run" / "drive", print)
    assert saved is not None and saved["step"] == STEPS_PER_EPOCH
    assert load_file(tmp_path / "run" / "drive" / "best.pt")["epoch"] == 1


def test_a_run_stopped_after_epoch_one_and_continued_equals_a_straight_run(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    go(data_dir, tmp_path, "straight")
    go(data_dir, tmp_path, "stopped", stop_after_epoch=1)
    go(data_dir, tmp_path, "stopped")

    straight = load_latest(tmp_path / "straight" / "drive", print) or {}
    resumed = load_latest(tmp_path / "stopped" / "drive", print) or {}
    for part in ("model", "optimizer", "schedule", "scaler", "history", "running"):
        assert same_tensors(straight[part], resumed[part]), part
    assert read_run(tmp_path, "stopped")["complete"] is True
    assert (
        read_run(tmp_path, "straight")["epochs"]
        == read_run(tmp_path, "stopped")["epochs"]
    )


def test_asking_again_for_the_same_stop_trains_nothing_and_says_so(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    go(data_dir, tmp_path, stop_after_epoch=1)
    before = (tmp_path / "run" / "drive" / "run.json").read_text()
    steps = saved_steps(monkeypatch)
    said: list[str] = []

    train(
        SETTINGS,
        data_dir,
        tmp_path / "run" / "drive",
        tmp_path / "run" / "disk",
        CODE,
        Options(workers=0, stop_after_epoch=1),
        log=said.append,
    )

    assert steps == []
    assert any("stops here" in line for line in said)
    assert (tmp_path / "run" / "drive" / "run.json").read_text() == before


def test_stopping_after_the_last_epoch_is_a_complete_run(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    go(data_dir, tmp_path, stop_after_epoch=2)

    assert read_run(tmp_path)["complete"] is True


def test_stopping_after_an_epoch_that_is_not_scheduled_is_refused_before_any_work(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    with pytest.raises(TrainingError, match="past the 2 epochs"):
        go(data_dir, tmp_path, stop_after_epoch=3)

    assert list((tmp_path / "run" / "drive").iterdir()) == []


def test_the_command_stops_after_the_epoch_it_is_given(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    arguments = [
        "--data-dir",
        str(data_dir),
        "--out-dir",
        str(tmp_path / "drive"),
        "--work-dir",
        str(tmp_path / "disk"),
        "--zip-sha256",
        CODE.zip_sha256,
        "--commit",
        CODE.commit,
        "--epochs",
        "2",
        "--batch-size",
        "16",
        "--device",
        "cpu",
        "--workers",
        "0",
    ]

    assert trainer.main([*arguments, "--stop-after-epoch", "1"]) == 0

    found = json.loads((tmp_path / "drive" / "run.json").read_text())
    assert [e["epoch"] for e in found["epochs"]] == [1] and not found["complete"]
    with pytest.raises(SystemExit):
        trainer.main([*arguments, "--stop-after-epoch", "0"])


def saved_steps(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    steps: list[int] = []

    def spy(payload: dict[str, Any], step: int, *rest: Path) -> None:
        steps.append(step)
        real_save(payload, step, *rest)

    monkeypatch.setattr("ml.train.save_checkpoint", spy)
    return steps


def test_a_checkpoint_is_written_at_the_end_of_every_epoch(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps = saved_steps(monkeypatch)

    go(data_dir, tmp_path)

    assert steps == [40, 80]


def test_a_checkpoint_is_also_written_every_thirty_minutes(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps = saved_steps(monkeypatch)
    ticks = iter(range(0, 10**6, 1800))

    go(data_dir, tmp_path, clock=lambda: float(next(ticks)), max_steps=3)

    assert steps == [1, 2, 3]
    assert CHECKPOINT_SECONDS == 1800


def test_a_finished_run_is_not_trained_again(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    go(data_dir, tmp_path)
    before = (tmp_path / "run" / "drive" / "run.json").read_text()
    steps = saved_steps(monkeypatch)
    said: list[str] = []

    train(
        SETTINGS,
        data_dir,
        tmp_path / "run" / "drive",
        tmp_path / "run" / "disk",
        CODE,
        Options(workers=0),
        log=said.append,
    )

    assert steps == []
    assert any("complete" in line.lower() for line in said)
    assert (tmp_path / "run" / "drive" / "run.json").read_text() == before


@pytest.mark.parametrize(
    "change",
    [
        {"settings": Settings(epochs=3, batch_size=16, warmup_steps=5)},
        {"settings": Settings(epochs=2, batch_size=8, warmup_steps=5)},
        {"code": Code("c" * 64, "b" * 40)},
        {"code": Code("a" * 64, "d" * 40)},
    ],
)
def test_a_folder_from_other_settings_or_code_is_refused(
    tiny: None, data_dir: Path, tmp_path: Path, change: dict[str, Any]
) -> None:
    go(data_dir, tmp_path, max_steps=3)

    with pytest.raises(ResumeError, match="new folder"):
        go(data_dir, tmp_path, **change)


def test_a_folder_from_other_data_is_refused(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    go(data_dir, tmp_path, max_steps=3)
    other = build_data(tmp_path / "other", games=300)

    with pytest.raises(ResumeError, match="new folder"):
        go(other, tmp_path)


def test_training_refuses_unfinished_data_and_splits_it_cannot_use(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    with pytest.raises(DataError, match="manifest"):
        go(tmp_path / "empty", tmp_path)

    partial = build_data(tmp_path / "partial", max_shards=1)
    with pytest.raises(DataError, match="PARTIAL"):
        go(partial, tmp_path)

    with pytest.raises(TrainingError, match="batch"):
        go(data_dir, tmp_path, settings=Settings(epochs=1, batch_size=100_000))

    few = build_data(tmp_path / "few", games=40)
    with pytest.raises(TrainingError, match="validation"):
        go(few, tmp_path)


@pytest.mark.parametrize(
    ("plan", "parameters"),
    [
        ("a", 1_429_880),
        ("b-gate", 4_093_112),
        ("b-head", 6_852_392),
        ("b-both", 6_983_912),
    ],
)
def test_the_full_command_trains_each_real_plan_on_the_sample(
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    plan: str,
    parameters: int,
) -> None:
    arguments = [
        "--data-dir",
        str(data_dir),
        "--out-dir",
        str(tmp_path / "drive"),
        "--work-dir",
        str(tmp_path / "disk"),
        "--zip-sha256",
        CODE.zip_sha256,
        "--commit",
        CODE.commit,
        "--plan",
        plan,
        "--epochs",
        "1",
        "--batch-size",
        "64",
        "--device",
        "cpu",
        "--workers",
        "0",
    ]
    spy = LineSpy()
    monkeypatch.setattr(sys, "stdout", spy)

    assert trainer.main(arguments) == 0

    assert "Epoch 1 of 1" in spy.getvalue() and spy.unflushed_lines == 0
    found = json.loads((tmp_path / "drive" / "run.json").read_text())
    assert found["parameters"] == parameters
    assert found["gpu"] is None and found["complete"] is True
    assert found["settings"]["plan"] == plan
    assert found["steps"] == 10
    assert all(math.isfinite(e[k]) for e in found["epochs"] for k in e)


def test_the_command_refuses_a_negative_worker_count_and_a_bad_hash(
    tmp_path: Path,
) -> None:
    arguments = [
        "--data-dir",
        str(tmp_path),
        "--out-dir",
        str(tmp_path),
        "--work-dir",
        str(tmp_path),
        "--zip-sha256",
        CODE.zip_sha256,
        "--commit",
        CODE.commit,
    ]

    with pytest.raises(SystemExit):
        trainer.main([*arguments, "--workers", "-1"])
    with pytest.raises(SystemExit):
        trainer.main([*arguments[:7], "NOTAHASH", *arguments[8:]])


def test_a_second_run_in_the_same_folder_is_refused_while_the_first_holds_it(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    drive = tmp_path / "run" / "drive"

    with locked(drive):
        with pytest.raises(LockHeld, match="run.lock"):
            go(data_dir, tmp_path)
        assert not list(drive.glob("checkpoint-*"))
        assert (drive / LOCK).exists()


def test_the_folder_is_let_go_after_a_run_whether_it_works_or_is_refused(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    drive = tmp_path / "run" / "drive"
    go(data_dir, tmp_path, max_steps=3)
    assert not (drive / LOCK).exists()

    with pytest.raises(ResumeError):
        go(data_dir, tmp_path, settings=Settings(epochs=3, batch_size=16))
    assert not (drive / LOCK).exists()

    go(data_dir, tmp_path)
    assert not (drive / LOCK).exists()


def test_a_lock_left_by_a_dead_session_is_broken_only_on_request(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    drive = tmp_path / "run" / "drive"
    drive.mkdir(parents=True)
    (drive / LOCK).write_text("started 2026-12-09T10:00:00+00:00\n")

    with pytest.raises(LockHeld, match="--break-lock"):
        go(data_dir, tmp_path)
    progress = go(data_dir, tmp_path, break_lock=True)

    assert progress.step == 80 and not (drive / LOCK).exists()


def test_the_command_can_break_a_stale_lock(tmp_path: Path) -> None:
    (tmp_path / "drive").mkdir()
    (tmp_path / "drive" / LOCK).write_text("started 2026-12-09T10:00:00+00:00\n")
    arguments = [
        "--data-dir",
        str(tmp_path / "no-data"),
        "--out-dir",
        str(tmp_path / "drive"),
        "--work-dir",
        str(tmp_path / "disk"),
        "--zip-sha256",
        CODE.zip_sha256,
        "--commit",
        CODE.commit,
    ]

    with pytest.raises(LockHeld):
        trainer.main(arguments)
    with pytest.raises(DataError, match="manifest"):
        trainer.main([*arguments, "--break-lock"])
    assert not (tmp_path / "drive" / LOCK).exists()


def test_a_run_on_another_kind_of_device_is_refused_before_any_state_is_loaded(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    go(data_dir, tmp_path, max_steps=3)
    monkeypatch.setattr(trainer, "pick_device", lambda name: torch.device("meta"))

    with pytest.raises(ResumeError, match="device"):
        go(data_dir, tmp_path)


@pytest.mark.parametrize(
    ("losses", "kept"),
    [
        ([math.nan], []),
        ([0.5, math.nan], ["best.pt", "checkpoint-000000040.pt", "run.json"]),
        ([0.5, math.inf], ["best.pt", "checkpoint-000000040.pt", "run.json"]),
    ],
)
def test_a_validation_loss_that_is_not_a_number_stops_the_run_and_is_never_best(
    tiny: None,
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    losses: list[float],
    kept: list[str],
) -> None:
    results = iter(losses)
    monkeypatch.setattr(trainer, "evaluate", lambda *_: Metrics(next(results), 0.3))
    drive = tmp_path / "run" / "drive"

    with pytest.raises(TrainingError, match="validation loss"):
        go(data_dir, tmp_path)

    assert sorted(p.name for p in drive.iterdir()) == kept
    if kept:
        assert read_run(tmp_path)["best"]["epoch"] == 1
        assert load_file(drive / "best.pt")["epoch"] == 1


def test_the_best_model_is_written_after_the_checkpoint_and_the_run_file(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written: list[str] = []

    def spy(source: Path, destination: Path) -> None:
        written.append(destination.name)
        real_publish(source, destination)

    monkeypatch.setattr("ml.checkpoint.publish", spy)
    monkeypatch.setattr("ml.tracking.publish", spy)

    go(data_dir, tmp_path, settings=Settings(epochs=1, batch_size=16, warmup_steps=5))

    assert written[:3] == ["checkpoint-000000040.pt", "run.json", "best.pt"]


def test_a_crash_before_the_best_model_is_written_is_made_good_on_resume(
    tiny: None, data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = iter([0.5, 0.6])
    monkeypatch.setattr(trainer, "evaluate", lambda *_: Metrics(next(results), 0.3))

    def dies_on_best(payload: dict[str, Any], name: str, *rest: Path) -> None:
        raise RuntimeError("the session died")

    monkeypatch.setattr("ml.train.save_file", dies_on_best)
    with pytest.raises(RuntimeError, match="died"):
        go(data_dir, tmp_path)
    assert not (tmp_path / "run" / "drive" / "best.pt").exists()
    monkeypatch.setattr("ml.train.save_file", real_save_file)

    go(data_dir, tmp_path)

    found = read_run(tmp_path)
    assert found["complete"] is True and found["best"]["epoch"] == 1
    assert load_file(tmp_path / "run" / "drive" / "best.pt")["epoch"] == 1


@LINUX_ONLY
def test_training_runs_with_two_loader_workers_the_default_on_colab(
    tiny: None, data_dir: Path, tmp_path: Path
) -> None:
    assert Options().workers == 2

    once = Settings(epochs=1, batch_size=16, warmup_steps=5)

    progress = go(data_dir, tmp_path, settings=once, workers=2)

    assert progress.step == STEPS_PER_EPOCH
    assert read_run(tmp_path)["complete"] is True
