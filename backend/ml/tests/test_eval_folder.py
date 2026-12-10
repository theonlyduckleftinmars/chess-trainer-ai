import json
from pathlib import Path

import pytest

from ml.folder import DataError, check_folder, check_test, check_validation
from tests.training_support import build_data


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_data(tmp_path_factory.mktemp("eval-folder"))


def copy_of(folder: Path, tmp_path: Path) -> Path:
    import shutil

    target = tmp_path / "data"
    shutil.copytree(folder, target)
    return target


def test_a_finished_job_gives_its_test_shards_the_month_and_the_card_hash(
    made: Path,
) -> None:
    found = check_test(made)

    listed = json.loads((made / "manifest.json").read_text())["files"]
    assert [p.relative_to(made).as_posix() for p in found.files] == sorted(
        n for n in listed if n.startswith("test/")
    )
    assert found.month == "2026-11"
    assert found.card_sha256 == check_folder(made).card_sha256


def test_a_data_job_that_stopped_early_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DataError, match="PARTIAL"):
        check_test(build_data(tmp_path, max_shards=1))


def test_a_test_shard_that_is_missing_or_holds_other_rows_is_refused(
    made: Path, tmp_path: Path
) -> None:
    copy = copy_of(made, tmp_path)
    shard = next((copy / "test").glob("*.parquet"))
    other = next((made / "train").glob("*.parquet"))
    shard.write_bytes(other.read_bytes())

    with pytest.raises(DataError, match="does not hold"):
        check_test(copy)
    shard.unlink()
    with pytest.raises(DataError, match="is missing"):
        check_test(copy)


def test_the_train_and_validation_shards_are_never_opened(
    made: Path, tmp_path: Path
) -> None:
    copy = copy_of(made, tmp_path)
    for split in ("train", "validation"):
        for shard in (copy / split).glob("*.parquet"):
            shard.write_bytes(b"not a parquet file")

    assert check_test(copy).files
    with pytest.raises(Exception):  # noqa: B017, PT011
        check_folder(copy)


def test_a_finished_job_gives_its_validation_shards_and_the_manifests_row_counts(
    made: Path,
) -> None:
    found = check_validation(made)

    manifest = json.loads((made / "manifest.json").read_text())
    assert [p.relative_to(made).as_posix() for p in found.files] == sorted(
        n for n in manifest["files"] if n.startswith("validation/")
    )
    assert found.month == "2026-11"
    assert found.card_sha256 == check_folder(made).card_sha256
    assert found.counts == {
        key: rows
        for key, rows in manifest["counts"]["rows"].items()
        if key.startswith("validation|")
    }
    assert found.counts and sum(found.counts.values()) == 20
    assert all(key.startswith("test|") for key in check_test(made).counts)


def test_validation_scoring_refuses_a_job_that_stopped_early(tmp_path: Path) -> None:
    with pytest.raises(DataError, match="PARTIAL"):
        check_validation(build_data(tmp_path, max_shards=1))


def test_a_validation_shard_that_is_missing_or_holds_other_rows_is_refused(
    made: Path, tmp_path: Path
) -> None:
    copy = copy_of(made, tmp_path)
    shard = next((copy / "validation").glob("shard-00002.parquet"))
    shard.write_bytes(next((made / "train").glob("*.parquet")).read_bytes())

    with pytest.raises(DataError, match="does not hold"):
        check_validation(copy)
    shard.unlink()
    with pytest.raises(DataError, match="is missing"):
        check_validation(copy)


def test_the_train_and_test_shards_are_never_opened_for_validation(
    made: Path, tmp_path: Path
) -> None:
    copy = copy_of(made, tmp_path)
    for split in ("train", "test"):
        for shard in (copy / split).glob("*.parquet"):
            shard.write_bytes(b"not a parquet file")

    assert check_validation(copy).files
    with pytest.raises(Exception):  # noqa: B017, PT011
        check_test(copy)
