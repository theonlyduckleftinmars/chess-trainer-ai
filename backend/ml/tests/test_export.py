import json
import pickle
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import onnx
import pytest
import torch

import ml.export as exporter
from app.maia_encoding import PLANES, VOCABULARY_SIZE
from ml.checkpoint import CheckpointError
from ml.export import (
    OPSET,
    BakedClass,
    ExportError,
    Parity,
    build_model,
    check_parity,
    check_signature,
    export,
    main,
    write_onnx,
)
from ml.export_record import FILE_NAMES, SCORED, RecordError, read_record
from ml.fixture import TOLERANCE, Inputs, load
from ml.lock import LOCK
from ml.model import ARCHITECTURES, Architecture, MoveNet
from ml.onnx_runtime import open_model
from tests.eval_support import (
    FIXTURE_PATH,
    checkpoint_payload,
    tiny_architecture,
    tiny_model,
    write_checkpoint,
)
from tests.training_support import CODE

pytestmark = pytest.mark.usefixtures("tiny_architecture")
__all__ = ["tiny_architecture"]


@pytest.fixture(scope="module")
def two_threads() -> Iterator[None]:
    before = torch.get_num_threads()
    torch.set_num_threads(2)
    yield
    torch.set_num_threads(before)


@pytest.fixture(scope="module")
def model() -> MoveNet:
    return tiny_model()


@pytest.fixture(scope="module")
def inputs() -> Inputs:
    return Inputs(load(FIXTURE_PATH))


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory, model: MoveNet) -> dict[str, Path]:
    folder = tmp_path_factory.mktemp("onnx")
    made = {}
    for number, name in enumerate(FILE_NAMES):
        made[name] = folder / FILE_NAMES[name]
        write_onnx(model, number, made[name])
    return made


def run(path: Path, boards: Any, elo_self: Any, elo_oppo: Any) -> Any:
    return open_model(path)(boards, elo_self, elo_oppo)


def test_the_files_have_maia2s_signature_with_the_time_class_baked_in(
    files: dict[str, Path],
) -> None:
    for path in files.values():
        check_signature(path)
        graph = onnx.load(str(path)).graph
        assert [i.name for i in graph.input] == ["boards", "elo_self", "elo_oppo"]
        assert [o.name for o in graph.output] == ["logits"]
        assert {
            o.version for o in onnx.load(str(path)).opset_import if not o.domain
        } == {OPSET}
        assert OPSET == 17


def test_the_batch_is_open_and_one_position_or_many_give_the_same_answers(
    files: dict[str, Path], inputs: Inputs
) -> None:
    path = files["blitz"]
    whole = run(path, inputs.boards, inputs.elo_self, inputs.elo_oppo)
    one = run(path, inputs.boards[:1], inputs.elo_self[:1], inputs.elo_oppo[:1])

    assert whole.shape == (len(inputs.boards), VOCABULARY_SIZE)
    assert one.shape == (1, VOCABULARY_SIZE)
    assert np.allclose(whole[:1], one, atol=1e-4)


def test_the_two_files_match_pytorch_on_every_fixture_position(
    files: dict[str, Path], model: MoveNet, inputs: Inputs
) -> None:
    for number, name in enumerate(FILE_NAMES):
        result = check_parity(model, number, files[name], inputs)

        assert result.passed and result.same_top_three
        assert result.positions == 61
        assert result.max_chance_difference <= TOLERANCE
        assert result.max_logit_difference < 1e-3


def test_a_gated_model_with_the_wide_head_exports_at_opset_17_and_matches_pytorch(
    tmp_path: Path, inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        ARCHITECTURES, "a", Architecture(2, 8, gated=True, head_channels=32)
    )
    gated = tiny_model()
    path = tmp_path / "gated.onnx"

    write_onnx(gated, 0, path)

    check_signature(path)
    assert check_parity(gated, 0, path, inputs).passed


def test_the_time_class_is_baked_in_so_the_files_differ_from_each_other(
    files: dict[str, Path], model: MoveNet, inputs: Inputs
) -> None:
    wrong = check_parity(model, 1, files["blitz"], inputs)

    assert not wrong.passed
    assert wrong.max_logit_difference > 1e-3


def test_a_file_from_other_weights_does_not_pass_parity(
    files: dict[str, Path], inputs: Inputs
) -> None:
    other = tiny_model(seed=1)

    assert not check_parity(other, 0, files["blitz"], inputs).passed


