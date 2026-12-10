import argparse
import sys
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray

from ml import benchmark as benchmark_games
from ml.arguments import hex_digits, positive
from ml.data import Code
from ml.export_record import FILE_NAMES, read_record, sha256_of
from ml.fixture import TOLERANCE, load, mismatches
from ml.folder import EvalSplit, check_test
from ml.interval import paired_interval
from ml.lock import locked
from ml.manifest import publish
from ml.onnx_runtime import Infer, open_model
from ml.report import BandReport, BenchmarkRow, ClassReport, Engine, render
from ml.rows import Bands
from ml.scoring import (
    Groups,
    Scores,
    banded,
    groups_of,
    metrics,
    score_rows,
    summarize,
)
from ml.settings import CLOCK_BANDS, HALF_MOVE_BANDS, TIME_CLASSES
from ml.stockfish import (
    ENGINE_NAME,
    HASH_MB,
    NODE_LIMIT,
    THREADS,
    Player,
    best_moves,
    started,
)
from ml.subsample import MIN_PER_CELL, SEED, STOCKFISH_PER_CELL, Picks, cells_of, pick
from ml.verdict import compare, judge

REPORT = "report.txt"
COLUMNS = [
    "fen",
    "move",
    "mover_rating",
    "opponent_rating",
    "time_class",
    "half_move",
    "clock",
    "game_hash",
]
DEFAULT_THREADS = 2

Log = Callable[[str], None]
Facts = list[tuple[str, str]]


class EvaluationError(Exception):
    pass


class GateError(EvaluationError):
    pass


class Paths(NamedTuple):
    data_dir: Path
    ours_dir: Path
    maia_dir: Path
    fixture: Path
    stockfish: Path
    benchmark: Path | None
    out_dir: Path
    work_dir: Path


@dataclass(frozen=True)
class Options:
    per_cell: int | None = MIN_PER_CELL
    stockfish_per_cell: int = STOCKFISH_PER_CELL
    threads: int = DEFAULT_THREADS
    break_lock: bool = False
    engine: Callable[[Path], AbstractContextManager[Player]] = started


@dataclass(frozen=True)
class Scored:
    name: str
    rows: dict[str, list[Any]]
    groups: Groups
    games: NDArray[np.int64]
    ours: Scores
    maia: Scores
    engine: NDArray[np.bool_]


class Models:
    """The four ONNX files, ours and Maia-2's, for the two time classes."""

    def __init__(self, ours_dir: Path, maia_dir: Path, threads: int) -> None:
        for folder in (ours_dir, maia_dir):
            for file_name in FILE_NAMES.values():
                if not (folder / file_name).is_file():
                    raise EvaluationError(f"{file_name} is missing from {folder.name}")
        self.ours = {
            n: open_model(ours_dir / f, threads) for n, f in FILE_NAMES.items()
        }
        self.maia = {
            n: open_model(maia_dir / f, threads) for n, f in FILE_NAMES.items()
        }


def _gate(maia: dict[str, Infer], fixture: Path) -> int:
    """Maia-2's files must give the official top three, within 1e-4, before the test
    split is opened. A file that does not is not Maia-2, and scoring it means nothing.
    """
    positions = load(fixture)
    problems = mismatches(maia, positions)
    if problems:
        raise GateError(
            f"Maia-2's files do not match the fixture, at {problems[:5]} "
            f"({len(problems)} in all). Nothing was scored"
        )
    return len(positions)


def _score(data: dict[str, list[Any]], picks: Picks, models: Models) -> list[Scored]:
    index = {name: n for n, (name, _, _) in enumerate(TIME_CLASSES)}
    classes = np.array([index[c] for c in data["time_class"]], np.int64)
    found = []
    for number, (name, _, _) in enumerate(TIME_CLASSES):
        wanted = np.flatnonzero(classes == number)
        rows = {key: [data[key][i] for i in wanted] for key in COLUMNS}
        found.append(
            Scored(
                name,
                rows,
                groups_of(rows),
                np.unique(rows["game_hash"], return_inverse=True)[1].astype(np.int64),
                score_rows(models.ours[name], rows),
                score_rows(models.maia[name], rows),
                picks.stockfish[wanted],
            )
        )
    return found


