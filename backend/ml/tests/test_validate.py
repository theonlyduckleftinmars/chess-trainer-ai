import inspect
import json
import re
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch

import ml.evaluate as evaluation
import ml.stockfish as stockfish_module
import ml.validate as validation
from app.judging import bucket
from ml import scoring
from ml.data import Code
from ml.evaluate import EvaluationError, GateError, evaluate, read_columns
from ml.export_record import RecordError, sha256_of
from ml.folder import DataError, check_validation
from ml.interval import paired_interval
from ml.lock import LockHeld
from ml.onnx_runtime import open_model
from ml.partial import PartialError
from ml.report import group_label, interval_text
from ml.scoring import Scores
from ml.validate import (
    COUNT_COLUMNS,
    LOCK,
    REPORT,
    Options,
    ValidationError,
    ValidationPaths,
    validate,
)
from tests.eval_support import tiny_architecture
from tests.evaluate_support import (
    FirstLegal,
    World,
    make_world,
    options_with,
    write_maia_stand_in,
)
from tests.training_support import CODE

pytestmark = pytest.mark.usefixtures("tiny_architecture")
__all__ = ["tiny_architecture"]

SCORE_FILES = [
    "validation-scores-ours-blitz.json",
    "validation-scores-maia-blitz.json",
    "validation-scores-ours-rapid.json",
    "validation-scores-maia-rapid.json",
]


@pytest.fixture(scope="module", autouse=True)
def two_threads() -> Iterator[None]:
    before = torch.get_num_threads()
    torch.set_num_threads(2)
    yield
    torch.set_num_threads(before)


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory, tiny_architecture: None) -> World:
    return make_world(tmp_path_factory.mktemp("validate"))


def paths_of(world: World, tmp_path: Path, name: str = "val") -> ValidationPaths:
    return ValidationPaths(
        world.paths.data_dir,
        world.paths.ours_dir,
        world.paths.maia_dir,
        world.paths.fixture,
        tmp_path / name,
        tmp_path / f"{name}-disk",
    )


def run(
    world: World,
    tmp_path: Path,
    name: str = "val",
    log: Callable[[str], None] = lambda _: None,
    code: Code = CODE,
    **changes: Any,
) -> str:
    paths = changes.pop("paths", None) or paths_of(world, tmp_path, name)
    return validate(paths, code, Options(**changes), log=log)


def snapshot(*folders: Path) -> dict[str, bytes | None]:
    return {
        str(p): (p.read_bytes() if p.is_file() else None)
        for folder in folders
        for p in sorted([folder, *folder.rglob("*")])
    }


def validation_rows(world: World) -> dict[str, list[Any]]:
    files = check_validation(world.paths.data_dir).files
    rows: dict[str, list[Any]] = pa.concat_tables(
        [pq.read_table(f) for f in files]
    ).to_pydict()
    return rows


def saved_hits(folder: Path, who: str, name: str) -> tuple[np.ndarray, np.ndarray]:
    found = json.loads((folder / f"validation-scores-{who}-{name}.json").read_text())
    return np.array(found["top1"], np.bool_), np.array(found["top3"], np.bool_)


def section(text: str, name: str) -> str:
    return text.split(f"== {name}:")[1].split("\n== ")[0].split("\nOverall")[0]


def test_the_report_says_what_it_is_gives_no_verdict_and_uses_no_stockfish(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*arguments: Any, **keywords: Any) -> Any:
        raise AssertionError("Stockfish was used")

    monkeypatch.setattr(evaluation, "best_moves", boom)
    monkeypatch.setattr(stockfish_module, "started", boom)

    text = run(world, tmp_path)

    assert (tmp_path / "val" / REPORT).read_text() == text
    assert text.startswith("Chess Coach validation scoring\n")
    assert "This is the validation split. It is not the test split" in text
    assert "nothing here is a verdict" in " ".join(text.split())
    assert not re.search(r"beats|within a point|worse|Stockfish", text, re.I)
    assert "Test split" not in text and "evaluation report" not in text
    assert "Accuracy target" not in text and "Verdicts" not in text
    assert len(re.findall(r"^== (blitz|rapid): ", text, re.M)) == 2
    assert not (tmp_path / "val" / LOCK).exists()
    assert list((tmp_path / "val-disk").iterdir()) == []


