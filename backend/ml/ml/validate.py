import argparse
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from app.judging import bucket
from ml import partial
from ml.arguments import hex_digits, positive
from ml.data import Code
from ml.evaluate import (
    COLUMNS,
    DEFAULT_THREADS,
    STOCKFISH_RESULTS,
    Facts,
    Log,
    Models,
    Scored,
    gate,
    load_scores,
    overlap,
    parts_of,
    read_columns,
    say,
    score_parts,
    shards_sha256,
)
from ml.evaluate import (
    REPORT as EVALUATION_REPORT,
)
from ml.export_record import FILE_NAMES, read_record, sha256_of
from ml.fixture import TOLERANCE
from ml.folder import EvalSplit, check_validation
from ml.lock import locked
from ml.rows import band
from ml.settings import HALF_MOVE_BANDS
from ml.validation_report import class_result, render

SPLIT = "validation"
REPORT = "validation-report.txt"
LOCK = "validation.lock"
SCORES = "validation-scores"
COUNT_COLUMNS = ["time_class", "mover_rating", "half_move"]
D86_ROWS = 1_004_836


class ValidationError(Exception):
    pass


class ValidationPaths(NamedTuple):
    data_dir: Path
    ours_dir: Path
    maia_dir: Path
    fixture: Path
    out_dir: Path
    work_dir: Path


@dataclass(frozen=True)
class Options:
    threads: int = DEFAULT_THREADS
    break_lock: bool = False


def _refuse_other_folders(paths: ValidationPaths) -> None:
    """Writes go to the output folder only, and never to a folder another job owns:
    the export, Maia-2's files or the data. An output folder that holds an
    evaluation's files is an evaluation's.
    """
    if overlap(paths.out_dir, paths.work_dir):
        raise ValidationError(
            "The output folder and the work folder must not be the same folder or "
            "hold one another"
        )
    owned = {"export": paths.ours_dir, "Maia-2": paths.maia_dir, "data": paths.data_dir}
    for mine in (paths.out_dir, paths.work_dir):
        for name, folder in owned.items():
            if overlap(mine, folder):
                raise ValidationError(f"{mine.name} overlaps the {name} folder")
    named = (EVALUATION_REPORT, STOCKFISH_RESULTS)
    held = [n for n in named if (paths.out_dir / n).exists()]
    held += sorted(p.name for p in paths.out_dir.glob("scores-*.json"))
    if held:
        raise ValidationError(
            f"{paths.out_dir.name} holds an evaluation's files ({', '.join(held)}). "
            "Use a new folder"
        )


def _tally(columns: Mapping[str, Sequence[Any]]) -> dict[str, int]:
    """The manifest's count of rows, from the rows themselves: by time class, the
    mover's rating group and half-move band.
    """
    found = Counter(
        f"{SPLIT}|{time_class}|{bucket(rating)}|{band(half_move, HALF_MOVE_BANDS)}"
        for time_class, rating, half_move in zip(
            columns["time_class"],
            columns["mover_rating"],
            columns["half_move"],
            strict=True,
        )
    )
    return dict(found)


def _check_counts(columns: Mapping[str, Sequence[Any]], split: EvalSplit) -> None:
    """A row cannot prove which split it belongs to, so the shards are held to the
    manifest's tally instead: any other rows, or a different number, are refused.
    """
    found = _tally(columns)
    wrong = sorted(
        key
        for key in found.keys() | split.counts.keys()
        if found.get(key) != split.counts.get(key)
    )
    if wrong:
        raise ValidationError(
            "The validation shards do not hold the rows the manifest counts, at "
            f"{len(wrong)} counts, such as {wrong[:3]}. Nothing was scored"
        )


def _export_facts(record: dict[str, Any]) -> Facts:
    """Read first, so a record that lacks them stops the run before anything else."""
    try:
        made = record["checkpoint"]
        return [
            ("Export made by zip", record["zip_sha256"]),
            ("Export commit", record["commit"]),
            (
                "Our files",
                ", ".join(
                    f"{n} {v['sha256']}" for n, v in sorted(record["files"].items())
                ),
            ),
            ("Checkpoint SHA-256", made["sha256"]),
            (
                "Checkpoint epoch, plan and parameters",
                f"{made['epoch']}, {made['settings']['plan']}, {made['parameters']}",
            ),
            ("Checkpoint validation_top1 from training", str(made["validation_top1"])),
        ]
    except (KeyError, TypeError, AttributeError) as error:
        raise ValidationError("export.json lacks the checkpoint's facts") from error