def _engine_reports(
    scored: list[Scored], stockfish: Path, options: Options, log: Log
) -> dict[str, Engine]:
    reports = {}
    with options.engine(stockfish) as engine:
        for part in scored:
            mask = part.engine
            fens = [f for f, keep in zip(part.rows["fen"], mask, strict=True) if keep]
            played = [
                m for m, keep in zip(part.rows["move"], mask, strict=True) if keep
            ]
            log(f"{part.name}: Stockfish plays {len(fens)} positions")
            hits = np.array(best_moves(engine, fens, log), dtype=str) == np.array(
                played, dtype=str
            )
            groups = part.groups.select(mask)
            reports[part.name] = Engine(
                summarize(part.ours.select(mask), groups),
                summarize(part.maia.select(mask), groups),
                summarize(Scores(hits, hits, np.full(len(hits), np.nan)), groups),
            )
    return reports


def _bands(part: Scored, column: str, bands: Bands) -> BandReport:
    return BandReport(
        banded(part.ours, part.rows[column], bands),
        banded(part.maia, part.rows[column], bands),
    )


def _class_report(part: Scored, engine: Engine) -> ClassReport:
    ours, maia = summarize(part.ours, part.groups), summarize(part.maia, part.groups)
    groups, games = part.groups.bucket, part.games
    comparison = compare(
        ours,
        maia,
        paired_interval(part.ours.top1, part.maia.top1, groups, games),
        paired_interval(part.ours.top3, part.maia.top3, groups, games),
    )
    return ClassReport(
        part.name,
        ours,
        maia,
        comparison,
        judge(comparison),
        engine,
        _bands(part, "half_move", HALF_MOVE_BANDS),
        _bands(part, "clock", CLOCK_BANDS),
    )


def _benchmark(path: Path, models: Models) -> tuple[list[BenchmarkRow], int]:
    found = benchmark_games.load(path)
    rows = []
    for name in FILE_NAMES:
        wanted = [n for n, model in enumerate(found.models) if model == name]
        part = {key: [values[n] for n in wanted] for key, values in found.rows.items()}
        every = np.ones(len(wanted), np.bool_)
        ours = metrics(score_rows(models.ours[name], part), every)
        maia = metrics(score_rows(models.maia[name], part), every)
        hits = [
            found.stockfish[n] == move
            for n, move in zip(wanted, part["move"], strict=True)
        ]
        if ours is not None and maia is not None:
            rows.append(BenchmarkRow(name, ours, maia, sum(hits) / len(hits)))
    return rows, found.games


def _facts(
    record: dict[str, Any],
    code: Code,
    split: EvalSplit,
    picks: Picks,
    total: int,
    options: Options,
    maia_dir: Path,
    gated: int,
) -> Facts:
    made, parity = record["checkpoint"], record["parity"]
    share = (
        "the whole test split"
        if options.per_cell is None
        else f"{options.per_cell} per cell, seed {SEED}"
    )
    return [
        ("Month", split.month),
        ("Data card SHA-256", split.card_sha256),
        ("Positions scored", f"{len(picks.rows)} of {total}, {share}"),
        (
            "Stockfish positions",
            f"{int(picks.stockfish.sum())}, "
            f"up to {options.stockfish_per_cell} per cell",
        ),
        ("Code zip SHA-256", code.zip_sha256),
        ("Commit", code.commit),
        ("Export made by zip", record["zip_sha256"]),
        ("Export commit", record["commit"]),
        ("Checkpoint SHA-256", made["sha256"]),
        (
            "Checkpoint epoch and validation top-1",
            f"{made['epoch']}, {made['validation_top1']}",
        ),
        (
            "Our files",
            ", ".join(f"{n} {v['sha256']}" for n, v in sorted(record["files"].items())),
        ),
        (
            "Parity with PyTorch",
            f"same top 3, chances within {record['tolerance']:g}; largest gap "
            + ", ".join(
                f"{n} {p['max_chance_difference']:.1e}"
                for n, p in sorted(parity.items())
            ),
        ),
        (
            "Maia-2 files",
            ", ".join(f"{n} {sha256_of(maia_dir / f)}" for n, f in FILE_NAMES.items()),
        ),
        ("Maia-2 fixture", f"{gated} positions per model, top 3 within {TOLERANCE:g}"),
        (
            "Stockfish",
            f"{ENGINE_NAME}, {NODE_LIMIT:,} nodes, {THREADS} thread, {HASH_MB} MB hash",
        ),
    ]


