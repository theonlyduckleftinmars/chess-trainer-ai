import json
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch

import ml.evaluate as evaluation
from ml import interval, scoring
from ml.batches import DataError
from ml.evaluate import REPORT, EvaluationError, GateError, Options, Paths, evaluate
from ml.export_record import RecordError
from ml.lock import LOCK, LockHeld
from ml.scoring import Scores
from ml.subsample import MIN_PER_CELL, STOCKFISH_PER_CELL
from tests.eval_support import tiny_architecture
from tests.evaluate_support import (
    BENCHMARK,
    FirstLegal,
    World,
    make_world,
    options_with,
    write_maia_stand_in,
)
from tests.training_support import CODE

pytestmark = pytest.mark.usefixtures("tiny_architecture")
__all__ = ["tiny_architecture"]


@pytest.fixture(scope="module", autouse=True)
def two_threads() -> Iterator[None]:
    before = torch.get_num_threads()
    torch.set_num_threads(2)
    yield
    torch.set_num_threads(before)


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> World:
    return make_world(tmp_path_factory.mktemp("evaluate"))


def moved(paths: Paths, tmp_path: Path, name: str = "out") -> Paths:
    return paths._replace(out_dir=tmp_path / name, work_dir=tmp_path / f"{name}-disk")


def run(world: World, tmp_path: Path, name: str = "out", **changes: Any) -> str:
    engine = changes.pop("engine", FirstLegal())
    return evaluate(
        moved(changes.pop("paths", world.paths), tmp_path, name),
        CODE,
        options_with(engine, **changes),
        log=lambda _: None,
    )


def test_the_report_lists_a_verdict_per_time_class_and_what_was_scored(
    world: World, tmp_path: Path
) -> None:
    engine = FirstLegal()
    text = run(world, tmp_path, engine=engine)

    assert (tmp_path / "out" / REPORT).read_text() == text
    verdicts = re.findall(
        r"^  (blitz|rapid): (beats|within a point|worse)$", text, re.M
    )
    assert [name for name, _ in verdicts] == ["blitz", "rapid"]
    assert "Positions scored: 36 of 36, 10000 per cell" in text
    assert "Stockfish positions: 36" in text
    assert "Stockfish: Stockfish 19, 250,000 nodes, 1 thread, 64 MB hash" in text
    assert "Maia-2 fixture: 61 positions per model, top 3 within 0.0001" in text
    assert "== Benchmark games: 18 games ==" in text
    assert len(engine.asked) == 36
    assert not (tmp_path / "out" / LOCK).exists()
    assert list((tmp_path / "out-disk").iterdir()) == []


def test_every_class_shows_its_intervals_the_accuracy_target_and_the_bands(
    world: World, tmp_path: Path
) -> None:
    text = run(world, tmp_path)

    assert text.count("95% interval of the diff") == 2
    assert text.count("Accuracy target (macro top-1 at least 48%") == 2
    assert text.count("By half-move band (positions pooled)") == 2
    assert text.count("By the mover's clock band (positions pooled)") == 2
    assert re.search(r"^  (11-20|21-30|31-40|41-60|61\+) +\d+ ", text, re.M)
    assert re.search(
        r"^  (30-59 s|60-119 s|120-299 s|300-599 s|600\+ s) +\d+ ", text, re.M
    )


def test_the_report_names_the_files_it_scored_by_their_hashes(
    world: World, tmp_path: Path
) -> None:
    text = run(world, tmp_path)
    record = json.loads((world.paths.ours_dir / "export.json").read_text())

    for entry in record["files"].values():
        assert entry["sha256"] in text
    assert record["checkpoint"]["sha256"] in text
    assert CODE.zip_sha256 in text and CODE.commit in text


