import hashlib
import io
import json
from dataclasses import asdict
from itertools import islice
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from app.judging import bucket
from ml.frozen import FIELDS
from ml.lichess import Source
from ml.manifest import TRAIN_FIELDS, Manifest
from ml.pgn import GameReader, read_tags, screen
from ml.positions import extract
from ml.rows import Row, cell_key, game_hash, split_of, table_of
from ml.sampler import Sampler
from ml.settings import SPLITS, Plan

CARD = "CHESS COACH TRAINING DATA CARD\n\nStatus: COMPLETE. The whole month was read.\n"
COMMIT = "d" * 40


def old_shards(text: str | bytes, plan: Plan) -> list[dict[str, pa.Table]]:
    """What the D86 job wrote for these games: one rule, 8 fields, the code before
    the train rule, kept here as the reference the new job must reproduce.
    """
    data = text.encode() if isinstance(text, str) else text
    games = GameReader(io.BytesIO(data)).games()
    sampler = Sampler(plan.chunk_cap, plan.cell_target, {})
    shards: list[dict[str, pa.Table]] = []
    index = 0
    while batch := list(islice(games, plan.shard_games)):
        rows: dict[str, list[Row]] = {split: [] for split in SPLITS}
        for raw in batch:
            if index % plan.chunk_games == 0:
                sampler.new_chunk()
            index += 1
            found = screen(read_tags(raw.headers))
            if isinstance(found, str):
                continue
            cells = [
                cell_key(found.time_class, bucket(r))
                for r in (found.white_rating, found.black_rating)
            ]
            if all(sampler.room(cell) == 0 for cell in cells):
                continue
            sides = extract(raw)
            if sides is None:
                continue
            ratings = (found.white_rating, found.black_rating)
            for side, mover, opponent in zip(
                sides, ratings, ratings[::-1], strict=True
            ):
                cell = cell_key(found.time_class, bucket(mover))
                for p in sampler.take(cell, side):
                    rows[split_of(found.game_id)].append(
                        Row(
                            p.fen,
                            p.move,
                            mover,
                            opponent,
                            p.clock,
                            found.time_class,
                            p.half_move,
                            game_hash(found.game_id),
                            p.history,
                            p.history_captures,
                        )
                    )
        shards.append({s: table_of(rows[s]).select(FIELDS) for s in SPLITS})
    return shards


def write_frozen(
    folder: Path,
    text: str | bytes,
    plan: Plan,
    source: Source,
    card: str = CARD,
) -> Path:
    """A finished version 1 folder, as the D86 job left it."""
    shards = old_shards(text, plan)
    files: dict[str, int] = {}
    for number, tables in enumerate(shards):
        for split, table in tables.items():
            name = f"{split}/shard-{number:05d}.parquet"
            (folder / split).mkdir(parents=True, exist_ok=True)
            pq.write_table(table, folder / name, compression="zstd")
            files[name] = table.num_rows
    manifest = Manifest(
        version=1,
        month=source.month,
        source_bytes=source.size,
        source_sha256=source.sha256,
        zip_sha256="c" * 64,
        commit=COMMIT,
        shards=len(shards),
        games_read=0,
        complete=True,
        first_game=None,
        last_game=None,
        files=files,
        counts={},
    )
    saved = {k: v for k, v in asdict(manifest).items() if k not in TRAIN_FIELDS}
    (folder / "manifest.json").write_text(json.dumps(saved))
    (folder / "data_card.txt").write_text(card)
    return folder


def card_sha256(card: str = CARD) -> str:
    return hashlib.sha256(card.encode()).hexdigest()
