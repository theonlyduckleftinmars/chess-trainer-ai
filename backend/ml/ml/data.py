import argparse
import contextlib
import hashlib
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ml.arguments import hex_digits, positive
from ml.card import render
from ml.folder import DataError
from ml.frozen import Frozen, open_frozen
from ml.lichess import (
    SOURCE,
    ByteSource,
    Source,
    Verified,
    check_complete,
    decompressed,
    open_url,
)
from ml.lock import locked
from ml.manifest import (
    VERSION,
    Manifest,
    ManifestError,
    load,
    merge_counts,
    publish,
    save,
)
from ml.pgn import GameReader
from ml.settings import SPLITS, Plan
from ml.shard import Shard, read_shard

CARD = "data_card.txt"


def say(message: str) -> None:
    print(message, flush=True)


@dataclass(frozen=True)
class Code:
    zip_sha256: str
    commit: str


def _fresh(source: Source, code: Code, plan: Plan, frozen: Frozen) -> Manifest:
    return Manifest(
        version=VERSION,
        month=source.month,
        source_bytes=source.size,
        source_sha256=source.sha256,
        zip_sha256=code.zip_sha256,
        commit=code.commit,
        shards=0,
        games_read=0,
        complete=False,
        first_game=None,
        last_game=None,
        files={},
        counts={},
        train_chunk_cap=plan.train_chunk_cap,
        frozen_card_sha256=frozen.card_sha256,
        frozen_commit=frozen.commit,
        frozen_rows=frozen.rows,
        frozen_digests={},
    )


def _same_job(
    manifest: Manifest, source: Source, code: Code, plan: Plan, frozen: Frozen
) -> bool:
    return (
        manifest.version == VERSION
        and manifest.month == source.month
        and manifest.source_sha256 == source.sha256
        and manifest.zip_sha256 == code.zip_sha256
        and manifest.commit == code.commit
        and manifest.train_chunk_cap == plan.train_chunk_cap
        and manifest.frozen_card_sha256 == frozen.card_sha256
    )


def _check_shards(manifest: Manifest, out_dir: Path) -> None:
    expected = {
        f"{split}/shard-{number:05d}.parquet"
        for number in range(manifest.shards)
        for split in SPLITS
    }
    if set(manifest.files) != expected:
        raise ManifestError("The manifest does not list the shards it counts")
    for name, rows in manifest.files.items():
        try:
            found = pq.ParquetFile(out_dir / name).metadata.num_rows
        except (OSError, pa.ArrowException) as error:
            raise ManifestError(
                f"A shard file is missing or unreadable: {name}"
            ) from error
        if found != rows:
            raise ManifestError(f"A shard file holds {found} rows, not {rows}: {name}")


def _write_shard(
    manifest: Manifest, shard: Shard, frozen: Frozen, out_dir: Path, work_dir: Path
) -> Manifest:
    digests = frozen.check(manifest.shards, shard.tables)
    files: dict[str, int] = {}
    sizes: dict[str, int] = {}
    for split, table in shard.tables.items():
        name = f"{split}/shard-{manifest.shards:05d}.parquet"
        local = work_dir / name
        local.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, local, compression="zstd")
        publish(local, out_dir / name)
        sizes[split] = local.stat().st_size
        if not local.samefile(out_dir / name):
            local.unlink()
        files[name] = table.num_rows
    firsts = [s for s in (manifest.first_game, shard.first_game) if s is not None]
    lasts = [s for s in (manifest.last_game, shard.last_game) if s is not None]
    updated = replace(
        manifest,
        shards=manifest.shards + 1,
        games_read=manifest.games_read + shard.games,
        first_game=min(firsts) if firsts else None,
        last_game=max(lasts) if lasts else None,
        files={**manifest.files, **files},
        counts=merge_counts(manifest.counts, {**shard.counts, "bytes": sizes}),
        frozen_digests={**(manifest.frozen_digests or {}), **digests},
    )
    save(updated, work_dir, out_dir)
    return updated