def test_only_the_test_shards_are_ever_opened(world: World, tmp_path: Path) -> None:
    copy = tmp_path / "data"
    shutil.copytree(world.paths.data_dir, copy)
    for split in ("train", "validation"):
        for shard in (copy / split).glob("*.parquet"):
            shard.write_bytes(b"not a parquet file")

    text = run(world, tmp_path, paths=world.paths._replace(data_dir=copy))

    assert "Positions scored: 36 of 36" in text


def test_the_test_split_is_scored_once_per_folder_and_gives_the_same_report_elsewhere(
    world: World, tmp_path: Path
) -> None:
    first = run(world, tmp_path)

    with pytest.raises(EvaluationError, match="scored once"):
        run(world, tmp_path)
    assert run(world, tmp_path, "other") == first


def test_both_models_score_the_same_positions_in_the_same_order(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, list[str]]] = []
    real = scoring.score_rows

    def spy(infer: Any, rows: Any, *args: Any) -> Scores:
        seen.append((str(id(infer)), list(rows["fen"])))
        return real(infer, rows, *args)

    monkeypatch.setattr(evaluation, "score_rows", spy)
    run(world, tmp_path, per_cell=None)

    positions = [fens for _, fens in seen[:4]]
    assert positions[0] == positions[1] and positions[2] == positions[3]
    assert len({i for i, _ in seen[:4]}) == 4
    assert len(positions[0]) + len(positions[2]) == 36


def test_each_interval_treats_the_games_of_a_time_class_as_its_units(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[Any, ...]] = []
    real = interval.paired_interval

    def spy(*arguments: Any) -> Any:
        calls.append(arguments)
        return real(*arguments)

    monkeypatch.setattr(evaluation, "paired_interval", spy)
    run(world, tmp_path, per_cell=None)

    shards = sorted((world.paths.data_dir / "test").glob("*.parquet"))
    table = pa.concat_tables([pq.read_table(f) for f in shards]).to_pydict()
    for number, name in enumerate(("blitz", "rapid")):
        hashes = [
            g
            for g, c in zip(table["game_hash"], table["time_class"], strict=True)
            if c == name
        ]
        top1, top3 = calls[2 * number : 2 * number + 2]
        assert len(top1[3]) == len(hashes) == len(top3[3])
        assert len(set(top1[3].tolist())) == len(set(hashes))
        for first in range(len(hashes)):
            assert (top1[3] == top1[3][first]).sum() == hashes.count(hashes[first])
        assert top1[0] is not top3[0] and len(calls) == 4


def test_a_subsample_is_fixed_and_the_same_for_a_second_run(
    world: World, tmp_path: Path
) -> None:
    first = run(world, tmp_path, per_cell=1, stockfish_per_cell=1)
    second = run(world, tmp_path, "again", per_cell=1, stockfish_per_cell=1)

    assert first == second
    assert re.search(r"Positions scored: \d+ of 36, 1 per cell, seed 20261210", first)


