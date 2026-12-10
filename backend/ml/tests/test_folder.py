import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from ml.batches import COLUMNS, BatchSource, read_shards
from ml.folder import DataError, check_folder, check_test, check_validation
from ml.manifest import ManifestError
from tests.training_support import build_data


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return build_data(tmp_path)


def edit_manifest(folder: Path, change: Any) -> None:
    path = folder / "manifest.json"
    manifest = json.loads(path.read_text())
    change(manifest)
    path.write_text(json.dumps(manifest))


def test_a_finished_job_gives_its_train_and_validation_shards_and_the_card_hash(
    folder: Path,
) -> None:
    found = check_folder(folder)

    listed = json.loads((folder / "manifest.json").read_text())["files"]
    assert [p.relative_to(folder).as_posix() for p in found.train] == sorted(
        n for n in listed if n.startswith("train/")
    )
    assert [p.relative_to(folder).as_posix() for p in found.validation] == sorted(
        n for n in listed if n.startswith("validation/")
    )
    for path in found.train + found.validation:
        assert (
            pq.ParquetFile(path).metadata.num_rows
            == listed[path.relative_to(folder).as_posix()]
        )
    card = (folder / "data_card.txt").read_bytes()
    assert found.card_sha256 == hashlib.sha256(card).hexdigest()


def test_a_data_job_that_stopped_early_is_refused(tmp_path: Path) -> None:
    partial = build_data(tmp_path, max_shards=1)

    assert "Status: PARTIAL" in (partial / "data_card.txt").read_text()
    with pytest.raises(DataError, match="PARTIAL"):
        check_folder(partial)


def test_a_card_that_does_not_say_complete_is_refused_even_if_the_manifest_does(
    folder: Path,
) -> None:
    card = folder / "data_card.txt"
    card.write_text(card.read_text().replace("Status: COMPLETE", "Status: PARTIAL"))

    with pytest.raises(DataError, match="PARTIAL"):
        check_folder(folder)


def test_a_manifest_that_is_not_complete_is_refused_even_if_the_card_says_so(
    folder: Path,
) -> None:
    edit_manifest(folder, lambda m: m.update(complete=False))

    with pytest.raises(DataError, match="PARTIAL"):
        check_folder(folder)


def test_a_card_without_a_status_line_is_refused(folder: Path) -> None:
    card = folder / "data_card.txt"
    card.write_text("CHESS COACH TRAINING DATA CARD\n")

    with pytest.raises(DataError, match="PARTIAL"):
        check_folder(folder)


def test_a_folder_without_a_manifest_or_a_card_is_refused(
    folder: Path, tmp_path: Path
) -> None:
    with pytest.raises(DataError, match="manifest"):
        check_folder(tmp_path / "nothing")
    (folder / "data_card.txt").unlink()
    with pytest.raises(DataError, match="data card"):
        check_folder(folder)


def test_a_manifest_that_cannot_be_read_is_refused(folder: Path) -> None:
    (folder / "manifest.json").write_text("{not json")

    with pytest.raises(ManifestError):
        check_folder(folder)


@pytest.mark.parametrize("split", ["train", "validation", "test"])
def test_a_missing_shard_is_refused_and_named(folder: Path, split: str) -> None:
    gone = sorted((folder / split).glob("shard-*.parquet"))[0]
    gone.unlink()

    with pytest.raises(DataError, match=f"{split}/{gone.name}"):
        check_folder(folder)


@pytest.mark.parametrize("split", ["train", "validation"])
def test_a_shard_with_another_row_count_than_recorded_is_refused(
    folder: Path, split: str
) -> None:
    shard = next(
        p
        for p in sorted((folder / split).glob("shard-*.parquet"))
        if pq.ParquetFile(p).metadata.num_rows
    )
    table = pq.read_table(shard)
    pq.write_table(table.slice(0, table.num_rows - 1), shard)

    with pytest.raises(DataError, match=f"{split}/{shard.name}"):
        check_folder(folder)


def test_a_shard_the_manifest_does_not_list_is_refused(folder: Path) -> None:
    first = sorted((folder / "train").glob("shard-*.parquet"))[0]
    (folder / "train" / "shard-00099.parquet").write_bytes(first.read_bytes())

    with pytest.raises(DataError, match="train folder"):
        check_folder(folder)


def test_a_listed_name_that_is_not_a_shard_path_is_refused(folder: Path) -> None:
    edit_manifest(folder, lambda m: m["files"].update({"../outside.parquet": 1}))

    with pytest.raises(DataError, match="not a shard"):
        check_folder(folder)


def test_a_split_with_no_listed_shards_is_refused(folder: Path) -> None:
    def drop_validation(manifest: dict[str, Any]) -> None:
        manifest["files"] = {
            n: r
            for n, r in manifest["files"].items()
            if not n.startswith("validation/")
        }

    edit_manifest(folder, drop_validation)

    with pytest.raises(DataError, match="validation"):
        check_folder(folder)


def test_the_test_shards_are_looked_for_but_never_opened(folder: Path) -> None:
    for path in (folder / "test").glob("shard-*.parquet"):
        path.write_bytes(b"not parquet at all")

    assert check_folder(folder).train


def made_before_history(folder: Path) -> None:
    for path in folder.glob("*/shard-*.parquet"):
        table = pq.read_table(path)
        pq.write_table(table.drop_columns(["history", "history_captures"]), path)
    edit_manifest(folder, lambda m: m.update(version=1))


def test_a_version_1_folder_without_the_history_columns_still_serves_models_without_it(
    folder: Path,
) -> None:
    made_before_history(folder)

    found = check_folder(folder)
    shards = read_shards(found.train)
    source = BatchSource(shards, np.arange(shards.num_rows), 8, drop_last=False)

    assert found.train and found.validation
    assert len(shards.tables) == len(found.train)
    assert all(table.column_names == COLUMNS for table in shards.tables)
    assert shards.num_rows == sum(
        pq.ParquetFile(p).metadata.num_rows for p in found.train
    )
    assert len(source[0].labels) == min(8, shards.num_rows)
    assert check_test(folder).files
    assert check_validation(folder).files
