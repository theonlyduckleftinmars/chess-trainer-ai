from collections import Counter
from collections.abc import Callable, Iterable, Mapping

import pyarrow as pa

from app.judging import MAIA_BUCKET_WIDTH, MAIA_BUCKETS, MAIA_FIRST_BUCKET_FROM
from ml.lichess import Source
from ml.manifest import Manifest
from ml.rows import SCHEMA
from ml.settings import (
    CLOCK_BANDS,
    FIRST_HALF_MOVE,
    HALF_MOVE_BANDS,
    MAX_RATING,
    MIN_CLOCK_SECONDS,
    MIN_RATING,
    SPLITS,
    TIME_CLASSES,
    Plan,
)

GROUPS = range(MAIA_BUCKETS)


def group_label(group: int) -> str:
    low = (
        MIN_RATING if group == 0 else MAIA_FIRST_BUCKET_FROM + group * MAIA_BUCKET_WIDTH
    )
    high = (
        MAX_RATING
        if group == MAIA_BUCKETS - 1
        else MAIA_FIRST_BUCKET_FROM + (group + 1) * MAIA_BUCKET_WIDTH - 1
    )
    return f"{low}-{high}"


def table(header: list[str], lines: Iterable[list[str]]) -> list[str]:
    grid = [header, *lines]
    widths = [max(len(row[i]) for row in grid) for i in range(len(header))]
    return [
        "  "
        + "  ".join(cell.rjust(width) for cell, width in zip(row, widths, strict=True))
        for row in grid
    ]


def _type_name(kind: pa.DataType) -> str:
    return "float32" if pa.types.is_float32(kind) else str(kind)


def number(value: int) -> str:
    return f"{value:,}"


def _rows_by(
    counts: Mapping[str, int], pick: Callable[[list[str]], str]
) -> Counter[str]:
    totals: Counter[str] = Counter()
    for key, value in counts.items():
        totals[pick(key.split("|"))] += value
    return totals


def _status(manifest: Manifest) -> str:
    if manifest.complete:
        return "COMPLETE. The whole month was read and checked."
    return (
        f"PARTIAL. {manifest.shards} shards and {number(manifest.games_read)} games "
        "were read; the run stopped before the end of the month."
    )


def _source_lines(manifest: Manifest, source: Source) -> list[str]:
    checked = "yes" if manifest.complete else "no"
    return [
        f"  Lichess standard rated games, {source.month} (CC0)",
        f"  URL: {source.url}",
        f"  Bytes listed by Lichess: {number(manifest.source_bytes)}",
        f"  SHA-256 listed by Lichess: {manifest.source_sha256}",
        f"  Bytes equal Content-Length and SHA-256 equal to Lichess's: {checked}",
        f"  Code zip SHA-256: {manifest.zip_sha256}",
        f"  Code zip commit: {manifest.commit}",
    ]


def _filter_lines(plan: Plan) -> list[str]:
    classes = ", ".join(f"{name} {low}-{high}" for name, low, high in TIME_CLASSES)
    return [
        f"  Time class from TimeControl (base + 40 x increment, seconds): {classes}",
        "  Termination exactly Normal or Time forfeit; no BOT title on either side",
        f"  Both ratings {MIN_RATING} to {MAX_RATING}",
        f"  Positions from half-move {FIRST_HALF_MOVE}, with both clocks at "
        f"{MIN_CLOCK_SECONDS} seconds or more; the mover's clock is the one after "
        "their own previous move",
        "  22 cells: blitz or rapid x Maia-2's 11 rating groups of the mover; in every "
        f"{number(plan.chunk_games)} games read, game-sides are taken in order until "
        f"a cell has {number(plan.chunk_cap)} positions; at most "
        f"{number(plan.cell_target)} positions per cell",
        "  Split by the SHA-256 of the game ID modulo 22: 0 validation, 1 test, "
        "the rest train",
    ]


