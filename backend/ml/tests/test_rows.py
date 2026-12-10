import hashlib

import pytest

from app.history_encoding import HISTORY_MOVES
from ml.positions import Position
from ml.rows import SCHEMA, Row, band, game_hash, history_fields, split_of, table_of
from ml.sampler import Sampler
from ml.settings import CLOCK_BANDS, FIRST_HALF_MOVE, HALF_MOVE_BANDS, Plan


def test_the_parquet_schema_has_exactly_the_fields_the_design_lists() -> None:
    assert [(f.name, str(f.type)) for f in SCHEMA] == [
        ("fen", "string"),
        ("move", "string"),
        ("mover_rating", "int16"),
        ("opponent_rating", "int16"),
        ("clock", "float"),
        ("time_class", "string"),
        ("half_move", "int16"),
        ("game_hash", "string"),
        ("history", "string"),
        ("history_captures", "uint8"),
    ]
    assert Row._fields == tuple(SCHEMA.names)


def test_the_split_is_the_sha256_of_the_game_id_modulo_22() -> None:
    assert split_of("abcdefgh") == "train"
    assert split_of("sample01") == "train"
    ids = [f"g{n:07d}" for n in range(2200)]
    names = {0: "validation", 1: "test"}
    numbers = [int.from_bytes(hashlib.sha256(n.encode()).digest(), "big") for n in ids]
    expected = [names.get(number % 22, "train") for number in numbers]
    splits = [split_of(n) for n in ids]

    assert splits == expected
    assert set(splits) == {"train", "validation", "test"}
    assert 70 <= splits.count("validation") <= 140
    assert 1900 < splits.count("train") < 2060


def test_the_game_key_is_a_short_hash_that_holds_no_id() -> None:
    key = game_hash("abcdefgh")

    assert key == hashlib.sha256(b"abcdefgh").hexdigest()[:16]
    assert "abcdefgh" not in key


def test_a_table_has_the_schema_even_with_no_rows() -> None:
    row = Row(
        "8/8/8/8/8/8/8/K6k w - - 0 1",
        "a1a2",
        1500,
        1400,
        61.5,
        "blitz",
        11,
        "x",
        " ".join(["a1a2"] * 8),
        5,
    )

    assert table_of([]).schema == SCHEMA
    assert table_of([]).num_rows == 0
    assert table_of([row, row]).to_pylist()[0] == row._asdict()


def test_the_history_is_the_last_eight_moves_oldest_first_with_a_capture_bit() -> None:
    played = [(f"m{n}", n % 3 == 0) for n in range(12)]

    history, captures = history_fields(played)

    assert history == " ".join(f"m{n}" for n in range(4, 12))
    assert captures == sum(1 << bit for bit, n in enumerate(range(4, 12)) if n % 3 == 0)
    assert history_fields([("a", True)] * 8) == (" ".join("a" * 8), 255)
    assert history_fields([("a", False)] * 8) == (" ".join("a" * 8), 0)


@pytest.mark.parametrize("length", [0, 1, 7])
def test_fewer_than_eight_earlier_moves_is_an_error_and_is_never_padded(
    length: int,
) -> None:
    with pytest.raises(ValueError, match=f"{length} earlier moves, not 8"):
        history_fields([("e2e4", False)] * length)


def test_the_first_position_of_a_game_always_has_eight_moves_behind_it() -> None:
    assert FIRST_HALF_MOVE - 1 >= HISTORY_MOVES == 8


def test_bands_cover_every_value_from_the_first_to_the_open_end() -> None:
    assert band(11, HALF_MOVE_BANDS) == "11-20"
    assert band(21, HALF_MOVE_BANDS) == "21-30"
    assert band(600, HALF_MOVE_BANDS) == "61+"
    assert band(30, CLOCK_BANDS) == "30-59 s"
    assert band(59.9, CLOCK_BANDS) == "30-59 s"
    assert band(60, CLOCK_BANDS) == "60-119 s"
    assert band(3601.5, CLOCK_BANDS) == "600+ s"


def positions(count: int) -> list[Position]:
    return [Position("fen", "e2e4", n, 100.0, "h", 0) for n in range(count)]


def test_a_cell_takes_game_sides_in_order_until_it_has_the_chunk_cap() -> None:
    sampler = Sampler(5, 100, {})

    assert len(sampler.take("blitz/3", positions(3))) == 3
    assert len(sampler.take("blitz/3", positions(4))) == 2
    assert sampler.take("blitz/3", positions(4)) == []
    assert len(sampler.take("blitz/4", positions(9))) == 5
    assert sampler.room("blitz/3") == 0


def test_a_new_chunk_empties_the_cells_but_not_the_totals() -> None:
    sampler = Sampler(5, 7, {"rapid/1": 1})

    sampler.take("blitz/3", positions(5))
    sampler.new_chunk()

    assert sampler.room("blitz/3") == 2
    assert sampler.room("rapid/1") == 5
    sampler.take("blitz/3", positions(9))
    assert sampler.room("blitz/3") == 0
    sampler.new_chunk()
    assert sampler.room("blitz/3") == 0


def test_the_totals_a_run_starts_with_count_against_the_target() -> None:
    sampler = Sampler(5, 10, {"blitz/3": 8})

    assert sampler.room("blitz/3") == 2


def test_a_shard_must_hold_a_whole_number_of_chunks_so_restarts_line_up() -> None:
    assert Plan().shard_games // Plan().chunk_games == 100
    with pytest.raises(ValueError, match="whole number of chunks"):
        Plan(shard_games=25, chunk_games=10)
    with pytest.raises(ValueError, match="whole number of chunks"):
        Plan(chunk_cap=0)
    with pytest.raises(ValueError, match="whole number of chunks"):
        Plan(train_cell_target=0)


def test_the_train_rule_may_not_allow_less_than_the_frozen_rule() -> None:
    with pytest.raises(ValueError, match="at least what the frozen rule"):
        Plan(chunk_cap=210, train_chunk_cap=209)
    with pytest.raises(ValueError, match="at least what the frozen rule"):
        Plan(cell_target=1000, train_cell_target=999)
    assert Plan().train_chunk_cap == 5 * Plan().chunk_cap
    assert Plan().train_cell_target == 5 * Plan().cell_target


def test_a_cell_that_reached_the_chunk_cap_is_full_until_the_next_chunk() -> None:
    sampler = Sampler(5, 100, {})

    sampler.take("blitz/3", positions(5))
    sampler.take("blitz/4", positions(4))
    sampler.take("rapid/1", positions(9))

    assert sorted(sampler.full_cells()) == ["blitz/3", "rapid/1"]
    sampler.new_chunk()
    assert sampler.full_cells() == []
