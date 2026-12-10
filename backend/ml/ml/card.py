import hashlib
from collections import Counter
from collections.abc import Callable, Iterable, Mapping

import pyarrow as pa

from app.history_encoding import HISTORY_MOVES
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


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "0.0%"


def _status(manifest: Manifest, failed: str | None) -> str:
    if failed:
        return (
            f"PARTIAL. A check failed and the job stopped after {manifest.shards} "
            f"shards and {number(manifest.games_read)} games. {failed}"
        )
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


def _filter_lines() -> list[str]:
    classes = ", ".join(f"{name} {low}-{high}" for name, low, high in TIME_CLASSES)
    return [
        f"  Time class from TimeControl (base + 40 x increment, seconds): {classes}",
        "  Termination exactly Normal or Time forfeit; no BOT title on either side",
        f"  Both ratings {MIN_RATING} to {MAX_RATING}",
        f"  Positions from half-move {FIRST_HALF_MOVE}, with both clocks at "
        f"{MIN_CLOCK_SECONDS} seconds or more; the mover's clock is the one after "
        "their own previous move",
    ]


def _sampling_lines(plan: Plan) -> list[str]:
    return [
        "  22 cells: blitz or rapid x Maia-2's 11 rating groups of the mover. Two "
        "rules read the same games in the same order, and both count the game-sides "
        "of every split",
        f"  D86's rule: in every {number(plan.chunk_games)} games read, game-sides "
        f"are taken in order until a cell has {number(plan.chunk_cap)} positions; at "
        f"most {number(plan.cell_target)} per cell. It writes validation and test "
        "rows only",
        f"  Train rule: the same, at {number(plan.train_chunk_cap)} positions per "
        f"chunk and at most {number(plan.train_cell_target)} per cell. It writes "
        "train rows only, for train games only",
        "  Split by the SHA-256 of the game ID modulo 22: 0 validation, 1 test, "
        "the rest train",
    ]


def _frozen_lines(manifest: Manifest) -> list[str]:
    rows = manifest.frozen_rows or {}
    return [
        f"  D86 data card SHA-256: {manifest.frozen_card_sha256}",
        f"  D86 code zip commit: {manifest.frozen_commit}",
        "  D86 positions: "
        + ", ".join(f"{split} {number(rows.get(split, 0))}" for split in SPLITS),
    ]


