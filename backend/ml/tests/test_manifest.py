import json
from pathlib import Path
from typing import Any

import pytest

from ml.folder import check_folder, check_test, check_validation
from ml.manifest import READABLE, TRAIN_FIELDS, VERSION, ManifestError, load
from tests.data_support import PLAN, TEXT, drive_of, job
from tests.frozen_support import write_frozen
from tests.pipeline_support import served


def edit(folder: Path, change: Any) -> None:
    path = folder / "manifest.json"
    saved = json.loads(path.read_text())
    change(saved)
    path.write_text(json.dumps(saved))


def refused_everywhere(tmp_path: Path, message: str) -> None:
    drive = drive_of(tmp_path)
    for read in (load, check_folder, check_test, check_validation):
        with pytest.raises(ManifestError, match=message):
            read(drive)
    with pytest.raises(ManifestError, match=message):
        job(tmp_path)


def test_the_readable_versions_are_listed_one_by_one() -> None:
    assert READABLE == (1, 2)
    assert VERSION == 2


@pytest.mark.parametrize("version", [0, 3])
def test_a_complete_manifest_of_a_version_nobody_wrote_is_refused_everywhere(
    tmp_path: Path, version: int
) -> None:
    done = job(tmp_path)
    assert done.complete
    edit(drive_of(tmp_path), lambda m: m.update(version=version))

    refused_everywhere(tmp_path, f"is version {version}")


@pytest.mark.parametrize("field", TRAIN_FIELDS)
@pytest.mark.parametrize("how", ["absent", "null"])
def test_a_version_2_manifest_without_the_train_rules_fields_is_refused_everywhere(
    tmp_path: Path, field: str, how: str
) -> None:
    job(tmp_path)
    if how == "absent":
        edit(drive_of(tmp_path), lambda m: m.pop(field))
    else:
        edit(drive_of(tmp_path), lambda m: m.update({field: None}))

    refused_everywhere(tmp_path, "lacks the train rule's fields")


def test_a_version_1_manifest_may_lack_them_and_is_never_extended(
    tmp_path: Path,
) -> None:
    _, source = served(TEXT)
    folder = write_frozen(tmp_path / "frozen", TEXT, PLAN, source)

    manifest = load(folder)

    assert manifest is not None and manifest.version == 1
    assert [getattr(manifest, name) for name in TRAIN_FIELDS] == [None] * 5
    assert not any(
        name in json.loads((folder / "manifest.json").read_text())
        for name in TRAIN_FIELDS
    )
    assert check_folder(folder).train