def odd_file(
    model: MoveNet, path: Path, names: list[str], opset: int, dynamic: bool
) -> Path:
    example = (
        torch.zeros(1, PLANES, 8, 8),
        torch.zeros(1, dtype=torch.long),
        torch.zeros(1, dtype=torch.long),
    )
    torch.onnx.export(
        BakedClass(model, 0),
        example,
        str(path),
        input_names=names,
        output_names=["logits"],
        dynamic_axes={n: {0: "batch"} for n in [*names, "logits"]} if dynamic else None,
        opset_version=opset,
        dynamo=False,
    )
    return path


def test_a_file_with_another_opset_a_fixed_batch_or_other_names_has_the_wrong_signature(
    tmp_path: Path, model: MoveNet
) -> None:
    names = ["boards", "elo_self", "elo_oppo"]
    odd = [
        odd_file(model, tmp_path / "older.onnx", names, 16, True),
        odd_file(model, tmp_path / "fixed.onnx", names, 17, False),
        odd_file(model, tmp_path / "renamed.onnx", ["x", "y", "z"], 17, True),
    ]

    for path in odd:
        with pytest.raises(ExportError, match="signature"):
            check_signature(path)


def test_a_checkpoint_that_is_not_one_of_ours_is_refused() -> None:
    good = checkpoint_payload(tiny_model())
    for bad in (
        {**good, "settings": {"plan": "z"}},
        {**good, "settings": {"nonsense": 1}},
        {k: v for k, v in good.items() if k != "model"},
        {**good, "model": {}},
    ):
        with pytest.raises(ExportError, match="does not hold a model"):
            build_model(bad)


def exported(tmp_path: Path, **options: Any) -> tuple[Path, Path]:
    out = tmp_path / "drive"
    export(
        write_checkpoint(tmp_path / "best.pt"),
        FIXTURE_PATH,
        out,
        tmp_path / "disk",
        CODE,
        log=lambda _: None,
        **options,
    )
    return out, tmp_path / "disk"


def test_the_job_publishes_both_files_and_a_record_that_scoring_can_check(
    tmp_path: Path, two_threads: None
) -> None:
    out, disk = exported(tmp_path)

    assert sorted(p.name for p in out.iterdir()) == [
        "blitz.onnx",
        "export.json",
        "rapid.onnx",
    ]
    assert list(disk.iterdir()) == []
    record = read_record(out)
    assert record["zip_sha256"] == CODE.zip_sha256 and record["commit"] == CODE.commit
    assert record["opset"] == 17 and record["tolerance"] == TOLERANCE
    assert record["checkpoint"]["epoch"] == 2
    assert record["checkpoint"]["parameters"] > 0
    assert all(record["parity"][n]["passed"] for n in FILE_NAMES)
    assert not (out / LOCK).exists()


@pytest.mark.parametrize("where", ["same", "work in out", "out in work", "linked"])
def test_equal_or_overlapping_output_and_work_folders_are_refused_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    checkpoint = write_checkpoint(tmp_path / "best.pt")
    out = tmp_path / "drive"
    out.mkdir()
    (out / "keep.txt").write_text("kept")
    link = tmp_path / "link"
    link.symlink_to(out)
    work = {
        "same": out,
        "work in out": out / "disk",
        "out in work": tmp_path,
        "linked": link,
    }[where]
    before = sorted((str(p), p.stat().st_mtime_ns) for p in tmp_path.rglob("*"))
    monkeypatch.setattr(exporter, "write_onnx", lambda *a: pytest.fail("exported"))

    with pytest.raises(ExportError, match="output folder and the work folder"):
        export(checkpoint, FIXTURE_PATH, out, work, CODE, log=lambda _: None)

    assert sorted((str(p), p.stat().st_mtime_ns) for p in tmp_path.rglob("*")) == before
    assert (out / "keep.txt").read_text() == "kept"
    assert not (out / LOCK).exists()


def test_a_folder_whose_export_was_scored_is_refused_before_anything_is_overwritten(
    tmp_path: Path, two_threads: None
) -> None:
    out, disk = exported(tmp_path)
    (out / SCORED).write_text("{}\n")
    before = {p.name: p.read_bytes() for p in out.iterdir()}

    with pytest.raises(ExportError, match="already scored"):
        exported(tmp_path)

    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
    assert not disk.exists() or list(disk.iterdir()) == []


def snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in folder.iterdir()}


def export_again(
    tmp_path: Path, checkpoint: Path | None = None, log: list[str] | None = None
) -> None:
    sink = [] if log is None else log
    export(
        checkpoint or tmp_path / "best.pt",
        FIXTURE_PATH,
        tmp_path / "drive",
        tmp_path / "disk",
        CODE,
        log=sink.append,
    )


