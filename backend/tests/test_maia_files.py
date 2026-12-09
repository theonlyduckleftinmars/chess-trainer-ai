from pathlib import Path

import pytest

from app import maia_files
from app.maia_files import ModelsMissing, check_models, model_path


def fill(folder: Path, *names: str) -> None:
    for name in names:
        (folder / f"{name}.onnx").write_bytes(b"model")


def test_the_models_live_in_a_models_folder_next_to_the_app_folder() -> None:
    assert maia_files.MODELS_DIR == Path(maia_files.__file__).resolve().parents[1] / (
        "models"
    )
    assert model_path("blitz", Path("/x")) == Path("/x/blitz.onnx")
    assert model_path("rapid", Path("/x")) == Path("/x/rapid.onnx")
    assert model_path("rapid") == maia_files.MODELS_DIR / "rapid.onnx"


def test_production_needs_both_files(tmp_path: Path) -> None:
    fill(tmp_path, "blitz", "rapid")

    check_models("production", tmp_path)


@pytest.mark.parametrize("present", [(), ("blitz",), ("rapid",)])
def test_production_refuses_to_start_when_a_file_is_missing(
    tmp_path: Path, present: tuple[str, ...]
) -> None:
    fill(tmp_path, *present)

    with pytest.raises(ModelsMissing) as stopped:
        check_models("production", tmp_path)

    message = str(stopped.value)
    for name in ("blitz", "rapid"):
        assert (name in message) == (name not in present)
    assert str(tmp_path) not in message


def test_production_refuses_an_empty_file_and_a_folder_in_place_of_a_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "blitz.onnx").write_bytes(b"")
    (tmp_path / "rapid.onnx").mkdir()

    with pytest.raises(ModelsMissing, match="blitz, rapid"):
        check_models("production", tmp_path)


def test_production_refuses_a_folder_that_does_not_exist(tmp_path: Path) -> None:
    with pytest.raises(ModelsMissing):
        check_models("production", tmp_path / "nowhere")


def test_development_starts_without_the_models(tmp_path: Path) -> None:
    check_models("development", tmp_path / "nowhere")