def test_the_report_gives_the_facts_that_say_which_split_files_and_run_it_is(
    world: World, tmp_path: Path
) -> None:
    text = run(world, tmp_path)
    record = json.loads((world.paths.ours_dir / "export.json").read_text())
    data = world.paths.data_dir
    split = check_validation(data)
    rows = validation_rows(world)
    hits = sum(
        int(saved_hits(tmp_path / "val", "ours", n)[0].sum())
        for n in ("blitz", "rapid")
    )

    assert "Month: 2026-11" in text
    assert f"Data card SHA-256: {sha256_of(data / 'data_card.txt')}" in text
    assert f"Validation shards SHA-256: {evaluation.shards_sha256(split)}" in text
    assert f"Validation rows: {len(rows['fen'])} (D86 records 1,004,836" in text
    assert f"Code zip SHA-256: {CODE.zip_sha256}" in text
    assert f"Commit: {CODE.commit}" in text
    assert f"Export made by zip: {record['zip_sha256']}" in text
    assert f"Export commit: {record['commit']}" in text
    made = record["checkpoint"]
    assert f"Checkpoint SHA-256: {made['sha256']}" in text
    assert "Checkpoint epoch, plan and parameters: 2, a, " in text
    assert f", {made['parameters']}\n" in text
    assert (
        f"Checkpoint validation_top1 from training: {made['validation_top1']}" in text
    )
    for entry in record["files"].values():
        assert entry["sha256"] in text
    for name in ("blitz", "rapid"):
        assert f"{name} {sha256_of(world.maia_dir / f'{name}.onnx')}" in text
    assert "Maia-2 fixture: 61 positions per model, top 3 within 0.0001" in text
    pooled = f"Our top-1 pooled over all rows: {hits / len(rows['fen']):.4f}, "
    assert pooled in text
    lines = text.splitlines()
    top1 = next(n for n, line in enumerate(lines) if "validation_top1 from" in line)
    assert lines[top1 + 1].startswith("Our top-1 pooled over all rows")


def test_every_file_it_writes_starts_with_validation_and_nothing_else_is_written(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)

    names = sorted(p.name for p in (tmp_path / "val").iterdir())
    assert names == sorted([REPORT, *SCORE_FILES])
    assert all(name.startswith("validation") for name in names)
    assert not list(tmp_path.rglob("scored.json"))
    assert not list(tmp_path.rglob("scores-*.json"))


def test_the_lock_a_dead_run_leaves_is_its_own_and_starts_with_validation(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "val").mkdir()
    (tmp_path / "val" / LOCK).write_text("started 2026-12-10T10:00:00+00:00\n")

    with pytest.raises(LockHeld, match="holds validation.lock"):
        run(world, tmp_path)
    assert "Validation rows" in run(world, tmp_path, break_lock=True)
    assert not (tmp_path / "val" / LOCK).exists()
    assert LOCK.startswith("validation")


def test_with_every_train_and_test_shard_overwritten_by_junk_the_run_completes(
    world: World, tmp_path: Path
) -> None:
    expected = run(world, tmp_path)
    copy = tmp_path / "data"
    shutil.copytree(world.paths.data_dir, copy)
    for split in ("train", "test"):
        for shard in (copy / split).glob("*.parquet"):
            shard.write_bytes(b"not a parquet file")

    text = run(
        world,
        tmp_path,
        "other",
        paths=paths_of(world, tmp_path, "other")._replace(data_dir=copy),
    )

    assert text == expected


def watched(monkeypatch: pytest.MonkeyPatch) -> tuple[list[Path], list[list[str]]]:
    """The model files that were opened and the columns each read of the shards asked
    for.
    """
    opened: list[Path] = []
    reads: list[list[str]] = []
    real_open, real_read = open_model, read_columns

    def opening(path: Path, threads: int = 1) -> Any:
        opened.append(path)
        return real_open(path, threads)

    def read(files: Any, columns: list[str]) -> Any:
        reads.append(columns)
        return real_read(files, columns)

    monkeypatch.setattr(evaluation, "open_model", opening)
    monkeypatch.setattr(validation, "read_columns", read)
    return opened, reads