def test_maia_files_that_do_not_match_the_fixture_stop_everything_before_the_test_split(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other-maia"
    write_maia_stand_in(other, 2, tmp_path / "unused.json")
    opened: list[object] = []
    monkeypatch.setattr(evaluation, "read_test", lambda files: opened.append(files))

    with pytest.raises(
        GateError, match="do not match the fixture, at \\['blitz position"
    ):
        run(world, tmp_path, paths=world.paths._replace(maia_dir=other))

    assert opened == []
    assert not (tmp_path / "out" / REPORT).exists()
    assert not (tmp_path / "out" / LOCK).exists()


def test_a_model_file_that_is_missing_is_named_before_anything_runs(
    world: World, tmp_path: Path
) -> None:
    broken = tmp_path / "maia"
    shutil.copytree(world.maia_dir, broken)
    (broken / "rapid.onnx").unlink()

    with pytest.raises(EvaluationError, match=r"rapid.onnx is missing from maia"):
        run(world, tmp_path, paths=world.paths._replace(maia_dir=broken))


def test_our_files_must_be_the_ones_the_export_job_checked(
    world: World, tmp_path: Path
) -> None:
    changed = tmp_path / "ours"
    shutil.copytree(world.paths.ours_dir, changed)
    (changed / "blitz.onnx").write_bytes(b"changed")

    with pytest.raises(RecordError, match="not the file"):
        run(world, tmp_path, paths=world.paths._replace(ours_dir=changed))


def test_a_data_job_that_is_not_finished_is_refused(
    world: World, tmp_path: Path
) -> None:
    copy = tmp_path / "data"
    shutil.copytree(world.paths.data_dir, copy)
    card = copy / "data_card.txt"
    card.write_text(card.read_text().replace("Status: COMPLETE", "Status: PARTIAL"))

    with pytest.raises(DataError, match="PARTIAL"):
        run(world, tmp_path, paths=world.paths._replace(data_dir=copy))


def test_without_a_benchmark_file_the_report_says_so(
    world: World, tmp_path: Path
) -> None:
    text = run(world, tmp_path, paths=world.paths._replace(benchmark=None))

    assert "Benchmark games: not scored" in text


def test_a_benchmark_file_without_games_for_a_model_leaves_that_model_out(
    world: World, tmp_path: Path
) -> None:
    document = json.loads(BENCHMARK.read_text())
    document["games"] = [g for g in document["games"] if g["time_class"] == "blitz"]
    only_blitz = tmp_path / "blitz_games.json"
    only_blitz.write_text(json.dumps(document))

    text = run(world, tmp_path, paths=world.paths._replace(benchmark=only_blitz))

    assert "== Benchmark games: 5 games ==" in text
    assert "  blitz " in text.split("== Benchmark games")[1]
    assert "  rapid " not in text.split("== Benchmark games")[1]


def test_a_lock_left_behind_stops_a_second_run_until_it_is_broken(
    world: World, tmp_path: Path
) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / LOCK).write_text("started")

    with pytest.raises(LockHeld):
        run(world, tmp_path)
    assert "Positions scored" in run(world, tmp_path, break_lock=True)


def test_the_command_reads_its_arguments_and_the_subsample_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(evaluation, "evaluate", lambda *args: seen.append(args))
    base = [
        "--data-dir", "d", "--ours-dir", "o", "--maia-dir", "m", "--out-dir", "r",
        "--work-dir", "w", "--fixture", "f.json", "--stockfish", "sf",
        "--zip-sha256", "a" * 64, "--commit", "b" * 40,
    ]  # fmt: skip

    assert evaluation.main(base) == 0
    assert seen[-1][0] == Paths(
        Path("d"),
        Path("o"),
        Path("m"),
        Path("f.json"),
        Path("sf"),
        None,
        Path("r"),
        Path("w"),
    )
    assert seen[-1][1] == CODE
    assert seen[-1][2] == Options(
        MIN_PER_CELL, STOCKFISH_PER_CELL, 2, False, seen[-1][2].engine
    )
    evaluation.main(
        [
            *base,
            "--whole-split",
            "--threads",
            "4",
            "--break-lock",
            "--benchmark",
            "b.json",
        ]
    )
    assert (
        seen[-1][2].per_cell is None
        and seen[-1][2].threads == 4
        and seen[-1][2].break_lock
    )
    assert seen[-1][0].benchmark == Path("b.json")
    evaluation.main([*base, "--per-cell", "20000"])
    assert seen[-1][2].per_cell == 20_000


def test_the_command_refuses_a_subsample_below_ten_thousand_per_cell_and_two_sizes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    base = [
        "--data-dir", "d", "--ours-dir", "o", "--maia-dir", "m", "--out-dir", "r",
        "--work-dir", "w", "--fixture", "f.json", "--stockfish", "sf",
        "--zip-sha256", "a" * 64, "--commit", "b" * 40,
    ]  # fmt: skip
    for extra in (["--per-cell", "9999"], ["--per-cell", "20000", "--whole-split"]):
        with pytest.raises(SystemExit):
            evaluation.main([*base, *extra])
