import getpass
import json
import socket
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ml.config import Settings
from ml.tracking import (
    EpochRecord,
    Progress,
    run_document,
    write_run_file,
)

RECORDS = (
    EpochRecord(1, 3.1, 0.21, 3.0, 0.24),
    EpochRecord(2, 2.7, 0.29, 2.8, 0.28),
)


def document(complete: bool = False) -> dict[str, Any]:
    progress = Progress(
        epoch=2,
        step=80,
        history=RECORDS,
        best=RECORDS[0],
    )
    return run_document(
        Settings(),
        zip_sha256="a" * 64,
        commit="b" * 40,
        data_card_sha256="c" * 64,
        parameters=1_429_880,
        gpu="Tesla T4",
        progress=progress,
        complete=complete,
    )


def strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def test_the_run_file_holds_what_is_needed_to_repeat_and_compare_the_run() -> None:
    found = document()

    assert found["zip_sha256"] == "a" * 64
    assert found["commit"] == "b" * 40
    assert found["data_card_sha256"] == "c" * 64
    assert found["settings"] == asdict(Settings())
    assert found["seed"] == Settings().seed
    assert found["parameters"] == 1_429_880
    assert found["gpu"] == "Tesla T4"
    assert found["steps"] == 80
    assert found["complete"] is False
    assert set(found["packages"]) == {
        "python",
        "torch",
        "numpy",
        "pyarrow",
        "chess",
    }


def test_the_curves_hold_loss_and_top_1_for_train_and_validation_per_epoch() -> None:
    found = document()

    assert found["epochs"] == [
        {
            "epoch": 1,
            "train_loss": 3.1,
            "train_top1": 0.21,
            "validation_loss": 3.0,
            "validation_top1": 0.24,
        },
        {
            "epoch": 2,
            "train_loss": 2.7,
            "train_top1": 0.29,
            "validation_loss": 2.8,
            "validation_top1": 0.28,
        },
    ]
    assert found["best"] == {**found["epochs"][0], "file": "best.pt"}


def test_a_run_with_no_epoch_yet_has_empty_curves_and_no_best() -> None:
    found = run_document(
        Settings(),
        "a" * 64,
        "b" * 40,
        "c" * 64,
        10,
        None,
        Progress(),
        complete=False,
    )

    assert found["epochs"] == [] and found["best"] is None and found["gpu"] is None


def test_the_run_file_has_no_path_host_or_account_name(tmp_path: Path) -> None:
    write_run_file(document(complete=True), tmp_path / "disk", tmp_path / "drive")
    text = (tmp_path / "drive" / "run.json").read_text()

    assert not any("/" in s or "\\" in s for s in strings(json.loads(text)))
    for private in (str(tmp_path), socket.gethostname(), getpass.getuser()):
        assert private not in text


def test_the_run_file_is_replaced_whole_and_the_disk_copy_is_cleared(
    tmp_path: Path,
) -> None:
    write_run_file(document(), tmp_path / "disk", tmp_path / "drive")
    write_run_file(document(complete=True), tmp_path / "disk", tmp_path / "drive")

    assert sorted(p.name for p in (tmp_path / "drive").iterdir()) == ["run.json"]
    assert json.loads((tmp_path / "drive" / "run.json").read_text())["complete"] is True
    assert not list((tmp_path / "disk").iterdir())


def test_progress_survives_the_round_trip_through_a_checkpoint() -> None:
    progress = Progress(
        epoch=1,
        epoch_step=4,
        step=44,
        loss_sum=1.5,
        correct=9,
        seen=64,
        history=RECORDS[:1],
        best=RECORDS[0],
    )

    assert Progress.from_state(progress.to_state()) == progress
    assert Progress.from_state(Progress().to_state()) == Progress()