def data_copy(world: World, tmp_path: Path) -> Path:
    copy = tmp_path / "data"
    shutil.copytree(world.paths.data_dir, copy)
    return copy


def test_a_validation_shard_replaced_by_a_test_shard_is_refused_before_a_model_opens(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = data_copy(world, tmp_path)
    shutil.copyfile(
        copy / "test" / "shard-00000.parquet",
        copy / "validation" / "shard-00002.parquet",
    )
    opened, reads = watched(monkeypatch)

    with pytest.raises(
        ValidationError, match="do not hold the rows the manifest counts"
    ):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(data_dir=copy))

    assert opened == [] and reads == [COUNT_COLUMNS]
    assert not (tmp_path / "val" / REPORT).exists()
    assert not (tmp_path / "val" / LOCK).exists()
    assert not list((tmp_path / "val").glob("validation-scores-*"))


def edit_counts(copy: Path, change: Callable[[dict[str, int]], None]) -> None:
    path = copy / "manifest.json"
    manifest = json.loads(path.read_text())
    change(manifest["counts"]["rows"])
    path.write_text(json.dumps(manifest))


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows.update({"validation|blitz|5|11-20": 5}),
        lambda rows: rows.pop("validation|rapid|7|11-20"),
        lambda rows: rows.update({"validation|blitz|0|11-20": 4}),
        lambda rows: rows.update(
            {"validation|blitz|5|11-20": 3, "validation|blitz|6|11-20": 5}
        ),
    ],
    ids=["one more", "one missing", "an extra count", "same total, other groups"],
)
def test_a_count_that_differs_from_the_manifest_is_refused_before_a_model_opens(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[dict[str, int]], None],
) -> None:
    copy = data_copy(world, tmp_path)
    edit_counts(copy, change)
    opened, reads = watched(monkeypatch)

    with pytest.raises(ValidationError, match="Nothing was scored"):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(data_dir=copy))

    assert opened == [] and reads == [COUNT_COLUMNS]
    assert not (tmp_path / "val" / REPORT).exists()


def test_a_shard_that_holds_another_number_of_rows_than_the_manifest_is_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = data_copy(world, tmp_path)
    shutil.copyfile(
        copy / "train" / "shard-00000.parquet",
        copy / "validation" / "shard-00002.parquet",
    )
    opened, reads = watched(monkeypatch)

    with pytest.raises(DataError, match="does not hold"):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(data_dir=copy))

    assert opened == [] and reads == []


def test_maia_files_that_fail_the_fixture_stop_the_run_before_any_position_is_read(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other-maia"
    write_maia_stand_in(other, 2, tmp_path / "unused.json")
    _, reads = watched(monkeypatch)

    with pytest.raises(
        GateError, match="do not match the fixture, at \\['blitz position"
    ):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(maia_dir=other))

    assert reads == [COUNT_COLUMNS]
    assert not (tmp_path / "val" / REPORT).exists()
    assert not (tmp_path / "val" / LOCK).exists()
    assert not list((tmp_path / "val").glob("validation-scores-*"))


