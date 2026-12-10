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
    )


def test_the_card_prints_the_numbers_of_the_plan_that_ran() -> None:
    card = render(empty_manifest(), SOURCE, Plan())

    assert "in every 20,000 games read" in card
    assert "until a cell has 210 positions" in card
    assert "at most 1,000,000 positions per cell" in card
    assert "target 1,000,000 each" in card
    assert "one per 2,000,000 games read" in card


def test_a_smaller_plan_changes_every_one_of_those_numbers() -> None:
    card = render(empty_manifest(), SOURCE, Plan(60, 20, 4, 1000))

    assert "in every 20 games read" in card
    assert "until a cell has 4 positions" in card
    assert "at most 1,000 positions per cell" in card
    assert "target 1,000 each" in card
    assert "one per 60 games read" in card
    for old in (
        "every 20,000 games",
        "has 210 positions",
        "1,000,000",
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
