import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ml.data import Code, run
from ml.folder import DataError
from ml.frozen import Frozen, _disjoint, open_frozen
from ml.lichess import Source
from tests.data_support import PLAN, TEXT
from tests.frozen_support import COMMIT, card_sha256, old_shards, write_frozen
from tests.pipeline_support import served

OLD = old_shards(TEXT, PLAN)
BOTH = next(
    n for n, s in enumerate(OLD) if s["validation"].num_rows and s["test"].num_rows
)


@pytest.fixture
def source() -> Source:
    return served(TEXT)[1]


@pytest.fixture
def frozen(tmp_path: Path, source: Source) -> Frozen:
    return open_frozen(write_frozen(tmp_path / "frozen", TEXT, PLAN, source), source)


def test_the_frozen_folder_gives_its_card_hash_commit_shards_and_row_counts(
    frozen: Frozen,
) -> None:
    assert frozen.card_sha256 == card_sha256()
    assert frozen.commit == COMMIT
    assert frozen.shards == 4
    assert frozen.rows == {
        split: sum(s[split].num_rows for s in OLD)
        for split in ("train", "validation", "test")
    }


def edit(folder: Path, change: Callable[[dict[str, Any]], object]) -> None:
    path = folder / "manifest.json"
    saved = json.loads(path.read_text())
    change(saved)
    path.write_text(json.dumps(saved))


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (
            lambda f, s: (f / "data_card.txt").write_text("Status: PARTIAL.\n"),
            "PARTIAL",
        ),
        (lambda f, s: edit(f, lambda m: m.update(complete=False)), "PARTIAL"),
        (lambda f, s: (f / "manifest.json").unlink(), "no manifest"),
        (lambda f, s: (f / "data_card.txt").unlink(), "no data card"),
        (lambda f, s: (f / "manifest.json").write_text("{not json"), "cannot be read"),
        (lambda f, s: edit(f, lambda m: m.update(month="2026-10")), "another month"),
        (lambda f, s: edit(f, lambda m: m.update(source_bytes=s.size + 1)), "another"),
        (lambda f, s: edit(f, lambda m: m.update(source_sha256="0" * 64)), "another"),
    ],
)
def test_a_frozen_folder_that_is_not_the_finished_job_over_the_same_file_is_refused(
    tmp_path: Path,
    source: Source,
    damage: Callable[[Path, Source], object],
    message: str,
) -> None:
    folder = write_frozen(tmp_path / "frozen", TEXT, PLAN, source)
    damage(folder, source)
    opener, _ = served(TEXT)

    with pytest.raises(DataError, match=f"frozen folder.*{message}"):
        run(
            PLAN,
            source,
            opener,
            tmp_path / "drive",
            tmp_path / "disk",
            Code("a" * 64, "b" * 40),
            folder,
        )
    assert not (tmp_path / "drive").exists()


def test_a_frozen_folder_made_from_another_source_file_is_refused(
    tmp_path: Path, source: Source
) -> None:
    folder = write_frozen(tmp_path / "frozen", TEXT, PLAN, source)

    for other in (
        replace(source, month="2026-12"),
        replace(source, size=source.size + 1),
        replace(source, sha256="f" * 64),
    ):
        with pytest.raises(DataError, match="another month or file"):
            open_frozen(folder, other)


def tables(number: int) -> dict[str, pa.Table]:
    return dict(OLD[number])


def test_shards_equal_to_d86s_pass_and_give_a_hash_of_each(frozen: Frozen) -> None:
    digests = frozen.check(BOTH, tables(BOTH))

    assert sorted(digests) == [
        f"test/shard-{BOTH:05d}",
        f"validation/shard-{BOTH:05d}",
    ]
    assert len(set(digests.values())) == 2
    assert frozen.check(BOTH, tables(BOTH)) == digests
    assert frozen.check(0, tables(0)) != digests


def test_the_hash_ignores_the_two_history_fields_and_changes_with_any_other(
    frozen: Frozen,
) -> None:
    grown = tables(BOTH)
    for split in ("validation", "test"):
        grown[split] = (
            grown[split]
            .append_column("history", pa.array([""] * grown[split].num_rows))
            .append_column(
                "history_captures",
                pa.array([0] * grown[split].num_rows, pa.uint8()),
            )
        )

    assert frozen.check(BOTH, grown) == frozen.check(BOTH, tables(BOTH))


@pytest.mark.parametrize("split", ["validation", "test"])
@pytest.mark.parametrize("change", ["a row less", "another move", "another order"])
def test_a_row_that_differs_from_d86s_fails_the_check_and_names_only_the_shard(
    frozen: Frozen, split: str, change: str
) -> None:
    table = OLD[BOTH][split]
    if change == "a row less":
        table = table.slice(1)
    elif change == "another move":
        moves = table.column("move").to_pylist()
        moves[0] = "a1a2" if moves[0] != "a1a2" else "a1a3"
        table = table.set_column(1, "move", pa.array(moves))
    else:
        table = table.take(list(reversed(range(table.num_rows))))
    changed = {**tables(BOTH), split: table}

    with pytest.raises(DataError) as error:
        frozen.check(BOTH, changed)

    assert str(error.value) == f"The {split} shard {BOTH} differs from D86's"


def test_a_shard_d86_does_not_have_is_refused(frozen: Frozen) -> None:
    with pytest.raises(DataError, match="no shard 4"):
        frozen.check(4, tables(0))


def test_a_frozen_shard_missing_a_field_or_unreadable_is_refused(
    tmp_path: Path, source: Source
) -> None:
    folder = write_frozen(tmp_path / "frozen", TEXT, PLAN, source)
    found = open_frozen(folder, source)
    pq.write_table(
        OLD[0]["validation"].drop_columns(["clock"]),
        folder / "validation" / "shard-00000.parquet",
    )
    (folder / "test" / "shard-00001.parquet").unlink()

    with pytest.raises(DataError, match="frozen validation shard 0 cannot be read"):
        found.check(0, tables(0))
    with pytest.raises(DataError, match="frozen test shard 1 cannot be read"):
        found.check(1, tables(1))


@pytest.mark.parametrize(
    ("moved", "into"), [("validation", "train"), ("test", "train")]
)
def test_a_train_row_whose_game_is_in_validation_or_test_fails_the_check_unnamed(
    frozen: Frozen, moved: str, into: str
) -> None:
    both = tables(BOTH)
    row = both[moved].slice(0, 1)
    both[into] = pa.concat_tables([both[into], row])

    with pytest.raises(DataError) as error:
        frozen.check(BOTH, both)

    assert str(error.value) == f"A game is in both {into} and {moved} in shard {BOTH}"
    assert row.column("game_hash").to_pylist()[0] not in str(error.value)


def test_a_game_in_both_validation_and_test_is_caught_too() -> None:
    both = tables(BOTH)
    both["test"] = pa.concat_tables([both["test"], both["validation"].slice(0, 1)])

    with pytest.raises(DataError, match=f"validation and test in shard {BOTH}"):
        _disjoint(BOTH, both)


def test_the_two_folders_must_hold_the_same_number_of_shards(frozen: Frozen) -> None:
    frozen.check_end(4)
    for shards in (3, 5):
        with pytest.raises(DataError, match=f"holds 4 shards and this one {shards}"):
            frozen.check_end(shards)
