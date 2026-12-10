import hashlib
from dataclasses import replace

from ml.card import render
from ml.lichess import SOURCE
from ml.manifest import Manifest
from ml.settings import Plan


def empty_manifest() -> Manifest:
    return Manifest(
        version=2,
        month=SOURCE.month,
        source_bytes=SOURCE.size,
        source_sha256=SOURCE.sha256,
        zip_sha256="a" * 64,
        commit="b" * 40,
        shards=0,
        games_read=0,
        complete=False,
        first_game=None,
        last_game=None,
        files={},
        counts={},
        train_chunk_cap=1050,
        frozen_card_sha256="e" * 64,
        frozen_commit="f" * 40,
        frozen_rows={"train": 300, "validation": 20, "test": 10},
        frozen_digests={},
    )


def test_the_card_prints_the_numbers_of_the_plan_that_ran() -> None:
    card = render(empty_manifest(), SOURCE, Plan())

    assert "in every 20,000 games read" in card
    assert "until a cell has 210 positions" in card
    assert "at most 1,000,000 per cell" in card
    assert "Train rule: the same, at 1,050 positions per chunk" in card
    assert "at most 5,000,000 per cell" in card
    assert "reached 1,050" in card
    assert "one per 2,000,000 games read" in card


def test_a_smaller_plan_changes_every_one_of_those_numbers() -> None:
    card = render(empty_manifest(), SOURCE, Plan(60, 20, 4, 1000, 20, 5000))

    assert "in every 20 games read" in card
    assert "until a cell has 4 positions" in card
    assert "at most 1,000 per cell" in card
    assert "Train rule: the same, at 20 positions per chunk" in card
    assert "at most 5,000 per cell" in card
    assert "reached 20" in card
    assert "one per 60 games read" in card
    for old in (
        "every 20,000 games",
        "has 210 positions",
        "1,000,000",
        "5,000,000",
        "1,050",
        "one per 2,000,000",
    ):
        assert old not in card


def test_the_card_lists_a_game_with_no_moves_among_the_refusals() -> None:
    card = render(empty_manifest(), SOURCE, Plan())

    assert "Games refused (no moves, not standard chess" in card


def test_the_card_lists_the_ten_fields_and_says_what_the_history_ones_hold() -> None:
    card = render(empty_manifest(), SOURCE, Plan())

    assert (
        "Fields: fen (string), move (string), mover_rating (int16), "
        "opponent_rating (int16), clock (float32), time_class (string), "
        "half_move (int16), game_hash (string), history (string), "
        "history_captures (uint8)"
    ) in card
    assert "8 half-moves before the position in UCI, oldest first" in card
    assert "bit i of history_captures is set when the i-th of them captured" in card
    assert "Every row has 8 because positions start at half-move 11" in card
    assert "(bit 0 is the oldest)" in card


def seen_manifest() -> Manifest:
    rows = {
        f"{split}|blitz|3|{band}": n
        for split, band, n in [
            ("train", "11-20", 60),
            ("train", "21-30", 40),
            ("validation", "11-20", 8),
            ("validation", "21-30", 2),
            ("test", "11-20", 5),
            ("test", "21-30", 5),
        ]
    }
    return replace(
        empty_manifest(),
        complete=True,
        shards=2,
        games_read=50,
        counts={
            "rows": rows,
            "full_chunks": {"blitz/3": 2},
            "split_games": {"train": 9, "validation": 2, "test": 1},
            "history": {"moves": 800, "captures": 100},
            "bytes": {"train": 700, "validation": 70, "test": 60},
        },
        frozen_digests={
            "validation/shard-00000": "1" * 64,
            "validation/shard-00001": "2" * 64,
            "test/shard-00000": "3" * 64,
            "test/shard-00001": "4" * 64,
        },
    )


def test_the_card_says_what_it_was_frozen_from() -> None:
    card = render(seen_manifest(), SOURCE, Plan(60, 20, 4, 1000, 20, 5000))

    assert "D86 data card SHA-256: " + "e" * 64 in card
    assert "D86 code zip commit: " + "f" * 40 in card
    assert "D86 positions: train 300, validation 20, test 10" in card


def test_the_card_reports_the_checks_the_games_and_the_hash_of_each_split() -> None:
    card = render(seen_manifest(), SOURCE, Plan(60, 20, 4, 1000, 20, 5000))

    chained = hashlib.sha256(("1" * 64 + "2" * 64).encode()).hexdigest()
    assert "equal D86 row for row, on its 8 fields: yes" in card
    assert (
        f"validation: 10 rows in 2 shards, SHA-256 of the shards' hashes {chained}"
        in card
    )
    assert "Train rows whose game is in validation or test: 0" in card
    assert "Validation rows whose game is in test: 0" in card
    assert "Distinct games: train 9, validation 2, test 1" in card


def test_the_card_shows_train_rows_and_how_often_each_cell_reached_the_cap() -> None:
    card = render(seen_manifest(), SOURCE, Plan(60, 20, 4, 1000, 20, 5000))

    line = next(n for n in card.splitlines() if n.strip().startswith("1500-1599"))
    assert line.split()[1:3] == ["0", "0.0%"]
    blitz_3 = next(n for n in card.splitlines() if n.strip().startswith("1300-1399"))
    assert blitz_3.split()[1:3] == ["100", "66.7%"]


def test_the_card_gives_the_half_move_bands_by_split_with_their_shares() -> None:
    card = render(seen_manifest(), SOURCE, Plan(60, 20, 4, 1000, 20, 5000))

    band = next(n for n in card.splitlines() if n.strip().startswith("11-20"))
    assert band.split()[1:] == ["60", "(60.0%)", "8", "(80.0%)", "5", "(50.0%)"]


def test_the_card_counts_history_captures_and_the_bytes_of_each_split() -> None:
    card = render(seen_manifest(), SOURCE, Plan(60, 20, 4, 1000, 20, 5000))

    assert "Rows with fewer than 8 earlier moves: 0" in card
    assert "Share of history moves that capture: 12.5%" in card
    assert "train 2 shards 700 bytes, validation 2 shards 70 bytes" in card


def test_a_failed_check_makes_the_card_partial_and_confirms_nothing() -> None:
    card = render(
        seen_manifest(),
        SOURCE,
        Plan(60, 20, 4, 1000, 20, 5000),
        "The test shard 1 differs",
    )

    assert "Status: PARTIAL. A check failed" in card
    assert "The test shard 1 differs" in card
    assert "equal D86 row for row, on its 8 fields: not confirmed" in card
    assert "Train rows whose game is in validation or test: not confirmed" in card
    assert "Status: COMPLETE" not in card
