import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple, Protocol

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray

from ml import benchmark as benchmark_games
from ml import partial
from ml.arguments import hex_digits, positive
from ml.data import Code
from ml.export_record import FILE_NAMES, SCORED, read_record, sha256_of
from ml.fixture import TOLERANCE, load, mismatches
from ml.folder import EvalSplit, check_test
from ml.interval import paired_interval
from ml.lock import locked
from ml.onnx_runtime import Infer, open_model
from ml.report import BandReport, BenchmarkRow, ClassReport, Engine, render
from ml.rows import Bands
from ml.scoring import (
    Groups,
    Progress,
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
STOCKFISH_RESULTS = "stockfish_results.json"
SCORES = "scores"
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


class Folders(Protocol):
    @property
    def out_dir(self) -> Path: ...

    @property
    def work_dir(self) -> Path: ...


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
    per_cell: int | None = None
    stockfish_per_cell: int = STOCKFISH_PER_CELL
    threads: int = DEFAULT_THREADS
    break_lock: bool = False
    engine: Callable[[Path], AbstractContextManager[Player]] = started


@dataclass(frozen=True)
class Part:
    """The positions of one time class."""

    name: str
    rows: dict[str, list[Any]]
    groups: Groups
    games: NDArray[np.int64]
    engine: NDArray[np.bool_]


@dataclass(frozen=True)
class Scored(Part):
    ours: Scores
    maia: Scores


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
        self.sha256 = {
            (who, n): sha256_of(folder / f)
            for who, folder in (("ours", ours_dir), ("maia", maia_dir))
            for n, f in FILE_NAMES.items()
        }


def gate(maia: dict[str, Infer], fixture: Path) -> int:
    """Maia-2's files must give the official top three, within 1e-4, before any
    position is read. A file that does not is not Maia-2, and scoring it means nothing.
    """
    positions = load(fixture)
    problems = mismatches(maia, positions)
    if problems:
        raise GateError(
            f"Maia-2's files do not match the fixture, at {problems[:5]} "
            f"({len(problems)} in all). Nothing was scored"
        )
    return len(positions)


def overlap(first: Path, second: Path) -> bool:
    first, second = first.resolve(), second.resolve()
    return first.is_relative_to(second) or second.is_relative_to(first)


def say(line: str) -> None:
    print(line, flush=True)


def parts_of(data: dict[str, list[Any]], engine: NDArray[np.bool_]) -> list[Part]:
    index = {name: n for n, (name, _, _) in enumerate(TIME_CLASSES)}
    classes = np.array([index[c] for c in data["time_class"]], np.int64)
    found = []
    for number, (name, _, _) in enumerate(TIME_CLASSES):
        wanted = np.flatnonzero(classes == number)
        rows = {key: [data[key][i] for i in wanted] for key in COLUMNS}
        games = np.unique(rows["game_hash"], return_inverse=True)[1].astype(np.int64)
        found.append(Part(name, rows, groups_of(rows), games, engine[wanted]))
    return found


def shards_sha256(split: EvalSplit) -> str:
    lines = [split.card_sha256, *(f"{f.name} {sha256_of(f)}" for f in split.files)]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _saved_moves(saved: dict[str, Any] | None, count: int) -> list[str]:
    if saved is None:
        return []
    moves = saved.get("moves")
    if (
        not isinstance(moves, list)
        or len(moves) > count
        or not all(isinstance(move, str) for move in moves)
    ):
        raise partial.PartialError(
            f"{STOCKFISH_RESULTS} holds results that do not fit these positions. "
            "Delete it to start this part again"
        )
    return moves


def _fens(parts: list[Part]) -> list[str]:
    return [
        fen
        for part in parts
        for fen, keep in zip(part.rows["fen"], part.engine, strict=True)
        if keep
    ]


def _stockfish_identity(fens: list[str], shards: str) -> dict[str, Any]:
    """Everything that decides what Stockfish answers. A change to how the engine is
    started or called (its options, its limit) must add a field here, or results saved
    before the change would be taken for results after it.
    """
    return {
        "engine": ENGINE_NAME,
        "nodes": NODE_LIMIT,
        "threads": THREADS,
        "hash_mb": HASH_MB,
        "seed": SEED,
        "shards": shards,
        "positions": hashlib.sha256("\n".join(fens).encode()).hexdigest(),
    }


def score_name(who: str, part: Part, prefix: str = SCORES) -> str:
    return f"{prefix}-{who}-{part.name}.json"


def score_identity(
    shared: dict[str, Any], models: Models, who: str, part: Part
) -> dict[str, Any]:
    return {**shared, "model": models.sha256[(who, part.name)]}


def _saved_scores(saved: dict[str, Any], count: int, name: str) -> Scores:
    problem = partial.PartialError(
        f"{name} holds scores that do not fit these positions. "
        "Delete it to start this part again"
    )
    try:
        found = Scores(
            np.array(saved["top1"], np.bool_),
            np.array(saved["top3"], np.bool_),
            np.array(saved["loss"], np.float64),
        )
    except (KeyError, TypeError, ValueError):
        raise problem from None
    if any(array.shape != (count,) for array in found):
        raise problem
    return found


class Saved(NamedTuple):
    moves: list[str]
    scores: dict[str, Scores]


def load_scores(
    parts: list[Part],
    models: Models,
    shared: dict[str, Any],
    out_dir: Path,
    prefix: str = SCORES,
) -> tuple[dict[str, Scores], list[str]]:
    """The passes an earlier run saved in the folder, by file name, and a message for
    every saved file that does not belong to this run.
    """
    problems: list[str] = []
    scores: dict[str, Scores] = {}
    for part in parts:
        for who in ("ours", "maia"):
            name = score_name(who, part, prefix)
            try:
                identity = score_identity(shared, models, who, part)
                found = partial.load(name, identity, out_dir)
                if found is not None:
                    scores[name] = _saved_scores(found, len(part.rows["fen"]), name)
            except partial.PartialError as error:
                problems.append(str(error))
    return scores, problems


def _saved(
    parts: list[Part],
    fens: list[str],
    models: Models,
    shards: str,
    shared: dict[str, Any],
    paths: Paths,
) -> Saved:
    """What an earlier run saved in the report folder: Stockfish's results and the four
    passes. All five are checked together before the engine plays, so a file that does
    not belong is found in minutes and not hours in, and every one is named at once.
    """
    problems: list[str] = []
    moves: list[str] = []
    try:
        identity = _stockfish_identity(fens, shards)
        found = partial.load(STOCKFISH_RESULTS, identity, paths.out_dir)
        moves = _saved_moves(found, len(fens))
    except partial.PartialError as error:
        problems.append(str(error))
    scores, more = load_scores(parts, models, shared, paths.out_dir)
    problems += more
    if problems:
        raise partial.PartialError("\n".join(problems))
    return Saved(moves, scores)


def _stockfish(
    fens: list[str],
    done: list[str],
    shards: str,
    engine: Player,
    paths: Paths,
    log: Log,
) -> list[str]:
    """Stockfish's first choice for every position it plays, class by class. It does
    not depend on either model, so it comes first, and a rerun in the same report
    folder continues from the results saved there.
    """
    identity = _stockfish_identity(fens, shards)
    log(f"Stockfish plays {len(fens)} positions, {len(done)} already saved")

    def keep(moves: Sequence[str]) -> None:
        payload = {"moves": moves}
        partial.save(
            STOCKFISH_RESULTS, identity, payload, paths.work_dir, paths.out_dir
        )

    return best_moves(engine, fens, Progress(log, "Stockfish"), done, keep)


def _scores(
    who: str,
    infer: Infer,
    part: Part,
    identity: dict[str, Any],
    saved: Scores | None,
    paths: Folders,
    log: Log,
    prefix: str,
) -> Scores:
    """One model's scores on one time class: the saved ones if a run that stopped left
    them, else scored now and saved. The file is bound to the model file and the code,
    so it can only continue the same scoring.
    """
    name = score_name(who, part, prefix)
    label = f"{'ours' if who == 'ours' else 'Maia-2'} {part.name}"
    if saved is not None:
        log(f"{label}: scores found in {name}")
        return saved
    found = score_rows(infer, part.rows, progress=Progress(log, label))
    payload = {k: getattr(found, k).tolist() for k in ("top1", "top3", "loss")}
    partial.save(name, identity, payload, paths.work_dir, paths.out_dir)
    return found


def score_parts(
    parts: list[Part],
    models: Models,
    shared: dict[str, Any],
    saved: dict[str, Scores],
    paths: Folders,
    log: Log,
    prefix: str = SCORES,
) -> list[Scored]:
    found = []
    for part in parts:
        ours, maia = (
            _scores(
                who,
                infer[part.name],
                part,
                score_identity(shared, models, who, part),
                saved.get(score_name(who, part, prefix)),
                paths,
                log,
                prefix,
            )
            for who, infer in (("ours", models.ours), ("maia", models.maia))
        )
        found.append(
            Scored(
                part.name, part.rows, part.groups, part.games, part.engine, ours, maia
            )
        )
    return found


def _engine_reports(scored: list[Scored], moves: Sequence[str]) -> dict[str, Engine]:
    reports = {}
    taken = 0
    for part in scored:
        mask = part.engine
        played = [m for m, keep in zip(part.rows["move"], mask, strict=True) if keep]
        chosen = moves[taken : taken + len(played)]
        taken += len(played)
        hits = np.array(chosen, dtype=str) == np.array(played, dtype=str)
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


def _benchmark(
    found: benchmark_games.Benchmark, models: Models
) -> tuple[list[BenchmarkRow], int]:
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


def read_columns(files: Sequence[Path], columns: list[str] = COLUMNS) -> pa.Table:
    return pa.concat_tables([pq.read_table(f, columns=columns) for f in files])


def _cells(table: pa.Table) -> NDArray[np.int64]:
    return cells_of(
        table.column("time_class").to_pylist(), table.column("mover_rating").to_pylist()
    )


def _refuse_a_second_scoring(paths: Paths) -> None:
    """The test split is scored once. A run that died wrote no report and may use its
    folder again; an export that has been scored goes into no other folder.
    """
    if (paths.out_dir / REPORT).exists():
        raise EvaluationError(
            "This folder already holds a report. The test split is scored once, so "
            "there is nothing more to run here; only a new export is scored again"
        )
    if (paths.ours_dir / SCORED).exists():
        raise EvaluationError(
            "This export was already scored (see its scored.json). The test split "
            "is scored once; only a new export is scored again"
        )


def _refuse_shared_folders(paths: Paths) -> None:
    if overlap(paths.out_dir, paths.work_dir):
        raise EvaluationError(
            "The report folder and the work folder must not be the same folder or "
            "hold one another"
        )


def _run(
    paths: Paths,
    code: Code,
    options: Options,
    log: Log,
    context: tuple[dict[str, Any], Models, int, benchmark_games.Benchmark | None],
    engine: Player,
) -> str:
    record, models, gated, benchmark = context
    split = check_test(paths.data_dir)
    table = read_columns(split.files)
    picks = pick(_cells(table), options.per_cell, options.stockfish_per_cell)
    log(f"Scoring {len(picks.rows)} of {table.num_rows} test positions")
    parts = parts_of(table.take(picks.rows).to_pydict(), picks.stockfish)
    shards = shards_sha256(split)
    shared = {
        "shards": shards,
        "seed": SEED,
        "per_cell": options.per_cell,
        "zip_sha256": code.zip_sha256,
        "commit": code.commit,
    }
    fens = _fens(parts)
    saved = _saved(parts, fens, models, shards, shared, paths)
    moves = _stockfish(fens, saved.moves, shards, engine, paths, log)
    scored = score_parts(parts, models, shared, saved.scores, paths, log)
    engines = _engine_reports(scored, moves)
    reports = [_class_report(part, engines[part.name]) for part in scored]
    facts = _facts(
        record, code, split, picks, table.num_rows, options, paths.maia_dir, gated
    )
    extra = None
    if benchmark is not None and paths.benchmark is not None:
        facts.append(("Benchmark file SHA-256", sha256_of(paths.benchmark)))
        extra = _benchmark(benchmark, models)
    text = render(facts, reports, extra)
    _refuse_a_second_scoring(paths)
    partial.write(REPORT, text, paths.work_dir, paths.out_dir / REPORT)
    marker = {
        "report_folder": paths.out_dir.name,
        "zip_sha256": code.zip_sha256,
        "commit": code.commit,
    }
    partial.write(
        SCORED, json.dumps(marker) + "\n", paths.work_dir, paths.ours_dir / SCORED
    )
    return text


def _evaluate_locked(paths: Paths, code: Code, options: Options, log: Log) -> str:
    """Everything that can fail cheaply comes before the test split is opened: the
    export, the benchmark file, Maia-2's files and the engine. Past that point a run
    that stops continues from what it saved in the report folder, which is the same
    scoring and not a second one: the report and `scored.json` still come only at the
    end, once.
    """
    _refuse_a_second_scoring(paths)
    record = read_record(paths.ours_dir)
    benchmark = benchmark_games.load(paths.benchmark) if paths.benchmark else None
    models = Models(paths.ours_dir, paths.maia_dir, options.threads)
    gated = gate(models.maia, paths.fixture)
    with options.engine(paths.stockfish) as engine:
        context = (record, models, gated, benchmark)
        return _run(paths, code, options, log, context, engine)


def evaluate(
    paths: Paths, code: Code, options: Options = Options(), log: Log = say
) -> str:
    """Scores our two files and Maia-2's on the test split, once, and writes the report.
    Stockfish plays first. A rerun in the same report folder after a dropped session
    continues from the results saved there. A second scoring is refused before the
    lock so that a refusal leaves no folder behind, and again inside it. Nothing is
    read from the train or validation shards.
    """
    _refuse_shared_folders(paths)
    _refuse_a_second_scoring(paths)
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
    parser.add_argument("--per-cell", type=positive)
    parser.add_argument("--threads", type=positive, default=DEFAULT_THREADS)
    parser.add_argument("--break-lock", action="store_true")
    args = parser.parse_args(argv)
    if args.per_cell is not None and args.per_cell < MIN_PER_CELL:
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
        args.per_cell,
        threads=args.threads,
        break_lock=args.break_lock,
    )
    evaluate(paths, Code(args.zip_sha256, args.commit), options)
    return 0


if __name__ == "__main__":
    sys.exit(main())