def test_the_count_columns_are_read_first_then_every_column_with_four_models_open(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened, reads = watched(monkeypatch)

    run(world, tmp_path)

    assert reads == [COUNT_COLUMNS, evaluation.COLUMNS]
    assert len(opened) == 4
    assert set(COUNT_COLUMNS) == {"time_class", "mover_rating", "half_move"}


def test_rows_that_read_differently_the_second_time_are_refused_before_any_scoring(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = read_columns

    def changed_on_the_second_read(files: Any, columns: list[str]) -> pa.Table:
        table: pa.Table = real(files, columns)
        if columns == COUNT_COLUMNS:
            return table
        classes = table.column("time_class").to_pylist()
        classes[0] = "rapid" if classes[0] == "blitz" else "blitz"
        return table.set_column(
            table.schema.get_field_index("time_class"), "time_class", pa.array(classes)
        )

    monkeypatch.setattr(validation, "read_columns", changed_on_the_second_read)

    with pytest.raises(
        ValidationError, match="do not hold the rows the manifest counts"
    ):
        run(world, tmp_path)

    assert not (tmp_path / "val" / REPORT).exists()
    assert not list((tmp_path / "val").glob("validation-scores-*"))


def test_a_missing_model_file_or_a_changed_export_is_refused_before_scoring(
    world: World, tmp_path: Path
) -> None:
    broken = tmp_path / "maia"
    shutil.copytree(world.maia_dir, broken)
    (broken / "rapid.onnx").unlink()
    with pytest.raises(EvaluationError, match=r"rapid.onnx is missing from maia"):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(maia_dir=broken))

    changed = tmp_path / "ours"
    shutil.copytree(world.paths.ours_dir, changed)
    (changed / "blitz.onnx").write_bytes(b"changed")
    with pytest.raises(RecordError, match="not the file"):
        run(
            world,
            tmp_path,
            "two",
            paths=paths_of(world, tmp_path, "two")._replace(ours_dir=changed),
        )
    assert not (tmp_path / "val" / REPORT).exists()


def test_the_export_maia_and_data_folders_are_byte_for_byte_the_same_after_a_run(
    world: World, tmp_path: Path
) -> None:
    folders = (world.paths.ours_dir, world.maia_dir, world.paths.data_dir)
    fixture = world.fixture.read_bytes()
    before = snapshot(*folders)

    run(world, tmp_path)

    assert snapshot(*folders) == before
    assert world.fixture.read_bytes() == fixture
    assert not (world.paths.ours_dir / "scored.json").exists()
    assert not list(tmp_path.rglob("scored.json"))


def test_after_a_validation_run_evaluate_still_scores_that_export_once(
    world: World, tmp_path: Path
) -> None:
    ours = tmp_path / "ours"
    shutil.copytree(world.paths.ours_dir, ours)
    run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(ours_dir=ours))
    assert not (ours / "scored.json").exists()
    paths = world.paths._replace(
        ours_dir=ours, out_dir=tmp_path / "eval", work_dir=tmp_path / "eval-disk"
    )

    text = evaluate(paths, CODE, options_with(FirstLegal()), log=lambda _: None)

    assert "Positions scored: 36 of 36, the whole test split" in text
    assert (ours / "scored.json").exists()
    with pytest.raises(EvaluationError, match="export was already scored"):
        evaluate(
            paths._replace(out_dir=tmp_path / "eval2"),
            CODE,
            options_with(FirstLegal()),
            log=lambda _: None,
        )


@pytest.mark.parametrize("field", ["out_dir", "work_dir"])
@pytest.mark.parametrize("kind", ["export", "Maia-2", "data"])
def test_the_export_maia_and_data_folders_are_never_the_output_or_the_work_folder(
    world: World, tmp_path: Path, field: str, kind: str
) -> None:
    owned = {
        "export": world.paths.ours_dir,
        "Maia-2": world.maia_dir,
        "data": world.paths.data_dir,
    }
    taken = owned[kind]
    before = snapshot(*owned.values())

    for where in (taken, taken / "inside", taken.parent):
        with pytest.raises(ValidationError, match="overlaps the"):
            run(
                world,
                tmp_path,
                paths=paths_of(world, tmp_path)._replace(**{field: where}),
            )

    assert snapshot(*owned.values()) == before
    assert not any(taken.rglob(LOCK))


@pytest.mark.parametrize("where", ["same", "work in out", "out in work"])
def test_equal_or_overlapping_output_and_work_folders_are_refused_first(
    world: World, tmp_path: Path, where: str
) -> None:
    out = tmp_path / "val"
    work = {"same": out, "work in out": out / "disk", "out in work": tmp_path}[where]
    before = snapshot(tmp_path)

    with pytest.raises(ValidationError, match="output folder and the work folder"):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(work_dir=work))

    assert snapshot(tmp_path) == before


@pytest.mark.parametrize(
    "held",
    [
        "report.txt",
        "stockfish_results.json",
        "scores-ours-blitz.json",
        "scores-maia-rapid.json",
    ],
)
def test_an_output_folder_that_holds_an_evaluations_files_is_refused(
    world: World, tmp_path: Path, held: str
) -> None:
    (tmp_path / "val").mkdir()
    (tmp_path / "val" / held).write_text("{}")

    with pytest.raises(
        ValidationError, match=f"holds an evaluation's files \\({held}\\)"
    ):
        run(world, tmp_path)

    assert [p.name for p in (tmp_path / "val").iterdir()] == [held]