def _game_lines(manifest: Manifest) -> list[str]:
    games = manifest.counts.get("games", {})
    dropped = manifest.counts.get("dropped", {})
    return [
        f"  Read: {number(manifest.games_read)}",
        f"  First game: {manifest.first_game or 'unknown'}",
        f"  Last game: {manifest.last_game or 'unknown'}",
        f"  Bots dropped: {number(dropped.get('bot', 0))}",
        f"  Dropped by the other header filters: time class "
        f"{number(dropped.get('time_class', 0))}, termination "
        f"{number(dropped.get('termination', 0))}, rating "
        f"{number(dropped.get('rating', 0))}, game ID "
        f"{number(dropped.get('site', 0))}",
        f"  Games refused (no moves, not standard chess, an illegal move, bad text, "
        f"or a clock count unlike the move count): {number(games.get('refused', 0))}",
        f"  Not parsed because their cells were full: {number(games.get('full', 0))}",
        f"  Parsed: {number(games.get('parsed', 0))}",
    ]


def _cell_table(manifest: Manifest) -> list[str]:
    cells = manifest.counts.get("cells", {})
    names = [name for name, _, _ in TIME_CLASSES]
    return table(
        ["rating group", *names],
        (
            [group_label(g), *(number(cells.get(f"{n}/{g}", 0)) for n in names)]
            for g in GROUPS
        ),
    )


def _split_table(rows: Mapping[str, int]) -> list[str]:
    names = [name for name, _, _ in TIME_CLASSES]
    by_split_class = _rows_by(rows, lambda p: f"{p[0]}|{p[1]}")
    return table(
        ["split", *names, "total"],
        (
            [
                split,
                *(number(by_split_class[f"{split}|{n}"]) for n in names),
                number(sum(by_split_class[f"{split}|{n}"] for n in names)),
            ]
            for split in SPLITS
        ),
    )


def _pair_table(pairs: Mapping[str, int]) -> list[str]:
    return table(
        ["mover \\ opponent", *(group_label(g) for g in GROUPS)],
        (
            [group_label(m), *(number(pairs.get(f"{m}/{o}", 0)) for o in GROUPS)]
            for m in GROUPS
        ),
    )


def render(manifest: Manifest, source: Source, plan: Plan) -> str:
    counts = manifest.counts
    rows = counts.get("rows", {})
    by_band = _rows_by(rows, lambda p: p[3])
    hundreds = counts.get("hundreds", {})
    clocks = counts.get("clocks", {})
    lines = [
        "CHESS COACH TRAINING DATA CARD",
        "",
        f"Status: {_status(manifest)}",
        "",
        "Source and code",
        *_source_lines(manifest, source),
        "",
        "Filters",
        *_filter_lines(plan),
        "",
        "Games",
        *_game_lines(manifest),
        "",
        f"Positions: {number(sum(rows.values()))}, {manifest.shards} shards per split",
        *_split_table(rows),
        "",
        f"Positions per cell (target {number(plan.cell_target)} each)",
        *_cell_table(manifest),
        "",
        "Positions by half-move band",
        *table(
            ["band", "positions"],
            ([name, number(by_band[name])] for name, _, _ in HALF_MOVE_BANDS),
        ),
        "",
        "Positions by the mover's clock",
        *table(
            ["band", "positions"],
            ([name, number(clocks.get(name, 0))] for name, _, _ in CLOCK_BANDS),
        ),
        "",
        "Positions by mover and opponent rating group",
        *_pair_table(counts.get("pairs", {})),
        "",
        "Positions by the mover's rating, in 100-point steps",
        *table(
            ["from", "positions"],
            (
                [str(low), number(hundreds.get(str(low), 0))]
                for low in range(MIN_RATING, MAX_RATING + 1, 100)
            ),
        ),
        "",
        "Files",
        "  Folders train, validation and test, each with shard-NNNNN.parquet files "
        f"(one per {number(plan.shard_games)} games read).",
        "  Fields: " + ", ".join(f"{f.name} ({_type_name(f.type)})" for f in SCHEMA),
        "  history holds the 8 half-moves before the position in UCI, oldest first, "
        "and bit i of history_captures is set when the i-th of them captured, en "
        "passant included. Every row has 8 because positions start at half-move "
        f"{FIRST_HALF_MOVE}.",
        "  Player names and titles are never read into a row.",
        "  game_hash is the first 16 hex digits of the SHA-256 of the Lichess game ID. "
        "Anyone with the public database can hash its game IDs and find the game "
        "behind a row, so the rows are not anonymous.",
    ]
    return "\n".join(lines) + "\n"
