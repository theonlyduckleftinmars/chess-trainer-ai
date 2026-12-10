import contextlib
import sys
import traceback
from collections.abc import Iterator
from pathlib import Path

import chess
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch

from app.judging import bucket
from app.maia_encoding import encode, mirror_move, vocabulary
from ml.batches import (
    BatchSource,
    LabelError,
    RowError,
    encode_rows,
    epoch_order,
    loader_of,
    read_shards,
)
from ml.folder import check_folder
from tests.training_support import LINUX_ONLY, build_data

START = chess.STARTING_FEN
BLACK_TO_MOVE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
BLACK_PROMOTES = "8/8/8/8/8/2k5/p7/4K3 b - - 0 1"


def rows(*positions: tuple[str, str, int, int, str]) -> dict[str, list[object]]:
    names = ["fen", "move", "mover_rating", "opponent_rating", "time_class"]
    return {n: [p[i] for p in positions] for i, n in enumerate(names)}


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_data(tmp_path_factory.mktemp("batches"))


def test_the_labels_planes_and_buckets_come_from_the_apps_own_encoder() -> None:
    batch = encode_rows(
        rows(
            (START, "e2e4", 1520, 2410, "blitz"),
            (BLACK_TO_MOVE, "e7e5", 980, 1130, "rapid"),
        ),
        [0, 1],
    )

    vocab = vocabulary()
    assert batch.labels.tolist() == [
        vocab.index("e2e4"),
        vocab.index(mirror_move("e7e5")),
    ]
    assert batch.elo_self.tolist() == [bucket(1520), bucket(980)]
    assert batch.elo_oppo.tolist() == [bucket(2410), bucket(1130)]
    assert batch.time_class.tolist() == [0, 1]
    assert batch.boards.shape == (2, 18, 8, 8)
    assert batch.boards.dtype == torch.float32
    for n, fen in enumerate([START, BLACK_TO_MOVE]):
        encoded = encode(chess.Board(fen))
        assert np.array_equal(batch.boards[n].numpy(), encoded.planes)
        assert batch.legal[n].nonzero().flatten().tolist() == encoded.legal.tolist()
        assert bool(batch.legal[n, batch.labels[n]])


def test_a_promotion_by_black_is_mirrored_with_its_piece() -> None:
    batch = encode_rows(rows((BLACK_PROMOTES, "a2a1n", 1500, 1500, "blitz")), [0])

    assert batch.labels.tolist() == [vocabulary().index("a7a8n")]


def test_a_move_that_is_not_legal_names_the_row_but_not_the_position() -> None:
    with pytest.raises(LabelError, match="Row 41") as error:
        encode_rows(rows((START, "e2e5", 1500, 1500, "blitz")), [41])

    assert "e2e5" not in str(error.value) and "rnbqkbnr" not in str(error.value)


@pytest.mark.parametrize("move", ["zz", "e", "", "e2", "e2e"])
def test_a_malformed_move_is_a_label_error_for_either_side(move: str) -> None:
    for fen in (START, BLACK_TO_MOVE):
        with pytest.raises(LabelError, match="Row 5") as error:
            encode_rows(rows((fen, move, 1500, 1500, "blitz")), [5])

        assert error.value.__cause__ is None


def test_a_position_that_cannot_be_read_names_the_row_and_never_shows_the_text() -> (
    None
):
    stored = "hunter2/8/8 w"

    with pytest.raises(RowError, match="Row 7") as error:
        encode_rows(rows((stored, "e2e4", 1500, 1500, "blitz")), [7])

    assert "hunter2" not in "".join(traceback.format_exception(error.value))


def test_a_move_outside_the_vocabulary_is_refused() -> None:
    with pytest.raises(LabelError, match="Row 3"):
        encode_rows(rows((START, "zz", 1500, 1500, "blitz")), [3])


def test_an_unknown_time_class_names_the_row_and_never_shows_the_text() -> None:
    stored = "hunter2"

    with pytest.raises(RowError, match="Row 9: the time class") as error:
        encode_rows(rows((START, "e2e4", 1500, 1500, stored)), [9])

    assert error.value.__cause__ is None
    assert "hunter2" not in "".join(traceback.format_exception(error.value))


@pytest.mark.parametrize("fen", [START, BLACK_TO_MOVE])
def test_a_missing_move_is_a_label_error_for_either_side(fen: str) -> None:
    with pytest.raises(LabelError, match="Row 4") as error:
        encode_rows(rows((fen, None, 1500, 1500, "blitz")), [4])  # type: ignore[arg-type]

    assert error.value.__cause__ is None


@pytest.mark.parametrize("column", ["mover_rating", "opponent_rating"])
def test_a_missing_rating_names_the_row(column: str) -> None:
    data = rows(
        (START, "e2e4", 1500, 1500, "blitz"), (START, "d2d4", 1500, 1500, "blitz")
    )
    data[column][1] = None

    with pytest.raises(RowError, match="Row 12: the rating") as error:
        encode_rows(data, [11, 12])

    assert error.value.__cause__ is None


