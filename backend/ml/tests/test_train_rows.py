import hashlib
import io
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.judging import bucket
from ml.data import Code, _fresh, _write_shard, run
from ml.folder import DataError, check_folder
from ml.frozen import FIELDS, open_frozen
from ml.manifest import ManifestError, load
from ml.pgn import GameReader
from ml.rows import cell_key, split_of
from ml.settings import Plan
from ml.shard import read_shard
from tests.data_support import PLAN, TEXT, drive_of, job, rows_of
from tests.frozen_support import card_sha256, old_shards, write_frozen
from tests.pipeline_support import many_games, sample_games, served

IDS = {hashlib.sha256(f"g{n:07d}".encode()).hexdigest()[:16]: n for n in range(230)}
BIG = replace(PLAN, chunk_cap=PLAN.train_chunk_cap, cell_target=PLAN.train_cell_target)


def tables_of(directory: Path, split: str) -> list[pa.Table]:
    files = sorted((directory / "drive" / split).glob("shard-*.parquet"))
    return [pq.read_table(f) for f in files]


def keys_of(tables: list[pa.Table]) -> set[tuple[object, ...]]:
    return {
        tuple(row.values())
        for table in tables
        for row in table.select(FIELDS).to_pylist()
    }


def cells_of(tables: list[pa.Table]) -> Counter[str]:
    return Counter(
        cell_key(row["time_class"], bucket(row["mover_rating"]))
        for table in tables
        for row in table.to_pylist()
    )


def test_validation_and_test_equal_the_d86_rows_shard_by_shard(tmp_path: Path) -> None:
    job(tmp_path)

    old = old_shards(TEXT, PLAN)
    for split in ("validation", "test"):
        new = tables_of(tmp_path / "run", split)
        assert len(new) == len(old) == 4
        assert sum(t.num_rows for t in new) > 0
        for number, table in enumerate(new):
            assert table.select(FIELDS).equals(old[number][split])


def test_train_is_the_same_rule_at_the_larger_cap_over_train_games_only(
    tmp_path: Path,
) -> None:
    job(tmp_path)

    reference = old_shards(TEXT, BIG)
    new = tables_of(tmp_path / "run", "train")
    assert len(new) == len(reference)
    for number, table in enumerate(new):
        assert table.select(FIELDS).equals(reference[number]["train"])


def test_every_d86_train_row_is_in_the_new_train_split_and_there_are_more(
    tmp_path: Path,
) -> None:
    job(tmp_path)

    old = keys_of([shard["train"] for shard in old_shards(TEXT, PLAN)])
    new = keys_of(tables_of(tmp_path / "run", "train"))
    assert old < new
    assert len(new) > 2 * len(old)


def test_a_row_lies_in_the_split_its_game_hashes_to_and_no_game_is_in_two(
    tmp_path: Path,
) -> None:
    job(tmp_path)

    games: dict[str, set[object]] = {}
    for split, rows in rows_of(tmp_path / "run").items():
        assert rows
        games[split] = {row["game_hash"] for row in rows}
        for row in rows:
            assert split_of(f"g{IDS[str(row['game_hash'])]:07d}") == split
    assert not games["train"] & games["validation"]
    assert not games["train"] & games["test"]
    assert not games["validation"] & games["test"]


def test_the_manifest_keeps_what_each_rule_took_whether_or_not_it_was_written(
    tmp_path: Path,
) -> None:
    done = job(tmp_path)

    every_split = [t for shard in old_shards(TEXT, PLAN) for t in shard.values()]
    assert done.counts["frozen_taken"] == dict(cells_of(every_split))
    every_split = [t for shard in old_shards(TEXT, BIG) for t in shard.values()]
    assert done.counts["train_taken"] == dict(cells_of(every_split))
    written: Counter[str] = Counter()
    for split in ("validation", "test"):
        written += cells_of(tables_of(tmp_path / "run", split))
    assert sum(written.values()) < sum(done.counts["frozen_taken"].values())