def test_a_folder_that_holds_an_export_of_the_same_checkpoint_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, two_threads: None
) -> None:
    out, disk = exported(tmp_path)
    before = snapshot(out)
    monkeypatch.setattr(exporter, "write_onnx", lambda *a: pytest.fail("exported"))
    lines: list[str] = []

    export_again(tmp_path, log=lines)

    assert snapshot(out) == before
    assert list(disk.iterdir()) == []
    assert not (out / LOCK).exists()
    assert any("already holds an export of this checkpoint" in n for n in lines)


def test_a_different_checkpoint_is_exported_as_before(
    tmp_path: Path, two_threads: None
) -> None:
    out, _ = exported(tmp_path)
    first = read_record(out)["checkpoint"]["sha256"]

    export_again(tmp_path, write_checkpoint(tmp_path / "other.pt", seed=1))

    assert read_record(out)["checkpoint"]["sha256"] != first


@pytest.mark.parametrize("damage", ["file", "record", "parity", "gone"])
def test_an_export_that_does_not_match_its_record_is_made_again(
    tmp_path: Path, two_threads: None, damage: str
) -> None:
    out, _ = exported(tmp_path)
    good = snapshot(out)
    record = json.loads((out / "export.json").read_text())
    if damage == "file":
        (out / "rapid.onnx").write_bytes(b"changed")
    elif damage == "record":
        (out / "export.json").write_text("{}")
    elif damage == "parity":
        record["parity"]["blitz"]["passed"] = False
        (out / "export.json").write_text(json.dumps(record))
    else:
        (out / "blitz.onnx").unlink()

    export_again(tmp_path)

    assert {n: b for n, (b, _) in snapshot(out).items()} == {
        n: b for n, (b, _) in good.items()
    }


def test_a_checkpoint_that_cannot_be_read_is_not_taken_for_an_export_of_itself(
    tmp_path: Path, two_threads: None
) -> None:
    out, _ = exported(tmp_path)

    with pytest.raises(CheckpointError):
        export_again(tmp_path, tmp_path / "missing.pt")


def test_a_file_that_fails_parity_stops_the_job_before_anything_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, two_threads: None
) -> None:
    real = exporter.write_onnx
    monkeypatch.setattr(exporter, "write_onnx", lambda m, number, t: real(m, 0, t))

    with pytest.raises(ExportError, match="rapid.onnx does not match"):
        exported(tmp_path)

    assert sorted(p.name for p in (tmp_path / "drive").iterdir()) == []


def test_a_checkpoint_with_anything_but_tensors_in_it_is_never_unpickled(
    tmp_path: Path, two_threads: None
) -> None:
    ran = tmp_path / "ran"

    class Payload:
        def __reduce__(self) -> tuple[Any, tuple[Any, ...]]:
            return (ran.write_text, ("code ran",))

    path = tmp_path / "best.pt"
    with path.open("wb") as handle:
        pickle.dump({"model": Payload()}, handle)
    torch.save(checkpoint_payload(tiny_model()), tmp_path / "ok.pt")

    with pytest.raises(CheckpointError):
        export(path, FIXTURE_PATH, tmp_path / "o", tmp_path / "d", CODE)

    assert not ran.exists()


def test_the_command_passes_its_arguments_and_refuses_bad_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(exporter, "export", lambda *args: seen.append(args))
    arguments = [
        "--checkpoint", "best.pt", "--fixture", "f.json", "--out-dir", "o",
        "--work-dir", "w", "--zip-sha256", "a" * 64, "--commit", "b" * 40,
        "--break-lock",
    ]  # fmt: skip

    assert main(arguments) == 0
    assert seen == [(Path("best.pt"), Path("f.json"), Path("o"), Path("w"), CODE, True)]
    with pytest.raises(SystemExit):
        main([*arguments[:-5], "--zip-sha256", "xyz", "--commit", "b" * 40])


def test_the_record_check_refuses_a_missing_folder_a_changed_file_and_a_failed_parity(
    tmp_path: Path, two_threads: None
) -> None:
    out, _ = exported(tmp_path)
    with pytest.raises(RecordError):
        read_record(tmp_path / "nowhere")

    (out / "rapid.onnx").write_bytes(b"not the same")
    with pytest.raises(RecordError, match="not the file"):
        read_record(out)

    record = json.loads((out / "export.json").read_text())
    record["parity"]["blitz"]["passed"] = False
    (out / "export.json").write_text(json.dumps(record))
    with pytest.raises(RecordError, match="blitz export did not pass"):
        read_record(out)


def test_parity_results_are_plain_numbers() -> None:
    assert Parity(1, 0.0, 0.0, True, True).passed