def _facts(
    export: Facts,
    split: EvalSplit,
    scored: list[Scored],
    shards: str,
    code: Code,
    maia_dir: Path,
    gated: int,
) -> Facts:
    rows = sum(len(part.games) for part in scored)
    hits = sum(int(part.ours.top1.sum()) for part in scored)
    return [
        ("Month", split.month),
        ("Data card SHA-256", split.card_sha256),
        ("Validation shards SHA-256", shards),
        ("Validation rows", f"{rows:,} (D86 records {D86_ROWS:,} for the whole split)"),
        ("Code zip SHA-256", code.zip_sha256),
        ("Commit", code.commit),
        *export,
        (
            "Our top-1 pooled over all rows",
            f"{hits / rows:.4f}, to read beside the checkpoint's validation_top1 above",
        ),
        (
            "Maia-2 files",
            ", ".join(f"{n} {sha256_of(maia_dir / f)}" for n, f in FILE_NAMES.items()),
        ),
        ("Maia-2 fixture", f"{gated} positions per model, top 3 within {TOLERANCE:g}"),
    ]


def _validate_locked(
    paths: ValidationPaths, code: Code, options: Options, log: Log
) -> str:
    """The order is the safety: our export is checked, then the shards are held to the
    manifest's tally, from three count columns, before any model opens. Then Maia-2's
    files must pass the fixture before any position is read. Only then is a position
    read and scored, and the tally is checked again on the rows scored.
    """
    record = read_record(paths.ours_dir)
    export = _export_facts(record)
    split = check_validation(paths.data_dir)
    _check_counts(read_columns(split.files, COUNT_COLUMNS).to_pydict(), split)
    models = Models(paths.ours_dir, paths.maia_dir, options.threads)
    gated = gate(models.maia, paths.fixture)
    table = read_columns(split.files, COLUMNS)
    data = table.to_pydict()
    _check_counts(data, split)
    log(f"Scoring all {table.num_rows} validation positions")
    parts = parts_of(data, np.zeros(table.num_rows, np.bool_))
    shards = shards_sha256(split)
    shared = {
        "split": SPLIT,
        "shards": shards,
        "zip_sha256": code.zip_sha256,
        "commit": code.commit,
    }
    saved, problems = load_scores(parts, models, shared, paths.out_dir, SCORES)
    if problems:
        raise partial.PartialError("\n".join(problems))
    scored = score_parts(parts, models, shared, saved, paths, log, SCORES)
    facts = _facts(export, split, scored, shards, code, paths.maia_dir, gated)
    text = render(facts, [class_result(part) for part in scored])
    partial.write(REPORT, text, paths.work_dir, paths.out_dir / REPORT)
    return text


def validate(
    paths: ValidationPaths,
    code: Code,
    options: Options = Options(),
    log: Log = say,
) -> str:
    """Scores our two files and Maia-2's on the whole validation split and writes the
    report. The split is a constant here, not an argument. A rerun in the same folder
    after a dropped session continues from the passes saved there.
    """
    _refuse_other_folders(paths)
    with locked(paths.out_dir, options.break_lock, LOCK):
        return _validate_locked(paths, code, options, log)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.validate")
    for name in ("data-dir", "ours-dir", "maia-dir", "out-dir", "work-dir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--zip-sha256", type=hex_digits(64), required=True)
    parser.add_argument("--commit", type=hex_digits(40), required=True)
    parser.add_argument("--threads", type=positive, default=DEFAULT_THREADS)
    parser.add_argument("--break-lock", action="store_true")
    args = parser.parse_args(argv)
    paths = ValidationPaths(
        args.data_dir,
        args.ours_dir,
        args.maia_dir,
        args.fixture,
        args.out_dir,
        args.work_dir,
    )
    validate(
        paths,
        Code(args.zip_sha256, args.commit),
        Options(args.threads, args.break_lock),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
