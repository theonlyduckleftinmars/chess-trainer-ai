from pathlib import Path

import pytest

from ml.partial import PartialError, load, save, write

IDENTITY = {"engine": "Stockfish 19", "nodes": 250_000, "per_cell": None}


def test_saved_results_come_back_when_the_run_is_the_same(tmp_path: Path) -> None:
    drive, disk = tmp_path / "drive", tmp_path / "disk"

    save("results.json", IDENTITY, {"moves": ["e2e4", "e7e5"]}, disk, drive)

    found = load("results.json", dict(IDENTITY), drive)
    assert found is not None and found["moves"] == ["e2e4", "e7e5"]
    assert sorted(p.name for p in drive.iterdir()) == ["results.json"]
    assert list(disk.iterdir()) == []


@pytest.mark.parametrize("linked", [False, True])
def test_publishing_to_the_work_folder_itself_keeps_the_file(
    tmp_path: Path, linked: bool
) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    work = folder
    if linked:
        work = tmp_path / "link"
        work.symlink_to(folder)

    write("r.json", "text", work, folder / "r.json")

    assert [p.name for p in folder.iterdir()] == ["r.json"]
    assert (folder / "r.json").read_text() == "text"


def test_a_second_save_replaces_the_first_whole(tmp_path: Path) -> None:
    save("r.json", IDENTITY, {"moves": ["a"]}, tmp_path / "d", tmp_path / "x")
    save("r.json", IDENTITY, {"moves": ["a", "b"]}, tmp_path / "d", tmp_path / "x")

    found = load("r.json", IDENTITY, tmp_path / "x")
    assert found is not None and found["moves"] == ["a", "b"]


def test_a_folder_without_the_file_has_nothing_to_resume(tmp_path: Path) -> None:
    assert load("results.json", IDENTITY, tmp_path) is None
    assert load("results.json", IDENTITY, tmp_path / "nowhere") is None


def test_results_from_another_run_are_refused_naming_what_differs(
    tmp_path: Path,
) -> None:
    save("results.json", IDENTITY, {"moves": []}, tmp_path / "d", tmp_path)

    with pytest.raises(PartialError, match=r"results.json.*: nodes, per_cell") as seen:
        load("results.json", {**IDENTITY, "nodes": 1, "per_cell": 10_000}, tmp_path)

    assert "250000" not in str(seen.value)


@pytest.mark.parametrize("text", ["", "not json", "[1, 2]", "{}", '{"identity": 3}'])
def test_a_file_that_cannot_be_read_is_refused_not_ignored(
    tmp_path: Path, text: str
) -> None:
    (tmp_path / "results.json").write_text(text)

    with pytest.raises(PartialError, match="cannot be read"):
        load("results.json", IDENTITY, tmp_path)
