import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import torch
from torch import Tensor

from shadow import fit, parity, stats, weights
from shadow.export import (
    FAMILIES,
    FIRST_TRAINED,
    UNTRAINED_HALF_MOVES,
    Family,
    Game,
    Loaded,
    load_games,
)
from shadow.maia2 import load_model
from shadow.maia2_model import MAIA2Model
from shadow.paths import require_outside_repo
from shadow.positions import build_positions
from shadow.scoring import Scores, evaluate
from shadow.split import HELD_OUT_PERCENT, INNER_PERCENT, Split, split_games

MIN_GAMES = 150
NOT_ENOUGH = "Not enough games yet"
POINTS = 100
DIGITS = 4


def code_version() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def settings() -> dict[str, Any]:
    return {
        "min_games": MIN_GAMES,
        "held_out_percent": HELD_OUT_PERCENT,
        "inner_percent": INNER_PERCENT,
        "learning_rate": fit.E_LEARNING_RATE,
        "pull": fit.E_PULL,
        "batch": fit.E_BATCH,
        "min_updates": fit.E_MIN_UPDATES,
        "max_updates": fit.E_MAX_UPDATES,
        "check_every": fit.E_CHECK_EVERY,
        "patience": fit.E_PATIENCE,
        "seed": fit.E_SEED,
    }


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _positions_in(games: Sequence[Game], first: int) -> int:
    return sum(len(game.user_half_moves(first)) for game in games)


def count_lines(loaded: Loaded) -> list[str]:
    """What the export holds, per family. Nothing is fitted."""
    lines = [f"Usable games: {len(loaded.games)}. Not usable: {loaded.unusable}."]
    for family in FAMILIES:
        games = tuple(g for g in loaded.games if g.family == family)
        held_out = split_games(games).held_out
        held_positions = _positions_in(held_out, FIRST_TRAINED)
        floor = "meets" if len(games) >= MIN_GAMES else "is below"
        enough = stats.enough(len(held_out), held_positions)
        lines.append(
            f"{family}: {len(games)} games, "
            f"{_positions_in(games, FIRST_TRAINED)} positions from half-move 11; "
            f"{floor} the {MIN_GAMES}-game floor; "
            f"held out: {len(held_out)} games, {held_positions} positions "
            f"({'enough' if enough else 'too few'} to tell)."
        )
    return lines


def _counts(games: Sequence[Game], parts: Split) -> dict[str, Any]:
    return {
        "games": {
            "usable": len(games),
            "train": len(parts.train),
            "inner": len(parts.inner),
            "held_out": len(parts.held_out),
        },
        "positions": {
            "train": _positions_in(parts.train, FIRST_TRAINED),
            "inner": _positions_in(parts.inner, FIRST_TRAINED),
            "held_out": _positions_in(parts.held_out, FIRST_TRAINED),
            "held_out_from_first_move": _positions_in(parts.held_out, 1),
        },
    }


def _summary(scores: Scores, mask: Tensor) -> dict[str, float]:
    return {
        "top1": round(float(scores.top1[mask].mean()) * POINTS, DIGITS),
        "top3": round(float(scores.top3[mask].mean()) * POINTS, DIGITS),
        "log_loss": round(float(scores.nll[mask].mean()), DIGITS),
    }


def _intervals(
    shadow: Scores, baseline: Scores, game: Tensor, mask: Tensor
) -> dict[str, stats.Interval]:
    return {
        name: stats.paired_interval(
            (getattr(shadow, column) - getattr(baseline, column))[mask]
            .double()
            .numpy(),
            game[mask].numpy(),
        )
        for name, column in (("top1", "top1"), ("top3", "top3"), ("log_loss", "nll"))
    }


def _shown(intervals: dict[str, stats.Interval]) -> dict[str, dict[str, float]]:
    shown = {}
    for name, interval in intervals.items():
        scale = 1 if name == "log_loss" else POINTS
        shown[name] = {
            "mean": round(interval.mean * scale, DIGITS),
            "low": round(interval.low * scale, DIGITS),
            "high": round(interval.high * scale, DIGITS),
        }
    return shown


def _held_out_figures(
    shadow: Scores, baseline: Scores, game: Tensor, mask: Tensor
) -> tuple[dict[str, Any], dict[str, stats.Interval]]:
    intervals = _intervals(shadow, baseline, game, mask)
    return {
        "positions": int(mask.sum()),
        "baseline": _summary(baseline, mask),
        "shadow": _summary(shadow, mask),
        "difference": _shown(intervals),
    }, intervals