def test_a_cell_counts_as_full_in_each_chunk_where_the_train_rule_reached_its_cap(
    tmp_path: Path,
) -> None:
    done = job(tmp_path)

    taken: Counter[tuple[int, str]] = Counter()
    for shard in old_shards(TEXT, BIG):
        for table in shard.values():
            for row in table.to_pylist():
                cell = cell_key(row["time_class"], bucket(row["mover_rating"]))
                taken[(IDS[row["game_hash"]] // PLAN.chunk_games, cell)] += 1
    full = Counter(cell for (_, cell), n in taken.items() if n == PLAN.train_chunk_cap)
    assert full
    assert done.counts["full_chunks"] == dict(full)


def test_a_game_is_parsed_while_only_the_train_rule_has_room_without_changing_d86(
    tmp_path: Path,
) -> None:
    done = job(
        tmp_path, text=sample_games()[0] * 10, plan=Plan(10, 10, 3, 1000, 100, 5000)
    )

    assert done.counts["games"]["parsed"] > 1


def test_a_game_neither_rule_has_room_for_is_not_parsed(tmp_path: Path) -> None:
    done = job(tmp_path, plan=Plan(60, 20, 1, 3, 1, 3))

    assert done.counts["games"]["full"] > 0


def test_straight_and_interrupted_runs_agree_when_each_rules_cell_total_binds(
    tmp_path: Path,
) -> None:
    plan = Plan(60, 20, 4, cell_target=6, train_chunk_cap=20, train_cell_target=30)
    straight = job(tmp_path, "straight", plan=plan)
    job(tmp_path, "stopped", max_shards=1, plan=plan)
    job(tmp_path, "stopped", max_shards=2, plan=plan)
    last = job(tmp_path, "stopped", plan=plan)

    assert max(straight.counts["frozen_taken"].values()) == 6
    assert max(straight.counts["train_taken"].values()) == 30
    written = sum(
        len(rows)
        for split, rows in rows_of(tmp_path / "straight").items()
        if split != "train"
    )
    assert written < sum(straight.counts["frozen_taken"].values())
    assert last == straight
    assert rows_of(tmp_path / "stopped") == rows_of(tmp_path / "straight")


def test_a_dry_run_checks_its_shard_against_d86_and_says_so_on_the_card(
    tmp_path: Path,
) -> None:
    done = job(tmp_path, max_shards=1)

    assert not done.complete
    assert done.frozen_digests is not None
    assert sorted(done.frozen_digests) == [
        "test/shard-00000",
        "validation/shard-00000",
    ]
    card = (drive_of(tmp_path) / "data_card.txt").read_text()
    assert "Status: PARTIAL" in card
    assert "equal D86 row for row, on its 8 fields: yes" in card
    assert "Train rows whose game is in validation or test: 0" in card


def frozen_with_changed_shard(
    tmp_path: Path, split: str, after: int = 0
) -> tuple[int, pa.Table]:
    """D86's folder with the first row of the first `split` shard from `after` on
    dropped: the shard's number, and the table as it was.
    """
    old = old_shards(TEXT, PLAN)
    number = next(n for n, s in enumerate(old) if n >= after and s[split].num_rows)
    _, source = served(TEXT)
    frozen = write_frozen(tmp_path / "run" / "frozen", TEXT, PLAN, source)
    path = frozen / split / f"shard-{number:05d}.parquet"
    pq.write_table(old[number][split].slice(1), path)
    return number, old[number][split]


def test_a_dry_run_stops_in_its_first_shard_when_d86_has_other_rows(
    tmp_path: Path,
) -> None:
    _, original = frozen_with_changed_shard(tmp_path, "test")
    removed = original.to_pylist()[0]

    with pytest.raises(DataError, match="test shard 0 differs from D86's") as e:
        job(tmp_path, max_shards=1)

    drive = drive_of(tmp_path)
    assert not list(drive.rglob("*.parquet")) and not (drive / "manifest.json").exists()
    assert not (drive / "run.lock").exists()
    card = (drive / "data_card.txt").read_text()
    assert "Status: PARTIAL. A check failed" in card
    assert "The test shard 0 differs from D86's" in card
    for secret in (removed["fen"], removed["game_hash"]):
        assert secret not in str(e.value) and secret not in card


def test_a_shard_the_manifest_lists_is_a_shard_that_passed_and_a_fix_resumes(
    tmp_path: Path,
) -> None:
    straight = job(tmp_path, "straight")
    number, original = frozen_with_changed_shard(tmp_path, "test", after=1)
    path = tmp_path / "run" / "frozen" / "test" / f"shard-{number:05d}.parquet"

    with pytest.raises(DataError, match=f"test shard {number} differs"):
        job(tmp_path)

    drive = drive_of(tmp_path)
    saved = load(drive)
    assert saved is not None and saved.shards == number and not saved.complete
    assert not (drive / "test" / f"shard-{number:05d}.parquet").exists()
    with pytest.raises(DataError, match="PARTIAL"):
        check_folder(drive)
    pq.write_table(original, path)
    resumed = job(tmp_path)

    assert resumed.complete
    assert rows_of(tmp_path / "run") == rows_of(tmp_path / "straight")
    assert resumed.counts == straight.counts


def test_a_frozen_folder_with_more_shards_leaves_the_folder_partial(
    tmp_path: Path,
) -> None:
    _, source = served(many_games(240))
    write_frozen(tmp_path / "run" / "frozen", many_games(300), PLAN, source)

    with pytest.raises(DataError, match="holds 5 shards and this one 4"):
        job(tmp_path, text=many_games(240))

    card = (drive_of(tmp_path) / "data_card.txt").read_text()
    assert "Status: PARTIAL. A check failed" in card
    with pytest.raises(DataError, match="PARTIAL"):
        check_folder(drive_of(tmp_path))


def test_a_frozen_folder_with_fewer_shards_stops_at_the_first_missing_one(
    tmp_path: Path,
) -> None:
    _, source = served(many_games(240))
    write_frozen(tmp_path / "run" / "frozen", many_games(180), PLAN, source)

    with pytest.raises(DataError, match="no shard 3"):
        job(tmp_path, text=many_games(240))


def test_a_frozen_shard_that_cannot_be_read_stops_the_job(tmp_path: Path) -> None:
    _, source = served(TEXT)
    frozen = write_frozen(tmp_path / "run" / "frozen", TEXT, PLAN, source)
    (frozen / "test" / "shard-00001.parquet").write_bytes(b"not parquet")

    with pytest.raises(DataError, match="frozen test shard 1 cannot be read"):
        job(tmp_path)


def test_a_folder_checked_against_one_frozen_folder_is_not_resumed_against_another(
    tmp_path: Path,
) -> None:
    job(tmp_path, max_shards=1)
    opener, source = served(TEXT)
    other = write_frozen(
        tmp_path / "other", TEXT, PLAN, source, card="Another\nStatus: COMPLETE\n"
    )

    with pytest.raises(ManifestError, match="another frozen folder"):
        run(
            PLAN,
            source,
            opener,
            drive_of(tmp_path),
            tmp_path / "run" / "disk",
            Code("a" * 64, "b" * 40),
            other,
        )


def test_a_shard_written_straight_into_the_work_folder_is_kept(tmp_path: Path) -> None:
    _, source = served(TEXT)
    frozen = open_frozen(write_frozen(tmp_path / "frozen", TEXT, PLAN, source), source)
    shard = read_shard(GameReader(io.BytesIO(TEXT.encode())).games(), 0, PLAN, {})
    folder = tmp_path / "both"

    done = _write_shard(
        _fresh(source, Code("a" * 64, "b" * 40), PLAN, frozen),
        shard,
        frozen,
        folder,
        folder,
    )

    assert len(done.files) == 3
    for name, rows in done.files.items():
        assert pq.ParquetFile(folder / name).metadata.num_rows == rows
    assert done.counts["bytes"] == {
        split: (folder / f"{split}/shard-00000.parquet").stat().st_size
        for split in ("train", "validation", "test")
    }


def test_the_card_hash_of_the_frozen_folder_is_the_one_the_manifest_records(
    tmp_path: Path,
) -> None:
    done = job(tmp_path)

    assert done.frozen_card_sha256 == card_sha256()
    assert done.train_chunk_cap == PLAN.train_chunk_cap