def test_the_folder_of_a_real_evaluation_is_refused_as_the_output_folder(
    world: World, tmp_path: Path
) -> None:
    ours = tmp_path / "ours"
    shutil.copytree(world.paths.ours_dir, ours)
    paths = world.paths._replace(
        ours_dir=ours, out_dir=tmp_path / "eval", work_dir=tmp_path / "eval-disk"
    )
    evaluate(paths, CODE, options_with(FirstLegal()), log=lambda _: None)
    before = snapshot(tmp_path / "eval")

    with pytest.raises(ValidationError, match="holds an evaluation's files"):
        run(
            world,
            tmp_path,
            paths=paths_of(world, tmp_path)._replace(out_dir=tmp_path / "eval"),
        )

    assert snapshot(tmp_path / "eval") == before


def dropped_in_scoring(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, calls: int = 3
) -> None:
    real, seen = scoring.score_rows, list[int]()

    def dies(*arguments: Any, **keywords: Any) -> Scores:
        seen.append(1)
        if len(seen) == calls:
            raise RuntimeError("the session ended")
        return real(*arguments, **keywords)

    with monkeypatch.context() as patch:
        patch.setattr(evaluation, "score_rows", dies)
        with pytest.raises(RuntimeError):
            run(world, tmp_path)


def test_a_stopped_run_resumes_from_its_saved_passes_to_the_same_report(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = run(world, tmp_path, "straight")
    dropped_in_scoring(world, tmp_path, monkeypatch)
    assert sorted(p.name for p in (tmp_path / "val").iterdir()) == sorted(
        SCORE_FILES[:2]
    )
    labels: list[str] = []
    real = scoring.score_rows

    def spy(infer: Any, rows: Any, *arguments: Any, **keywords: Any) -> Scores:
        labels.append(keywords["progress"].label)
        return real(infer, rows, *arguments, **keywords)

    monkeypatch.setattr(evaluation, "score_rows", spy)
    lines: list[str] = []

    text = run(world, tmp_path, log=lines.append)

    assert text == expected
    assert labels == ["ours rapid", "Maia-2 rapid"]
    assert "ours blitz: scores found in validation-scores-ours-blitz.json" in lines
    assert sorted(p.name for p in (tmp_path / "val").iterdir()) == sorted(
        [REPORT, *SCORE_FILES]
    )
    assert not (tmp_path / "val" / LOCK).exists()


def test_a_finished_folder_run_again_gives_the_same_report_without_scoring(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = run(world, tmp_path)
    monkeypatch.setattr(
        evaluation, "score_rows", lambda *a, **k: pytest.fail("scored again")
    )

    assert run(world, tmp_path) == first


def test_the_saved_passes_carry_the_split_the_shards_the_model_the_zip_and_the_commit(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)

    saved = json.loads((tmp_path / "val" / SCORE_FILES[0]).read_text())
    assert saved["identity"]["split"] == "validation"
    assert saved["identity"]["shards"] == evaluation.shards_sha256(
        check_validation(world.paths.data_dir)
    )
    assert saved["identity"]["model"] == sha256_of(world.paths.ours_dir / "blitz.onnx")
    assert saved["identity"]["zip_sha256"] == CODE.zip_sha256
    assert saved["identity"]["commit"] == CODE.commit
    assert set(saved["identity"]) == {
        "split",
        "shards",
        "model",
        "zip_sha256",
        "commit",
    }


@pytest.mark.parametrize(
    "field", ["split", "shards", "model", "zip_sha256", "commit", "seed", "per_cell"]
)
def test_saved_passes_from_another_split_shard_set_model_or_zip_are_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    path = tmp_path / "val" / SCORE_FILES[0]
    saved = json.loads(path.read_text())
    saved["identity"][field] = "test" if field == "split" else "something else"
    path.write_text(json.dumps(saved))

    with pytest.raises(PartialError, match=f"differs in: .*{field}"):
        run(world, tmp_path)

    assert not (tmp_path / "val" / REPORT).exists()


def test_passes_saved_under_another_zip_or_commit_are_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    other = Code("c" * 64, "d" * 40)

    with pytest.raises(PartialError, match="differs in: zip_sha256, commit"):
        run(world, tmp_path, code=other)


def test_passes_saved_for_another_shard_set_are_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    copy = data_copy(world, tmp_path)
    card = copy / "data_card.txt"
    card.write_text(card.read_text() + "\n")

    with pytest.raises(PartialError, match="differs in: shards"):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(data_dir=copy))


def test_passes_that_do_not_fit_the_positions_and_every_bad_file_are_named_at_once(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)
    folder = tmp_path / "val"
    for name, change in (
        (SCORE_FILES[0], {"top1": [True]}),
        (SCORE_FILES[2], {"loss": "nan"}),
    ):
        saved = json.loads((folder / name).read_text())
        (folder / name).write_text(json.dumps({**saved, **change}))
    saved = json.loads((folder / SCORE_FILES[3]).read_text())
    (folder / SCORE_FILES[3]).write_text(
        json.dumps({**saved, "identity": {**saved["identity"], "commit": "x"}})
    )

    with pytest.raises(PartialError) as refused:
        run(world, tmp_path)

    message = str(refused.value)
    for name in (SCORE_FILES[0], SCORE_FILES[2], SCORE_FILES[3]):
        assert name in message
    assert SCORE_FILES[1] not in message
    assert message.count("do not fit") == 2 and message.count("differs in") == 1


class Arrays(NamedTuple):
    groups: np.ndarray
    opponents: np.ndarray
    games: np.ndarray
    half: np.ndarray
    ours1: np.ndarray
    ours3: np.ndarray
    maia1: np.ndarray
    maia3: np.ndarray


def arrays_of(world: World, folder: Path, name: str) -> Arrays:
    """One time class's arrays built by hand from the saved passes and the shards."""
    rows = validation_rows(world)
    keep = [i for i, c in enumerate(rows["time_class"]) if c == name]
    ours1, ours3 = saved_hits(folder, "ours", name)
    maia1, maia3 = saved_hits(folder, "maia", name)
    return Arrays(
        np.array([bucket(rows["mover_rating"][i]) for i in keep], np.int64),
        np.array([bucket(rows["opponent_rating"][i]) for i in keep], np.int64),
        np.unique([rows["game_hash"][i] for i in keep], return_inverse=True)[1],
        np.array([rows["half_move"][i] for i in keep]),
        ours1,
        ours3,
        maia1,
        maia3,
    )


def line_of(part: str, label: str) -> str:
    found = re.search(rf"^  {re.escape(label)} +\d+ .*$", part, re.M)
    assert found is not None, label
    return found.group(0)


@pytest.mark.parametrize("name", ["blitz", "rapid"])
def test_the_macro_far_and_lowest_lines_are_paired_interval_on_the_saved_arrays(
    world: World, tmp_path: Path, name: str
) -> None:
    text = run(world, tmp_path)
    a = arrays_of(world, tmp_path / "val", name)
    part = section(text, name)

    for label, ours, maia in (
        ("macro top-1", a.ours1, a.maia1),
        ("macro top-3", a.ours3, a.maia3),
    ):
        expected = paired_interval(ours, maia, a.groups, a.games)
        found = line_of(part, label)
        assert found.endswith(
            f"{expected.difference:+6.2f}   {interval_text(expected)}"
        )
        assert f" {len(a.groups)} " in found
    far = np.abs(a.groups - a.opponents) >= 2
    if far.any():
        expected = paired_interval(
            a.ours1[far], a.maia1[far], a.groups[far], a.games[far]
        )
        found = line_of(part, "far positions, macro top-1")
        assert found.endswith(interval_text(expected))
        assert f" {far.sum()} " in found
    else:
        assert "far positions, macro top-1: no such positions" in part
    differences = {
        int(g): a.ours1[a.groups == g].mean() - a.maia1[a.groups == g].mean()
        for g in np.unique(a.groups)
    }
    lowest = min(differences, key=lambda g: differences[g])
    found = line_of(part, f"lowest group, {group_label(lowest)}")
    assert f"{100 * differences[lowest]:+6.2f}" in found


@pytest.mark.parametrize("name", ["blitz", "rapid"])
def test_the_group_and_band_lines_match_figures_built_by_hand(
    world: World, tmp_path: Path, name: str
) -> None:
    text = run(world, tmp_path)
    a = arrays_of(world, tmp_path / "val", name)
    part = section(text, name)

    for number in np.unique(a.groups):
        mine = a.groups == number
        found = line_of(part, group_label(int(number)))
        expected = paired_interval(
            a.ours1[mine], a.maia1[mine], a.groups[mine], a.games[mine]
        )
        assert f" {mine.sum()} " in found
        assert (
            f"{100 * a.ours1[mine].mean():6.2f}   {100 * a.maia1[mine].mean():6.2f}"
            in found
        )
        assert found.endswith(
            f"{expected.difference:+6.2f}   {interval_text(expected)}"
        )
    band = (a.half >= 11) & (a.half < 21)
    expected = paired_interval(
        a.ours1[band], a.maia1[band], np.zeros(band.sum(), np.int64), a.games[band]
    )
    found = line_of(part, "11-20")
    assert f" {band.sum()} " in found
    assert found.endswith(f"{expected.difference:+6.2f}   {interval_text(expected)}")
    assert band.all()


def test_nothing_that_names_a_position_reaches_the_report_or_the_log(
    world: World, tmp_path: Path
) -> None:
    lines: list[str] = []
    text = run(world, tmp_path, log=lines.append)
    rows = validation_rows(world)
    everything = text + "\n".join(lines)

    for fen in rows["fen"]:
        assert fen not in everything
    for key in set(rows["game_hash"]):
        assert key not in everything
    for move in set(rows["move"]):
        assert not re.search(rf"(?<![0-9a-zA-Z]){move}(?![0-9a-zA-Z])", everything)
    assert lines[0] == f"Scoring all {len(rows['fen'])} validation positions"
    assert all(re.match(r"^(ours|Maia-2) (blitz|rapid): ", line) for line in lines[1:])


BASE = [
    "--data-dir", "d", "--ours-dir", "o", "--maia-dir", "m", "--out-dir", "r",
    "--work-dir", "w", "--fixture", "f.json", "--zip-sha256", "a" * 64,
    "--commit", "b" * 40,
]  # fmt: skip


def test_the_command_reads_its_folders_and_takes_no_split_shard_subsample_or_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(validation, "validate", lambda *args: seen.append(args))

    assert validation.main(BASE) == 0
    assert seen[-1] == (
        ValidationPaths(
            Path("d"), Path("o"), Path("m"), Path("f.json"), Path("r"), Path("w")
        ),
        CODE,
        Options(2, False),
    )
    validation.main([*BASE, "--threads", "4", "--break-lock"])
    assert seen[-1][2] == Options(4, True)
    for extra in (
        ["--split", "test"],
        ["--per-cell", "20000"],
        ["--shard", "1"],
        ["--shards", "1"],
        ["--filter", "x"],
        ["--stockfish", "sf"],
        ["--benchmark", "b.json"],
        ["--whole-split"],
    ):
        with pytest.raises(SystemExit):
            validation.main([*BASE, *extra])
    assert list(inspect.signature(validate).parameters) == [
        "paths",
        "code",
        "options",
        "log",
    ]
    assert set(Options.__dataclass_fields__) == {"threads", "break_lock"}
    assert not {"split", "shards", "per_cell"} & set(ValidationPaths._fields)


def test_the_split_is_a_constant_and_the_default_log_is_evaluates() -> None:
    assert validation.SPLIT == "validation"
    assert inspect.signature(validate).parameters["log"].default is evaluation.say


def test_an_export_record_that_lacks_the_checkpoints_facts_stops_the_run_first(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ours = tmp_path / "ours"
    shutil.copytree(world.paths.ours_dir, ours)
    record = json.loads((ours / "export.json").read_text())
    del record["checkpoint"]["settings"]
    (ours / "export.json").write_text(json.dumps(record))
    opened, reads = watched(monkeypatch)

    with pytest.raises(ValidationError, match="export.json lacks the checkpoint's"):
        run(world, tmp_path, paths=paths_of(world, tmp_path)._replace(ours_dir=ours))

    assert opened == [] and reads == []
    assert not (tmp_path / "val" / LOCK).exists()
