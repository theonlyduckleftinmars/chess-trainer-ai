"""Builds the player card's reference: the app's own review of public Lichess games,
pooled into weighted rates per rating group, time class and row.

    uv run python -m scripts.player_card_reference --groups 1400 --time-classes blitz \\
        --games 20 --limit 20

Nothing here starts a full run by itself: the default sample is every cell, so pass
`--groups`, `--time-classes` and `--limit` to keep a run small.
"""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from app.engine import NODE_LIMIT, EngineError
from app.vocab import TimeClass
from app.weakness_tags import PHASE_VERSION
from scripts import reference_dump as dump
from scripts import reference_review as review
from scripts import reference_sample as sampling
from scripts import reference_stats as stats
from scripts.reference_config import (
    DATA_DIR,
    DUMP_NAME,
    DUMP_SHA256,
    GAMES_PER_CELL,
    GROUP_EDGES,
    HOST_PREFIX,
    MIN_HALF_MOVES,
    SEED,
    TIME_CLASSES,
    WEIGHTS,
)


def fingerprint() -> str:
    """Results are only reused when everything that shapes them is the same."""
    parts = [DUMP_SHA256, SEED, GROUP_EDGES, MIN_HALF_MOVES, NODE_LIMIT, PHASE_VERSION]
    parts += [sorted(WEIGHTS.items())]
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:12]


def _numbers(value: str) -> frozenset[int]:
    try:
        return frozenset(int(part) for part in value.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("must be whole numbers, comma apart") from None


def _classes(value: str) -> frozenset[TimeClass]:
    wanted = frozenset(value.split(","))
    chosen = frozenset(name for name in TIME_CLASSES if name in wanted)
    if len(chosen) != len(wanted):
        raise argparse.ArgumentTypeError(f"must be some of {', '.join(TIME_CLASSES)}")
    return chosen


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--groups", type=_numbers, default=frozenset(GROUP_EDGES[:-1]))
    parser.add_argument(
        "--time-classes", type=_classes, default=frozenset(TIME_CLASSES)
    )
    parser.add_argument("--games", type=int, default=GAMES_PER_CELL)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--no-review", action="store_true")
    return parser


def _run_reviews(
    games: list[sampling.Sampled], results: Path, limit: int | None
) -> None:
    todo = review.pending(games, review.load_results(results))
    todo = todo if limit is None else todo[:limit]
    started = time.monotonic()
    for number, game in enumerate(todo, start=1):
        review.append_result(results, review.review(game))
        spent = time.monotonic() - started
        print(
            f"{number}/{len(todo)} reviewed, {spent / number:.1f} s per game",
            file=sys.stderr,
        )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.games < 1 or (args.limit is not None and args.limit < 1):
        print("error: --games and --limit must be at least 1", file=sys.stderr)
        return 1
    if not args.groups <= frozenset(GROUP_EDGES[:-1]):
        print(f"error: --groups must be some of {GROUP_EDGES[:-1]}", file=sys.stderr)
        return 1
    data_dir: Path = args.data_dir
    results = data_dir / f"results-{fingerprint()}.jsonl"
    try:
        if not args.no_review:
            path = data_dir / DUMP_NAME
            dump.fetch(HOST_PREFIX + DUMP_NAME, path, DUMP_SHA256)
            games = sampling.sample(
                dump.split_games(dump.stream_lines(path)),
                args.games,
                args.groups,
                args.time_classes,
            )
            print(f"sampled {len(games)} games", file=sys.stderr)
            _run_reviews(games, results, args.limit)
        output = stats.build_output(review.load_results(results))
    except (dump.DumpError, EngineError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    target = data_dir / "reference.json"
    target.write_text(stats.dumps(output), encoding="utf-8")
    print(f"wrote {target}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