def _write_card(
    manifest: Manifest,
    source: Source,
    plan: Plan,
    out_dir: Path,
    work_dir: Path,
    failed: str | None = None,
) -> str:
    text = render(manifest, source, plan, failed)
    work_dir.mkdir(parents=True, exist_ok=True)
    local = work_dir / CARD
    local.write_text(text)
    publish(local, out_dir / CARD)
    return hashlib.sha256(text.encode()).hexdigest()


def run(
    plan: Plan,
    source: Source,
    open_stream: Callable[[], ByteSource],
    out_dir: Path,
    work_dir: Path,
    code: Code,
    frozen_from: Path,
    max_shards: int | None = None,
    log: Callable[[str], None] = say,
    break_lock: bool = False,
) -> Manifest:
    if out_dir.resolve() == work_dir.resolve():
        raise ValueError(
            "The work folder must be on the VM disk, not the output folder"
        )
    frozen = open_frozen(frozen_from, source)
    with locked(out_dir, break_lock):
        return _run_locked(
            plan, source, open_stream, out_dir, work_dir, code, frozen, max_shards, log
        )


def _run_locked(
    plan: Plan,
    source: Source,
    open_stream: Callable[[], ByteSource],
    out_dir: Path,
    work_dir: Path,
    code: Code,
    frozen: Frozen,
    max_shards: int | None,
    log: Callable[[str], None],
) -> Manifest:
    manifest = load(out_dir) or _fresh(source, code, plan, frozen)
    if not _same_job(manifest, source, code, plan, frozen):
        raise ManifestError(
            "This folder holds data from another month, another version of the "
            "code or another frozen folder. Use a new folder"
        )
    _check_shards(manifest, out_dir)
    if manifest.complete:
        log(f"Already complete: {manifest.shards} shards")
        return manifest
    try:
        manifest = _read_shards(
            manifest,
            plan,
            source,
            open_stream,
            frozen,
            out_dir,
            work_dir,
            max_shards,
            log,
        )
    except DataError as error:
        saved = load(out_dir) or manifest
        _write_card(saved, source, plan, out_dir, work_dir, str(error))
        raise
    log(f"Data card SHA-256: {_write_card(manifest, source, plan, out_dir, work_dir)}")
    return manifest


def _read_shards(
    manifest: Manifest,
    plan: Plan,
    source: Source,
    open_stream: Callable[[], ByteSource],
    frozen: Frozen,
    out_dir: Path,
    work_dir: Path,
    max_shards: int | None,
    log: Callable[[str], None],
) -> Manifest:
    stream = Verified(open_stream())
    with contextlib.closing(stream):
        reader = GameReader(decompressed(stream))
        reader.skip(manifest.games_read)
        games = reader.games()
        written, ended = 0, False
        while not ended and (max_shards is None or written < max_shards):
            shard = read_shard(games, manifest.games_read, plan, manifest.counts)
            ended = shard.games < plan.shard_games or reader.exhausted
            if ended:
                check_complete(stream, source)
            if shard.games:
                manifest = _write_shard(manifest, shard, frozen, out_dir, work_dir)
                written += 1
                rows = sum(t.num_rows for t in shard.tables.values())
                log(
                    f"Shard {manifest.shards - 1} written: "
                    f"{manifest.games_read:,} games read, {rows:,} positions"
                )
        if ended:
            frozen.check_end(manifest.shards)
            manifest = replace(manifest, complete=True)
            save(manifest, work_dir, out_dir)
    return manifest


def main(
    argv: Sequence[str] | None = None,
    source: Source = SOURCE,
    open_stream: Callable[[], ByteSource] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.data")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--zip-sha256", type=hex_digits(64), required=True)
    parser.add_argument("--commit", type=hex_digits(40), required=True)
    parser.add_argument("--frozen-from", type=Path, required=True)
    parser.add_argument("--shards", type=positive)
    parser.add_argument("--break-lock", action="store_true")
    args = parser.parse_args(argv)
    run(
        Plan(),
        source,
        open_stream or (lambda: open_url(source)),
        args.out_dir,
        args.work_dir,
        Code(args.zip_sha256, args.commit),
        args.frozen_from,
        args.shards,
        break_lock=args.break_lock,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