def measure(model: MAIA2Model, parts: Split) -> dict[str, Any]:
    """Fits R and E on the training games, lets the inner validation games choose
    one, and scores that one against plain Maia-2 on the held-out games, once.
    """
    model.eval().requires_grad_(False)
    train = build_positions(model, parts.train, FIRST_TRAINED)
    inner = build_positions(model, parts.inner, FIRST_TRAINED)
    held = build_positions(model, parts.held_out, 1)
    rows = fit.group_rows(model)
    _log("R: trying the 11 rating groups")
    group = fit.pick_group(model, train)
    rating_loss = fit.mean_nll(model, inner, rows[group].expand(len(inner), -1))
    _log("E: learning the vector")
    learned = fit.learn_embedding(model, train, inner, rows[group])
    chosen = "embedding" if learned.inner_nll < rating_loss else "rating"
    vector = learned.vector if chosen == "embedding" else rows[group]
    _log(f"Scoring the held-out games once with {chosen}")
    baseline = evaluate(model, held, rows[held.self_bucket])
    shadow = evaluate(model, held, vector.expand(len(held), -1))
    main_moves = held.half_move > UNTRAINED_HALF_MOVES
    main, intervals = _held_out_figures(shadow, baseline, held.game, main_moves)
    every, _ = _held_out_figures(
        shadow, baseline, held.game, torch.ones_like(main_moves)
    )
    return {
        "chosen": chosen,
        "rating_group": group,
        "inner_validation": {
            "rating_log_loss": round(rating_loss, DIGITS),
            "embedding_log_loss": round(learned.inner_nll, DIGITS),
            "embedding_updates": learned.updates,
            "embedding_best_update": learned.best_update,
        },
        "held_out": main,
        "held_out_from_first_move": every,
        "verdict": stats.verdict(
            len(parts.held_out), main["positions"], intervals["top1"], intervals["top3"]
        ),
    }


def look_key(family: Family, held_out: Sequence[Game]) -> str:
    games = "\n".join(sorted(game.key for game in held_out))
    return hashlib.sha256(f"{code_version()}\n{family}\n{games}".encode()).hexdigest()


def _stored(marker: Path) -> dict[str, Any]:
    try:
        report: dict[str, Any] = json.loads(marker.read_text())["report"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(
            f"{marker} cannot be read. It stands for a look already taken: "
            "do not delete it without a ruling"
        ) from error
    return report


def _keep(marker: Path, report: dict[str, Any]) -> None:
    part = marker.with_suffix(".part")
    part.write_text(json.dumps({"report": report}))
    part.replace(marker)


def family_report(
    family: Family, games: tuple[Game, ...], folder: Path, out: Path
) -> dict[str, Any]:
    parts = split_games(games)
    report = _counts(games, parts)
    if len(games) < MIN_GAMES:
        return {**report, "verdict": NOT_ENOUGH}
    if not stats.enough(len(parts.held_out), report["positions"]["held_out"]):
        return {**report, "verdict": stats.TOO_FEW}
    marker = out / f"look-{family}-{look_key(family, parts.held_out)[:16]}.json"
    if marker.exists():
        _log(f"{family}: these held-out games were scored already: stored report")
        return _stored(marker)
    model = load_model(weights.verified(folder)[family])
    report = {**report, **measure(model, parts)}
    _keep(marker, report)
    return report


def run(loaded: Loaded, folder: Path, out: Path) -> dict[str, Any]:
    return {
        "code_version": code_version()[:12],
        "settings": settings(),
        "unusable_rows": loaded.unusable,
        "families": {
            family: family_report(
                family,
                tuple(g for g in loaded.games if g.family == family),
                folder,
                out,
            )
            for family in FAMILIES
        },
    }


def main(argv: Sequence[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m shadow.experiment")
    parser.add_argument("export", type=Path, help="the export file from Settings")
    parser.add_argument("--count-only", action="store_true")
    parser.add_argument("--weights", type=Path, help="the folder of shadow.weights")
    parser.add_argument("--out", type=Path, help="a folder outside the repo")
    args = parser.parse_args(argv)
    export = require_outside_repo(args.export)
    if args.count_only:
        print("\n".join(count_lines(load_games(export))))
        return
    if args.weights is None or args.out is None:
        parser.error("--weights and --out are needed unless --count-only is given")
    out = require_outside_repo(args.out)
    folder = args.weights.expanduser()
    torch.set_num_threads(parity.THREADS)
    parity.require_agreement(folder)
    out.mkdir(parents=True, exist_ok=True)
    report = json.dumps(run(load_games(export), folder, out), indent=2)
    (out / "report.json").write_text(report)
    print(report)


if __name__ == "__main__":
    main(sys.argv[1:])