def test_the_shards_are_read_in_order_with_only_the_columns_training_needs(
    data_dir: Path,
) -> None:
    files = check_folder(data_dir).train

    table = read_shards(files)

    assert len(files) > 1
    expected = [row["fen"] for f in files for row in pq.read_table(f).to_pylist()]
    assert table.column("fen").to_pylist() == expected
    assert set(table.column_names) == {
        "fen",
        "move",
        "mover_rating",
        "opponent_rating",
        "time_class",
    }


def test_the_table_is_one_chunk_per_column_with_text_that_has_no_size_limit(
    data_dir: Path,
) -> None:
    files = check_folder(data_dir).train
    assert len(files) > 1

    table = read_shards(files)

    assert table.column("fen").type == pa.large_string()
    assert [table.column(n).num_chunks for n in table.column_names] == [1] * 5


@contextlib.contextmanager
def counted() -> Iterator[pa.ProxyMemoryPool]:
    before = pa.default_memory_pool()
    pool = pa.proxy_memory_pool(before)
    pa.set_memory_pool(pool)
    try:
        yield pool
    finally:
        pa.set_memory_pool(before)


def test_a_lookup_allocates_the_batch_and_never_a_copy_of_the_table(
    tmp_path: Path,
) -> None:
    files = []
    for n in range(3):
        files.append(tmp_path / f"shard-{n}.parquet")
        pq.write_table(
            pa.table(
                {
                    "fen": [START] * 70_000,
                    "move": ["e2e4"] * 70_000,
                    "mover_rating": pa.array([1500] * 70_000, pa.int16()),
                    "opponent_rating": pa.array([1500] * 70_000, pa.int16()),
                    "time_class": ["blitz"] * 70_000,
                }
            ),
            files[-1],
            row_group_size=10_000,
        )
    table = read_shards(files)
    order = epoch_order(table.num_rows, seed=1, epoch=0)
    source = BatchSource(table, order, 64, drop_last=True)

    with counted() as pool:
        for n in (0, 1, 2):
            source[n]

    assert table.column("fen").nbytes > 10_000_000
    assert pool.max_memory() < 100_000


def test_every_row_the_pipeline_wrote_has_a_label_inside_its_legal_mask(
    data_dir: Path,
) -> None:
    folder = check_folder(data_dir)
    for files in (folder.train, folder.validation):
        table = read_shards(files)
        source = BatchSource(table, np.arange(table.num_rows), 50, drop_last=False)

        total = 0
        for n in range(len(source)):
            batch = source[n]
            assert batch.legal.gather(1, batch.labels[:, None]).all()
            total += len(batch.labels)
        assert total == table.num_rows > 0


def test_the_order_is_a_permutation_that_depends_on_the_seed_and_epoch_only() -> None:
    first = epoch_order(1000, seed=5, epoch=0)

    assert sorted(first.tolist()) == list(range(1000))
    assert np.array_equal(first, epoch_order(1000, seed=5, epoch=0))
    assert not np.array_equal(first, epoch_order(1000, seed=5, epoch=1))
    assert not np.array_equal(first, epoch_order(1000, seed=6, epoch=0))


def test_dropping_the_last_batch_keeps_whole_batches_only() -> None:
    table = pa.table({"fen": []})
    order = np.arange(10)

    assert len(BatchSource(table, order, 4, drop_last=True)) == 2
    assert len(BatchSource(table, order, 4, drop_last=False)) == 3
    assert len(BatchSource(table, order, 5, drop_last=True)) == 2


def test_a_loader_started_part_way_gives_the_rest_of_the_same_batches(
    data_dir: Path,
) -> None:
    table = read_shards(check_folder(data_dir).train)
    source = BatchSource(table, epoch_order(table.num_rows, 1, 0), 32, drop_last=True)

    whole = list(loader_of(source, start=0, workers=0, pin=False))
    rest = list(loader_of(source, start=5, workers=0, pin=False))

    assert len(whole) == len(source) > 6
    assert len(rest) == len(whole) - 5
    for left, right in zip(whole[5:], rest, strict=True):
        assert all(torch.equal(a, b) for a, b in zip(left, right, strict=True))


@LINUX_ONLY
def test_two_loader_workers_give_the_same_batches_as_none(data_dir: Path) -> None:
    table = read_shards(check_folder(data_dir).train)
    source = BatchSource(table, epoch_order(table.num_rows, 1, 0), 32, drop_last=True)

    alone = list(loader_of(source, start=3, workers=0, pin=False))
    shared = list(loader_of(source, start=3, workers=2, pin=False))

    assert len(shared) == len(alone) > 5
    for left, right in zip(alone, shared, strict=True):
        assert all(torch.equal(a, b) for a, b in zip(left, right, strict=True))


@pytest.mark.parametrize(
    ("platform", "workers", "expected"),
    [
        ("linux", 2, "fork"),
        ("linux", 0, None),
        ("darwin", 2, None),
        ("win32", 2, None),
    ],
)
def test_workers_are_forked_on_linux_so_they_share_the_table(
    monkeypatch: pytest.MonkeyPatch, platform: str, workers: int, expected: str | None
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    source = BatchSource(pa.table({"fen": []}), np.arange(4), 2, drop_last=True)

    context = loader_of(source, 0, workers, pin=False).multiprocessing_context

    assert (context and context.get_start_method()) == expected