def read_test(files: Sequence[Path]) -> pa.Table:
    return pa.concat_tables([pq.read_table(f, columns=COLUMNS) for f in files])


def _cells(table: pa.Table) -> NDArray[np.int64]:
    return cells_of(
        table.column("time_class").to_pylist(), table.column("mover_rating").to_pylist()
    )


def _evaluate_locked(paths: Paths, code: Code, options: Options, log: Log) -> str:
    if (paths.out_dir / REPORT).exists():
        raise EvaluationError(
            "This folder already holds a report. The test split is scored once: "
            "use a new folder"
        )
    record = read_record(paths.ours_dir)
    models = Models(paths.ours_dir, paths.maia_dir, options.threads)
    gated = _gate(models.maia, paths.fixture)
    split = check_test(paths.data_dir)
    table = read_test(split.files)
    picks = pick(_cells(table), options.per_cell, options.stockfish_per_cell)
    log(f"Scoring {len(picks.rows)} of {table.num_rows} test positions")
    scored = _score(table.take(picks.rows).to_pydict(), picks, models)
    engines = _engine_reports(scored, paths.stockfish, options, log)
    reports = [_class_report(part, engines[part.name]) for part in scored]
    facts = _facts(
        record, code, split, picks, table.num_rows, options, paths.maia_dir, gated
    )
    extra = None
    if paths.benchmark is not None:
        facts.append(("Benchmark file SHA-256", sha256_of(paths.benchmark)))
        extra = _benchmark(paths.benchmark, models)
    text = render(facts, reports, extra)
    paths.work_dir.mkdir(parents=True, exist_ok=True)
    local = paths.work_dir / REPORT
    local.write_text(text)
    publish(local, paths.out_dir / REPORT)
    local.unlink()
    return text


def evaluate(
    paths: Paths, code: Code, options: Options = Options(), log: Log = print
) -> str:
    """Scores our two files and Maia-2's on the test split, once, and writes the report.
    Nothing is read from the train or validation shards.
    """
    with locked(paths.out_dir, options.break_lock):
        return _evaluate_locked(paths, code, options, log)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.evaluate")
    for name in ("data-dir", "ours-dir", "maia-dir", "out-dir", "work-dir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--stockfish", type=Path, required=True)
    parser.add_argument("--benchmark", type=Path)
    parser.add_argument("--zip-sha256", type=hex_digits(64), required=True)
    parser.add_argument("--commit", type=hex_digits(40), required=True)
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--per-cell", type=positive, default=MIN_PER_CELL)
    size.add_argument("--whole-split", action="store_true")
    parser.add_argument("--threads", type=positive, default=DEFAULT_THREADS)
    parser.add_argument("--break-lock", action="store_true")
    args = parser.parse_args(argv)
    if args.per_cell < MIN_PER_CELL:
        parser.error(f"--per-cell must be at least {MIN_PER_CELL}")
    paths = Paths(
        args.data_dir,
        args.ours_dir,
        args.maia_dir,
        args.fixture,
        args.stockfish,
        args.benchmark,
        args.out_dir,
        args.work_dir,
    )
    options = Options(
        None if args.whole_split else args.per_cell,
        threads=args.threads,
        break_lock=args.break_lock,
    )
    evaluate(paths, Code(args.zip_sha256, args.commit), options)
    return 0


if __name__ == "__main__":
    sys.exit(main())
