from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import islice

import pyarrow as pa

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

    def add(self, name: str, key: str) -> None:
        self._counts[name][key] += 1

    def counts(self) -> Counts:
        return {name: dict(counter) for name, counter in self._counts.items()}


def _sample_game(
    raw: RawGame,
    found: Screened,
    sampler: Sampler,
    rows: dict[str, list[Row]],
    tally: Tally,
) -> None:
    white_cell = cell_key(found.time_class, bucket(found.white_rating))
    black_cell = cell_key(found.time_class, bucket(found.black_rating))
    if sampler.room(white_cell) == 0 and sampler.room(black_cell) == 0:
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
        for position in sampler.take(cell, side):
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
    tally.add("cells", cell_key(time_class, group))
    tally.add("pairs", f"{group}/{bucket(opponent)}")
    tally.add("hundreds", str(mover // 100 * 100))
    tally.add("clocks", band(position.clock, CLOCK_BANDS))


def read_shard(
    games: Iterator[RawGame], start: int, plan: Plan, totals: Mapping[str, int]
) -> Shard:
    """Reads up to `plan.shard_games` games. `start` is how many games came before, so
    the chunks line up the same way however often the job was stopped.
    """
    sampler, tally = Sampler(plan, totals), Tally()
    rows: dict[str, list[Row]] = {split: [] for split in SPLITS}
    first: str | None = None
    last: str | None = None
    count = 0
    for raw in islice(games, plan.shard_games):
        if (start + count) % plan.chunk_games == 0:
            sampler.new_chunk()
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
            _sample_game(raw, found, sampler, rows, tally)
    tables = {split: table_of(rows[split]) for split in SPLITS}
    return Shard(tables, tally.counts(), count, first, last)