def _check_lines(manifest: Manifest, failed: str | None) -> list[str]:
    confirmed = not failed and manifest.shards > 0
    digests = manifest.frozen_digests or {}
    written = _rows_by(manifest.counts.get("rows", {}), lambda p: p[0])
    games = manifest.counts.get("split_games", {})
    lines = [
        "  Validation and test equal D86 row for row, on its 8 fields: "
        + ("yes" if confirmed else "not confirmed")
    ]
    for split in ("validation", "test"):
        names = sorted(n for n in digests if n.startswith(f"{split}/"))
        chained = hashlib.sha256("".join(digests[n] for n in names).encode())
        lines.append(
            f"    {split}: {number(written[split])} rows in {len(names)} shards, "
            f"SHA-256 of the shards' hashes {chained.hexdigest()}"
        )
    zero = "0" if confirmed else "not confirmed"
    return [
        *lines,
        f"  Train rows whose game is in validation or test: {zero}",
        f"  Validation rows whose game is in test: {zero}",
        "  Distinct games: "
        + ", ".join(f"{split} {number(games.get(split, 0))}" for split in SPLITS),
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


def _cell_table(manifest: Manifest, plan: Plan) -> list[str]:
    names = [name for name, _, _ in TIME_CLASSES]
    train = _rows_by(
        {k: v for k, v in manifest.counts.get("rows", {}).items() if k[:6] == "train|"},
        lambda p: f"{p[1]}/{p[2]}",
    )
    full = manifest.counts.get("full_chunks", {})
    chunks = -(-manifest.games_read // plan.chunk_games)
    return table(
        ["rating group", *(f"{n} {what}" for n in names for what in ("train", "fill"))],
        (
            [
                group_label(g),
                *(
                    cell
                    for n in names
                    for cell in (
                        number(train[f"{n}/{g}"]),
                        percent(full.get(f"{n}/{g}", 0), chunks),
                    )
                ),
            ]
            for g in GROUPS
        ),
    )


def _band_table(rows: Mapping[str, int]) -> list[str]:
    by_split_band = _rows_by(rows, lambda p: f"{p[0]}|{p[3]}")
    totals = {
        split: sum(by_split_band[f"{split}|{name}"] for name, _, _ in HALF_MOVE_BANDS)
        for split in SPLITS
    }
    return table(
        ["band", *SPLITS],
        (
            [
                name,
                *(
                    f"{number(by_split_band[f'{s}|{name}'])} "
                    f"({percent(by_split_band[f'{s}|{name}'], totals[s])})"
                    for s in SPLITS
                ),
            ]
            for name, _, _ in HALF_MOVE_BANDS
        ),
    )


def _history_lines(manifest: Manifest) -> list[str]:
    history = manifest.counts.get("history", {})
    return [
        f"  Rows with fewer than {HISTORY_MOVES} earlier moves: "
        f"{number(history.get('short', 0))}",
        "  Share of history moves that capture: "
        f"{percent(history.get('captures', 0), history.get('moves', 0))}",
    ]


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


def _file_lines(manifest: Manifest, plan: Plan) -> list[str]:
    sizes = manifest.counts.get("bytes", {})
    return [
        "  Folders train, validation and test, each with shard-NNNNN.parquet files "
        f"(one per {number(plan.shard_games)} games read).",
        "  Shards and bytes per split: "
        + ", ".join(
            f"{split} {manifest.shards} shards {number(sizes.get(split, 0))} bytes"
            for split in SPLITS
        ),
        "  Fields: " + ", ".join(f"{f.name} ({_type_name(f.type)})" for f in SCHEMA),
        "  history holds the 8 half-moves before the position in UCI, oldest first, "
        "and bit i of history_captures is set when the i-th of them captured, en "
        "passant included (bit 0 is the oldest). Every row has 8 because positions "
        f"start at half-move {FIRST_HALF_MOVE}.",
        "  Player names and titles are never read into a row.",
        "  game_hash is the first 16 hex digits of the SHA-256 of the Lichess game ID. "
        "Anyone with the public database can hash its game IDs and find the game "
        "behind a row, so the rows are not anonymous.",
    ]


def render(
    manifest: Manifest, source: Source, plan: Plan, failed: str | None = None
) -> str:
    counts = manifest.counts
    rows = counts.get("rows", {})
    hundreds = counts.get("hundreds", {})
    clocks = counts.get("clocks", {})
    lines = [
        "CHESS COACH TRAINING DATA CARD",
        "",
        f"Status: {_status(manifest, failed)}",
        "",
        "Source and code",
        *_source_lines(manifest, source),
        "",
        "Frozen from (the D86 folder)",
        *_frozen_lines(manifest),
        "",
        "Filters",
        *_filter_lines(),
        "",
        "Sampling",
        *_sampling_lines(plan),
        "",
        "Checks (each shard is checked before it is written)",
        *_check_lines(manifest, failed),
        "",
        "Games",
        *_game_lines(manifest),
        "",
        f"Positions: {number(sum(rows.values()))}, {manifest.shards} shards per split",
        *_split_table(rows),
        "",
        "Train rows per cell, and the share of chunks in which the cell reached "
        f"{number(plan.train_chunk_cap)}",
        *_cell_table(manifest, plan),
        "",
        "Positions by half-move band, per split",
        *_band_table(rows),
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
        "History",
        *_history_lines(manifest),
        "",
        "Files",
        *_file_lines(manifest, plan),
    ]
    return "\n".join(lines) + "\n"
