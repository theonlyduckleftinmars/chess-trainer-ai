from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice

import pyarrow as pa

from app.history_encoding import HISTORY_MOVES
from app.judging import bucket
from ml.pgn import RawGame, Screened, played_at, read_tags, screen
from ml.positions import Position, extract
from ml.rows import Row, band, cell_key, game_hash, split_of, table_of
from ml.sampler import Sampler
from ml.settings import CLOCK_BANDS, HALF_MOVE_BANDS, SPLITS, Plan

Counts = dict[str, dict[str, int]]


@dataclass(frozen=True)
class Shard:
    tables: dict[str, pa.Table]
    counts: Counts
    games: int
    first_game: str | None
    last_game: str | None


class Tally:
    def __init__(self) -> None:
        self._counts: defaultdict[str, Counter[str]] = defaultdict(Counter)

    def add(self, name: str, key: str, count: int = 1) -> None:
        if count:
            self._counts[name][key] += count

    def counts(self) -> Counts:
        return {name: dict(counter) for name, counter in self._counts.items()}


def _sample_game(
    raw: RawGame,
    found: Screened,
    frozen: Sampler,
    train: Sampler,
    rows: dict[str, list[Row]],
    tally: Tally,
) -> None:
    white_cell = cell_key(found.time_class, bucket(found.white_rating))
    black_cell = cell_key(found.time_class, bucket(found.black_rating))
    if all(
        sampler.room(cell) == 0
        for sampler in (frozen, train)
        for cell in (white_cell, black_cell)
    ):
        tally.add("games", "full")
        return
    sides = extract(raw)
    if sides is None:
        tally.add("games", "refused")
        return
    tally.add("games", "parsed")
    split, key = split_of(found.game_id), game_hash(found.game_id)
    ratings = (found.white_rating, found.black_rating)
    for side, mover, opponent in zip(sides, ratings, ratings[::-1], strict=True):
        cell = cell_key(found.time_class, bucket(mover))
        frozen_taken, train_taken = frozen.take(cell, side), train.take(cell, side)
        tally.add("frozen_taken", cell, len(frozen_taken))
        tally.add("train_taken", cell, len(train_taken))
        for position in train_taken if split == "train" else frozen_taken:
            rows[split].append(_row(position, found.time_class, mover, opponent, key))
            _tally_row(tally, split, found.time_class, mover, opponent, position)


def _row(
    position: Position, time_class: str, mover: int, opponent: int, key: str
) -> Row:
    return Row(
        position.fen,
        position.move,
        mover,
        opponent,
        position.clock,
        time_class,
        position.half_move,
        key,
        position.history,
        position.history_captures,
    )


def _tally_row(
    tally: Tally,
    split: str,
    time_class: str,
    mover: int,
    opponent: int,
    position: Position,
) -> None:
    group = bucket(mover)
    half_band = band(position.half_move, HALF_MOVE_BANDS)
    tally.add("rows", f"{split}|{time_class}|{group}|{half_band}")
    tally.add("pairs", f"{group}/{bucket(opponent)}")
    tally.add("hundreds", str(mover // 100 * 100))
    tally.add("clocks", band(position.clock, CLOCK_BANDS))
    earlier = len(position.history.split())
    if earlier != HISTORY_MOVES:
        tally.add("history", "short")
    tally.add("history", "moves", earlier)
    tally.add("history", "captures", position.history_captures.bit_count())


def _close_chunk(train: Sampler, tally: Tally) -> None:
    for cell in train.full_cells():
        tally.add("full_chunks", cell)


def read_shard(
    games: Iterator[RawGame], start: int, plan: Plan, totals: Counts
) -> Shard:
    """Reads up to `plan.shard_games` games. `start` is how many games came before, so
    the chunks line up the same way however often the job was stopped. `totals` holds
    the positions each rule has taken so far in each cell, written or not. The frozen
    rule (D86's) writes validation and test rows, the train rule writes train rows, and
    both count the game-sides of every split.
    """
    frozen = Sampler(plan.chunk_cap, plan.cell_target, totals.get("frozen_taken", {}))
    train = Sampler(
        plan.train_chunk_cap, plan.train_cell_target, totals.get("train_taken", {})
    )
    tally = Tally()
    rows: dict[str, list[Row]] = {split: [] for split in SPLITS}
    first: str | None = None
    last: str | None = None
    count = 0
    for raw in islice(games, plan.shard_games):
        if (start + count) % plan.chunk_games == 0:
            _close_chunk(train, tally)
            frozen.new_chunk()
            train.new_chunk()
        count += 1
        tags = read_tags(raw.headers)
        stamp = played_at(tags)
        if stamp is not None:
            first = stamp if first is None else min(first, stamp)
            last = stamp if last is None else max(last, stamp)
        found = screen(tags)
        if isinstance(found, str):
            tally.add("dropped", found)
        else:
            _sample_game(raw, found, frozen, train, rows, tally)
    _close_chunk(train, tally)
    for split, split_rows in rows.items():
        tally.add("split_games", split, len({row.game_hash for row in split_rows}))
    tables = {split: table_of(rows[split]) for split in SPLITS}
    return Shard(tables, tally.counts(), count, first, last)
