from pathlib import Path

import pytest
import torch

from ml.checkpoint import (
    CheckpointError,
    load_file,
    load_latest,
    save_checkpoint,
    save_file,
)


def payload(step: int) -> dict[str, object]:
    return {"step": step, "model": {"w": torch.full((2, 2), float(step))}}


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def test_a_checkpoint_comes_back_as_it_went_in(tmp_path: Path) -> None:
    save_checkpoint(payload(7), 7, tmp_path / "disk", tmp_path / "drive")

    loaded = load_latest(tmp_path / "drive", log=lambda _: None)

    assert loaded is not None
    assert loaded["step"] == 7
    assert torch.equal(loaded["model"]["w"], torch.full((2, 2), 7.0))


def test_nothing_comes_back_from_a_folder_without_checkpoints(tmp_path: Path) -> None:
    assert load_latest(tmp_path / "missing", log=lambda _: None) is None
    assert load_latest(tmp_path, log=lambda _: None) is None


def test_only_the_last_two_checkpoints_are_kept_and_nothing_half_written(
    tmp_path: Path,
) -> None:
    for step in (10, 20, 30, 40):
        save_checkpoint(payload(step), step, tmp_path / "disk", tmp_path / "drive")

    assert names(tmp_path / "drive") == [
        "checkpoint-000000030.pt",
        "checkpoint-000000040.pt",
    ]
    assert not list((tmp_path / "disk").iterdir())
    loaded = load_latest(tmp_path / "drive", log=lambda _: None)
    assert loaded is not None and loaded["step"] == 40


def test_a_file_that_was_being_copied_is_never_loaded(tmp_path: Path) -> None:
    save_checkpoint(payload(10), 10, tmp_path / "disk", tmp_path / "drive")
    (tmp_path / "drive" / "checkpoint-000000020.pt.tmp").write_bytes(b"half")

    loaded = load_latest(tmp_path / "drive", log=lambda _: None)

    assert loaded is not None and loaded["step"] == 10


def test_an_unreadable_newest_checkpoint_falls_back_to_the_one_before(
    tmp_path: Path,
) -> None:
    save_checkpoint(payload(10), 10, tmp_path / "disk", tmp_path / "drive")
    save_checkpoint(payload(20), 20, tmp_path / "disk", tmp_path / "drive")
    (tmp_path / "drive" / "checkpoint-000000020.pt").write_bytes(b"not a checkpoint")
    said: list[str] = []

    loaded = load_latest(tmp_path / "drive", log=said.append)

    assert loaded is not None and loaded["step"] == 10
    assert any("checkpoint-000000020.pt" in line for line in said)


def test_when_every_checkpoint_is_unreadable_the_run_stops(tmp_path: Path) -> None:
    folder = tmp_path / "drive"
    folder.mkdir()
    (folder / "checkpoint-000000001.pt").write_bytes(b"garbage")

    with pytest.raises(CheckpointError, match="No checkpoint"):
        load_latest(folder, log=lambda _: None)


class Evil:
    def __reduce__(self) -> tuple[object, tuple[object, ...]]:
        return (print, ("this must never run",))


def test_a_file_that_holds_more_than_tensors_and_numbers_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "evil.pt"
    torch.save({"step": 1, "thing": Evil()}, path)

    with pytest.raises(CheckpointError):
        load_file(path)
    assert "must never run" not in capsys.readouterr().out


def test_a_named_file_is_written_whole_or_not_at_all(tmp_path: Path) -> None:
    save_file(payload(3), "best.pt", tmp_path / "disk", tmp_path / "drive")

    assert names(tmp_path / "drive") == ["best.pt"]
    assert load_file(tmp_path / "drive" / "best.pt")["step"] == 3


def test_a_file_saved_with_one_folder_for_disk_and_drive_is_kept(
    tmp_path: Path,
) -> None:
    save_file(payload(3), "best.pt", tmp_path, tmp_path)
    save_checkpoint(payload(5), 5, tmp_path, tmp_path)

    assert names(tmp_path) == ["best.pt", "checkpoint-000000005.pt"]
    loaded = load_latest(tmp_path, log=lambda _: None)
    assert loaded is not None and loaded["step"] == 5
    assert load_file(tmp_path / "best.pt")["step"] == 3
