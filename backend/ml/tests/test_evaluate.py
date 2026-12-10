import contextlib
import io
import json
import re
import shutil
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch

import ml.evaluate as evaluation
import ml.stockfish as stockfish_module
from ml import benchmark as benchmark_module
from ml import interval, scoring
from ml.benchmark import BenchmarkError
from ml.evaluate import REPORT, EvaluationError, GateError, Options, Paths, evaluate
from ml.export_record import RecordError
from ml.folder import DataError
from ml.lock import LOCK, LockHeld
from ml.partial import PartialError
from ml.scoring import Scores
from ml.stockfish import StockfishError
from ml.subsample import MIN_PER_CELL, STOCKFISH_PER_CELL
from tests.eval_support import tiny_architecture
from tests.evaluate_support import (
    BENCHMARK,
    Drops,
    FirstLegal,
    World,
    engine_of,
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


def run(
    world: World,
    tmp_path: Path,
    name: str = "out",
    log: Callable[[str], None] = lambda _: None,
    **changes: Any,
) -> str:
    """A run into its own report folder, on its own copy of the export, which the run
    marks as scored.
    """
    engine = changes.pop("engine", FirstLegal())
    factory = changes.pop("engine_factory", None)
    paths = moved(changes.pop("paths", world.paths), tmp_path, name)
    own = tmp_path / f"ours-{name}"
    if paths.ours_dir == world.paths.ours_dir:
        if not own.exists():
            shutil.copytree(paths.ours_dir, own)
        paths = paths._replace(ours_dir=own)
    options = options_with(engine, **changes)
    if factory is not None:
        options = replace(options, engine=factory)
    return evaluate(paths, CODE, options, log=log)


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
    assert "Positions scored: 36 of 36, the whole test split" in text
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


def test_a_report_folder_that_holds_a_report_is_refused_without_inviting_a_second_try(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)

    with pytest.raises(EvaluationError, match="already holds a report") as refused:
        run(world, tmp_path)

    message = str(refused.value)
    assert "scored once" in message and "new export" in message
    assert "new folder" not in message.replace("into a new folder", "")


@pytest.mark.parametrize("where", ["same", "work in out", "out in work"])
def test_equal_or_overlapping_report_and_work_folders_are_refused_first(
    world: World, tmp_path: Path, where: str
) -> None:
    ours = tmp_path / "ours"
    shutil.copytree(world.paths.ours_dir, ours)
    out = tmp_path / "out"
    work = {"same": out, "work in out": out / "disk", "out in work": tmp_path}[where]
    paths = world.paths._replace(ours_dir=ours, out_dir=out, work_dir=work)
    before = sorted(str(p) for p in tmp_path.rglob("*"))

    with pytest.raises(EvaluationError, match="report folder and the work folder"):
        evaluate(paths, CODE, options_with(FirstLegal()), log=lambda _: None)

    assert sorted(str(p) for p in tmp_path.rglob("*")) == before
    assert not (ours / "scored.json").exists()


def test_a_run_that_died_wrote_no_report_and_can_use_its_folder_again(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def dies(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("the session ended")

    with monkeypatch.context() as patch:
        patch.setattr(evaluation, "best_moves", dies)
        with pytest.raises(RuntimeError):
            run(world, tmp_path)
    assert not (tmp_path / "out" / REPORT).exists()

    paths = world.paths._replace(ours_dir=tmp_path / "ours-out")
    assert "Positions scored" in run(world, tmp_path, paths=paths)


def test_an_export_that_was_scored_cannot_be_scored_into_a_second_folder(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)
    scored = tmp_path / "ours-out"
    marker = json.loads((scored / "scored.json").read_text())

    assert marker["report_folder"] == "out" and marker["commit"] == CODE.commit
    with pytest.raises(EvaluationError, match="export was already scored"):
        run(world, tmp_path, "other", paths=world.paths._replace(ours_dir=scored))


def test_a_refused_second_run_leaves_no_report_folder_behind(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)
    scored = world.paths._replace(ours_dir=tmp_path / "ours-out")
    before = sorted(p.name for p in (tmp_path / "out").iterdir())

    with pytest.raises(EvaluationError, match="export was already scored"):
        run(world, tmp_path, "other", paths=scored)

    assert not (tmp_path / "other").exists()
    assert not (tmp_path / "other-disk").exists()
    with pytest.raises(EvaluationError, match="already holds a report"):
        run(world, tmp_path, paths=scored)
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == before


def test_the_same_export_in_two_copies_gives_the_same_report(
    world: World, tmp_path: Path
) -> None:
    assert run(world, tmp_path) == run(world, tmp_path, "other")


def test_both_models_score_the_same_positions_in_the_same_order(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, list[str]]] = []
    real = scoring.score_rows

    def spy(infer: Any, rows: Any, *args: Any, **keywords: Any) -> Scores:
        seen.append((str(id(infer)), list(rows["fen"])))
        return real(infer, rows, *args, **keywords)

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
    monkeypatch.setattr(evaluation, "read_columns", lambda files: opened.append(files))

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
        None, STOCKFISH_PER_CELL, 2, False, seen[-1][2].engine
    )
    evaluation.main([*base, "--threads", "4", "--break-lock", "--benchmark", "b.json"])
    assert seen[-1][2].threads == 4 and seen[-1][2].break_lock
    assert seen[-1][0].benchmark == Path("b.json")
    evaluation.main([*base, "--per-cell", "20000"])
    assert seen[-1][2].per_cell == 20_000
    evaluation.main([*base, "--per-cell", str(MIN_PER_CELL)])
    assert seen[-1][2].per_cell == MIN_PER_CELL


def test_the_whole_split_is_the_default_and_ten_thousand_per_cell_is_the_floor() -> (
    None
):
    assert Options().per_cell is None
    assert MIN_PER_CELL == 10_000


def test_the_command_refuses_a_subsample_below_ten_thousand_per_cell(
    capsys: pytest.CaptureFixture[str],
) -> None:
    base = [
        "--data-dir", "d", "--ours-dir", "o", "--maia-dir", "m", "--out-dir", "r",
        "--work-dir", "w", "--fixture", "f.json", "--stockfish", "sf",
        "--zip-sha256", "a" * 64, "--commit", "b" * 40,
    ]  # fmt: skip
    for extra in (["--per-cell", "9999"], ["--per-cell", "0"], ["--whole-split"]):
        with pytest.raises(SystemExit):
            evaluation.main([*base, *extra])


def watched(
    monkeypatch: pytest.MonkeyPatch, engine: FirstLegal
) -> tuple[list[str], Any]:
    """Records when the benchmark file is read, the engine starts and the test shards
    are opened, and gives the engine factory that does the middle one.
    """
    events: list[str] = []
    real_load, real_read = benchmark_module.load, evaluation.read_columns

    def load(path: Path) -> Any:
        events.append("benchmark")
        return real_load(path)

    def read(files: Any) -> Any:
        events.append("test shards")
        return real_read(files)

    monkeypatch.setattr(benchmark_module, "load", load)
    monkeypatch.setattr(evaluation, "read_columns", read)
    factory = engine_of(engine)

    @contextlib.contextmanager
    def started(path: Path) -> Iterator[Any]:
        events.append("engine")
        with factory(path) as found:
            yield found

    return events, started


def test_the_benchmark_file_and_the_engine_come_before_any_test_shard(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events, started = watched(monkeypatch, FirstLegal())

    run(world, tmp_path, engine_factory=started)

    assert events == ["benchmark", "engine", "test shards"]


def test_an_engine_that_is_not_stockfish_19_stops_the_run_before_the_test_split(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events, _ = watched(monkeypatch, FirstLegal())

    @contextlib.contextmanager
    def wrong(path: Path) -> Iterator[Any]:
        raise StockfishError("Need Stockfish 19, but the engine is 'Stockfish 18'")
        yield

    with pytest.raises(StockfishError, match="Need Stockfish 19"):
        run(world, tmp_path, engine_factory=wrong)

    assert "test shards" not in events
    assert not (tmp_path / "out" / REPORT).exists()
    assert not (tmp_path / "out" / LOCK).exists()


def test_a_benchmark_file_that_is_missing_or_wrong_stops_the_run_before_the_test_split(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events, started = watched(monkeypatch, FirstLegal())
    wrong = json.loads(BENCHMARK.read_text())
    wrong["node_limit"] = 1_000
    other = tmp_path / "other_engine.json"
    other.write_text(json.dumps(wrong))

    for path in (tmp_path / "missing.json", other):
        with pytest.raises(BenchmarkError):
            run(world, tmp_path, paths=world.paths._replace(benchmark=path),
                engine_factory=started)  # fmt: skip

    assert "test shards" not in events and "engine" not in events


def test_scoring_says_how_far_it_has_come_for_each_model_and_class(
    world: World, tmp_path: Path
) -> None:
    lines: list[str] = []

    run(world, tmp_path, log=lines.append)

    for label in ("ours blitz", "Maia-2 blitz", "ours rapid", "Maia-2 rapid"):
        assert any(line.startswith(f"{label}: all ") for line in lines)


def test_every_position_stockfish_plays_is_a_game_of_its_own_across_the_run(
    world: World, tmp_path: Path
) -> None:
    engine = FirstLegal()

    run(world, tmp_path, engine=engine)

    assert engine.games == list(range(36))


def test_the_default_log_flushes_every_line() -> None:
    class Stream(io.StringIO):
        flushes = 0

        def flush(self) -> None:
            self.flushes += 1
            super().flush()

    stream = Stream()
    with contextlib.redirect_stdout(stream):
        evaluation.say("hello")

    assert stream.getvalue() == "hello\n" and stream.flushes >= 1


STOCKFISH_FILE = evaluation.STOCKFISH_RESULTS


def test_stockfish_plays_every_position_before_either_model_is_scored(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = FirstLegal()
    asked_at_scoring: list[int] = []
    real = scoring.score_rows

    def spy(*arguments: Any, **keywords: Any) -> Scores:
        asked_at_scoring.append(len(engine.asked))
        return real(*arguments, **keywords)

    monkeypatch.setattr(evaluation, "score_rows", spy)

    run(world, tmp_path, engine=engine)

    assert len(asked_at_scoring) >= 4 and set(asked_at_scoring) == {36}


def test_the_stockfish_results_are_saved_with_what_they_depend_on(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)

    saved = json.loads((tmp_path / "out" / STOCKFISH_FILE).read_text())
    assert saved["identity"]["engine"] == "Stockfish 19"
    assert saved["identity"]["nodes"] == 250_000
    assert saved["identity"]["seed"] == 20_261_210
    assert re.fullmatch("[0-9a-f]{64}", saved["identity"]["shards"])
    assert len(saved["moves"]) == 36
    assert list((tmp_path / "out-disk").iterdir()) == []


def dropped_in_stockfish(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, after: int = 25
) -> Drops:
    monkeypatch.setattr(stockfish_module, "SAVE_EVERY", 10)
    engine = Drops(after)
    with pytest.raises(StockfishError):
        run(world, tmp_path, engine=engine)
    return engine


def test_a_run_that_dies_in_stockfish_continues_from_what_it_saved(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped = dropped_in_stockfish(world, tmp_path, monkeypatch)
    saved = json.loads((tmp_path / "out" / STOCKFISH_FILE).read_text())["moves"]
    assert len(saved) == 20 and len(dropped.asked) == 25
    assert not (tmp_path / "out" / REPORT).exists()
    assert not (tmp_path / "ours-out" / "scored.json").exists()
    straight, lines = FirstLegal(), list[str]()
    expected = run(world, tmp_path, "straight", engine=straight)

    again = FirstLegal()
    text = run(world, tmp_path, engine=again, log=lines.append)

    assert again.asked == straight.asked[20:]
    assert again.games == list(range(20, 36))
    assert text == expected
    assert "Stockfish plays 36 positions, 20 already saved" in lines
    assert (tmp_path / "out" / REPORT).read_text() == text
    assert not (tmp_path / "out" / LOCK).exists()


@pytest.mark.parametrize(
    "field", ["engine", "nodes", "threads", "hash_mb", "seed", "shards", "positions"]
)
def test_a_resume_refuses_stockfish_results_made_for_something_else(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    dropped_in_stockfish(world, tmp_path, monkeypatch)
    path = tmp_path / "out" / STOCKFISH_FILE
    saved = json.loads(path.read_text())
    saved["identity"][field] = "something else"
    path.write_text(json.dumps(saved))
    again = FirstLegal()

    with pytest.raises(PartialError, match=f"differs in: {field}"):
        run(world, tmp_path, engine=again)

    assert again.asked == [] and not (tmp_path / "out" / REPORT).exists()
    assert not (tmp_path / "out" / LOCK).exists()


def test_a_smaller_per_cell_keeps_what_stockfish_saved(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stockfish_module, "SAVE_EVERY", 2)
    probe = FirstLegal()
    run(world, tmp_path, "probe", engine=probe, stockfish_per_cell=1)
    played = len(probe.asked)
    assert played >= 4
    with pytest.raises(StockfishError):
        run(world, tmp_path, engine=Drops(played - 1), stockfish_per_cell=1)
    again = FirstLegal()

    text = run(world, tmp_path, engine=again, stockfish_per_cell=1, per_cell=2)

    assert 0 < len(again.asked) < played
    assert re.search(r"Positions scored: \d+ of 36, 2 per cell, seed", text)


def test_the_stockfish_identity_is_pinned_so_a_change_to_the_engine_call_is_noticed(
    world: World, tmp_path: Path
) -> None:
    run(world, tmp_path)

    saved = json.loads((tmp_path / "out" / STOCKFISH_FILE).read_text())
    assert set(saved["identity"]) == {
        "engine",
        "nodes",
        "threads",
        "hash_mb",
        "seed",
        "shards",
        "positions",
    }


def test_a_resume_on_other_test_shards_is_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_stockfish(world, tmp_path, monkeypatch)
    copy = tmp_path / "data"
    shutil.copytree(world.paths.data_dir, copy)
    card = copy / "data_card.txt"
    card.write_text(card.read_text() + "\n")

    with pytest.raises(PartialError, match="differs in: shards"):
        run(world, tmp_path, paths=world.paths._replace(data_dir=copy))


def test_stockfish_results_that_do_not_fit_the_positions_are_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_stockfish(world, tmp_path, monkeypatch)
    path = tmp_path / "out" / STOCKFISH_FILE
    saved = json.loads(path.read_text())

    for moves in (["e2e4"] * 37, "e2e4", [1, 2], None):
        path.write_text(json.dumps({**saved, "moves": moves}))
        with pytest.raises(PartialError, match="do not fit"):
            run(world, tmp_path)


SCORE_FILES = [
    "scores-ours-blitz.json",
    "scores-maia-blitz.json",
    "scores-ours-rapid.json",
    "scores-maia-rapid.json",
]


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


def test_a_run_that_dies_while_scoring_continues_from_the_models_it_finished(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(
        [STOCKFISH_FILE, *SCORE_FILES[:2]]
    )
    assert not (tmp_path / "out" / REPORT).exists()
    assert not (tmp_path / "ours-out" / "scored.json").exists()
    expected = run(world, tmp_path, "straight")
    labels: list[str] = []
    real = scoring.score_rows

    def spy(infer: Any, rows: Any, *arguments: Any, **keywords: Any) -> Scores:
        if keywords.get("progress") is not None:
            labels.append(keywords["progress"].label)
        return real(infer, rows, *arguments, **keywords)

    monkeypatch.setattr(evaluation, "score_rows", spy)
    again = FirstLegal()

    text = run(world, tmp_path, engine=again)

    assert labels == ["ours rapid", "Maia-2 rapid"]
    assert again.asked == []
    assert text == expected
    marker = json.loads((tmp_path / "ours-out" / "scored.json").read_text())
    assert marker["report_folder"] == "out"
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(
        [REPORT, STOCKFISH_FILE, *SCORE_FILES]
    )
    assert list((tmp_path / "out-disk").iterdir()) == []


@pytest.mark.parametrize(
    "field", ["model", "shards", "seed", "per_cell", "zip_sha256", "commit"]
)
def test_a_resume_refuses_model_scores_made_for_something_else(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    path = tmp_path / "out" / SCORE_FILES[0]
    saved = json.loads(path.read_text())
    saved["identity"][field] = "something else"
    path.write_text(json.dumps(saved))

    with pytest.raises(PartialError, match=f"differs in: {field}"):
        run(world, tmp_path)

    assert not (tmp_path / "ours-out" / "scored.json").exists()


def test_model_scores_that_do_not_fit_the_positions_are_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    path = tmp_path / "out" / SCORE_FILES[0]
    saved = json.loads(path.read_text())

    for changed in ({"top1": [True]}, {"loss": "nan"}, {"top3": None}, {"loss": ["x"]}):
        path.write_text(json.dumps({**saved, **changed}))
        with pytest.raises(PartialError, match="do not fit"):
            run(world, tmp_path)


def test_a_resumed_run_is_the_same_scoring_and_a_finished_one_cannot_be_resumed(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    run(world, tmp_path)
    scored = world.paths._replace(ours_dir=tmp_path / "ours-out")

    with pytest.raises(EvaluationError, match="already holds a report"):
        run(world, tmp_path, paths=scored)
    with pytest.raises(EvaluationError, match="export was already scored"):
        run(world, tmp_path, "other", paths=scored)
    assert (tmp_path / "out" / SCORE_FILES[0]).exists()
    assert not (tmp_path / "other").exists()


def test_what_a_dead_run_saved_never_lets_a_second_folder_score_a_scored_export(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_scoring(world, tmp_path, monkeypatch)
    elsewhere = FirstLegal()
    shared = world.paths._replace(ours_dir=tmp_path / "ours-out")

    run(world, tmp_path, "elsewhere", engine=elsewhere, paths=shared)

    assert len(elsewhere.asked) == 36
    with pytest.raises(EvaluationError, match="export was already scored"):
        run(world, tmp_path, paths=shared)
    assert not (tmp_path / "out" / REPORT).exists()


def finished_but_for_the_report(world: World, tmp_path: Path) -> None:
    """The state of a session that dropped after the last pass, before the report."""
    run(world, tmp_path)
    (tmp_path / "out" / REPORT).unlink()
    (tmp_path / "ours-out" / "scored.json").unlink()


def edited(path: Path, **changes: Any) -> None:
    saved = json.loads(path.read_text())
    saved.update(changes)
    path.write_text(json.dumps(saved))


def test_all_five_saved_files_are_checked_before_the_engine_plays_and_each_is_named(
    world: World, tmp_path: Path
) -> None:
    finished_but_for_the_report(world, tmp_path)
    folder = tmp_path / "out"
    for name, field in (
        (STOCKFISH_FILE, "nodes"),
        (SCORE_FILES[0], "model"),
        (SCORE_FILES[3], "zip_sha256"),
    ):
        saved = json.loads((folder / name).read_text())
        edited(folder / name, identity={**saved["identity"], field: "other"})
    edited(folder / SCORE_FILES[2], top1=[True])
    again = FirstLegal()

    with pytest.raises(PartialError) as refused:
        run(world, tmp_path, engine=again)

    message = str(refused.value)
    for name in (STOCKFISH_FILE, SCORE_FILES[0], SCORE_FILES[2], SCORE_FILES[3]):
        assert name in message
    assert SCORE_FILES[1] not in message
    assert message.count("differs in") == 3 and message.count("do not fit") == 1
    assert again.asked == [] and not (folder / REPORT).exists()
    assert not (folder / LOCK).exists()


def test_a_score_file_that_does_not_belong_stops_a_half_done_stockfish_stage(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped_in_stockfish(world, tmp_path, monkeypatch)
    folder = tmp_path / "out"
    (folder / SCORE_FILES[0]).write_text(json.dumps({"identity": {"model": "x"}}))
    before = (folder / STOCKFISH_FILE).read_bytes()
    again = FirstLegal()

    with pytest.raises(PartialError, match="differs in: .*model"):
        run(world, tmp_path, engine=again)

    assert again.asked == [] and (folder / STOCKFISH_FILE).read_bytes() == before


def test_saved_files_that_all_belong_to_the_run_are_all_used(
    world: World, tmp_path: Path
) -> None:
    finished_but_for_the_report(world, tmp_path)
    again = FirstLegal()

    text = run(world, tmp_path, engine=again)

    assert again.asked == [] and (tmp_path / "out" / REPORT).read_text() == text


class Marks(FirstLegal):
    """An engine during whose run another folder finishes scoring the same export."""

    def __init__(self, marker: Path) -> None:
        super().__init__()
        self.marker = marker

    def play(
        self, board: chess.Board, limit: chess.engine.Limit, *, game: object = None
    ) -> chess.engine.PlayResult:
        self.marker.write_text("{}\n")
        return super().play(board, limit, game=game)


def test_a_scoring_that_finished_elsewhere_meanwhile_stops_this_one_before_its_report(
    world: World, tmp_path: Path
) -> None:
    marker = tmp_path / "ours-out" / "scored.json"
    shutil.copytree(world.paths.ours_dir, tmp_path / "ours-out")
    shared = world.paths._replace(ours_dir=tmp_path / "ours-out")

    with pytest.raises(EvaluationError, match="export was already scored"):
        run(world, tmp_path, engine=Marks(marker), paths=shared)

    assert marker.read_text() == "{}\n"
    assert not (tmp_path / "out" / REPORT).exists()
    assert not (tmp_path / "out" / LOCK).exists()
