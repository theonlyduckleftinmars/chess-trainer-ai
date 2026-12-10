import json
from pathlib import Path
from typing import Any

import chess
import numpy as np
import pytest

from app import maia_encoding
from app.judging import bucket
from app.maia_encoding import (
    VOCABULARY_SHA256,
    VOCABULARY_SIZE,
    encode,
    mirror_move,
    top_moves,
    vocabulary,
)

REFERENCE: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "maia2_reference.json").read_text()
)
POSITIONS: list[dict[str, Any]] = REFERENCE["positions"]
INDEX = {move: i for i, move in enumerate(vocabulary())}


def ids(positions: list[dict[str, Any]]) -> list[str]:
    return [f"{n}-{p['fen'].split()[1]}" for n, p in enumerate(positions)]


def test_the_fixture_is_the_size_the_design_asks_for() -> None:
    assert 55 <= len(POSITIONS) <= 70
    assert (
        Path(__file__).parent / "fixtures" / "maia2_reference.json"
    ).stat().st_size < (100 * 1024)
    colors = {chess.Board(p["fen"]).turn for p in POSITIONS}
    assert colors == {chess.WHITE, chess.BLACK}


def test_the_move_list_is_the_one_maia_was_trained_on_in_the_same_order() -> None:
    moves = vocabulary()

    assert len(moves) == VOCABULARY_SIZE == REFERENCE["vocabulary"]["size"] == 1880
    assert len(set(moves)) == len(moves)
    assert VOCABULARY_SHA256 == REFERENCE["vocabulary"]["sha256"]
    assert VOCABULARY_SHA256 == (
        "35df6667cd1fed1747a4b52b3f76a4662e7241c827d01980e14a88cd60cd4e40"
    )


def test_promotions_come_last_straight_ahead_then_left_then_right_for_each_file() -> (
    None
):
    moves = vocabulary()

    assert moves[1792:1800] == [
        "a7a8q", "a7a8r", "a7a8b", "a7a8n", "a7b8q", "a7b8r", "a7b8b", "a7b8n",
    ]  # fmt: skip
    assert moves[1800:1812] == [
        "b7b8q", "b7b8r", "b7b8b", "b7b8n", "b7a8q", "b7a8r",
        "b7a8b", "b7a8n", "b7c8q", "b7c8r", "b7c8b", "b7c8n",
    ]  # fmt: skip
    assert moves[-1] == "h7g8n"


def test_a_move_list_that_differs_is_refused_when_it_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vocabulary.cache_clear()
    monkeypatch.setattr(maia_encoding, "VOCABULARY_SHA256", "0" * 64)
    try:
        with pytest.raises(maia_encoding.VocabularyMismatch):
            vocabulary()
    finally:
        monkeypatch.undo()
        vocabulary.cache_clear()

    assert len(vocabulary()) == VOCABULARY_SIZE


def test_the_rating_groups_are_the_ones_maia_picks_for_every_rating() -> None:
    assert [bucket(rating) for rating in range(100, 3501)] == REFERENCE["buckets"]


@pytest.mark.parametrize("position", POSITIONS, ids=ids(POSITIONS))
def test_the_ratings_of_every_fixture_position_fall_in_maias_groups(
    position: dict[str, Any],
) -> None:
    assert bucket(position["self_rating"]) == position["self_bucket"]
    assert bucket(position["oppo_rating"]) == position["oppo_bucket"]


def test_the_fixture_has_every_group_on_both_sides_of_every_edge() -> None:
    for key in ("self_rating", "oppo_rating"):
        ratings = {p[key] for p in POSITIONS}
        edges = [1099, 1100, 1199, 1200, 1899, 1900, 1999, 2000]
        assert set(edges) <= ratings
        assert {bucket(r) for r in ratings} == set(range(11))


@pytest.mark.parametrize("position", POSITIONS, ids=ids(POSITIONS))
def test_the_planes_are_bit_for_bit_the_ones_maia_builds(
    position: dict[str, Any],
) -> None:
    encoded = encode(chess.Board(position["fen"]))

    assert encoded.planes.shape == (18, 8, 8)
    assert encoded.planes.dtype == np.float32
    packed = np.packbits(encoded.planes.reshape(-1).astype(np.uint8)).tobytes().hex()
    assert packed == position["planes"]


@pytest.mark.parametrize("position", POSITIONS, ids=ids(POSITIONS))
def test_the_legal_move_mask_is_the_one_maia_builds(position: dict[str, Any]) -> None:
    encoded = encode(chess.Board(position["fen"]))

    assert encoded.legal.tolist() == position["legal"]


def test_a_position_of_a_game_is_the_same_as_one_set_up_from_its_fen() -> None:
    played = chess.Board()
    for move in "e2e4 c7c5 g1f3 d7d5 e4d5 g8f6 f1b5".split():
        played.push_uci(move)
    fen_only = chess.Board(played.fen())

    first, second = encode(played), encode(fen_only)

    assert np.array_equal(first.planes, second.planes)
    assert np.array_equal(first.legal, second.legal)


def en_passant_plane(board: chess.Board) -> np.ndarray[Any, Any]:
    plane: np.ndarray[Any, Any] = encode(board).planes[17]
    return plane


def test_the_en_passant_plane_is_set_only_when_the_capture_is_legal() -> None:
    capturable = chess.Board()
    uncapturable = chess.Board()
    for move in "e2e4 a7a6 e4e5 d7d5".split():
        capturable.push_uci(move)
    for move in "e2e4 a7a6 e4e5 h7h6".split():
        uncapturable.push_uci(move)

    assert capturable.ep_square is not None
    assert uncapturable.ep_square is None
    assert en_passant_plane(capturable).sum() == 1
    assert en_passant_plane(capturable)[5, 3] == 1
    double_push = chess.Board()
    double_push.push_uci("e2e4")
    assert double_push.ep_square == chess.E3
    assert en_passant_plane(double_push).sum() == 0


def test_a_pinned_pawn_leaves_no_legal_capture_and_so_no_plane() -> None:
    board = chess.Board("8/8/8/KPp4r/8/8/8/4k3 w - c6 0 1")

    assert board.ep_square == chess.C6
    assert not board.has_legal_en_passant()
    assert en_passant_plane(board).sum() == 0


def test_black_to_move_is_seen_mirrored_so_the_mover_always_looks_like_white() -> None:
    board = chess.Board()
    board.push_uci("e2e4")

    encoded = encode(board)

    assert encoded.planes[12].min() == 1
    assert encoded.planes[0, 1].sum() == 8
    assert encoded.planes[6, 6].sum() == 7
    assert encoded.planes[6, 4, 4] == 1
    assert encoded.legal.tolist() == sorted(
        INDEX[move.uci()] for move in board.mirror().legal_moves
    )


@pytest.mark.parametrize(
    ("move", "mirrored"),
    [("e2e4", "e7e5"), ("g1f3", "g8f6"), ("a7a8q", "a2a1q"), ("h2h1n", "h7h8n")],
)
def test_a_move_is_mirrored_by_flipping_its_ranks_and_keeping_the_piece(
    move: str, mirrored: str
) -> None:
    assert mirror_move(move) == mirrored
    assert mirror_move(mirrored) == move


def logits_favoring(*favored: str) -> np.ndarray[Any, Any]:
    logits = np.full(VOCABULARY_SIZE, -5.0, dtype=np.float32)
    for rank, move in enumerate(favored):
        logits[INDEX[move]] = 10.0 - 2.0 * rank
    return logits


def test_the_top_moves_are_legal_ranked_and_given_as_the_player_would_write_them() -> (
    None
):
    board = chess.Board()
    found = top_moves(encode(board), logits_favoring("e2e4", "d2d4", "g1f3", "b1c3"), 3)

    assert [move for move, _ in found] == ["e2e4", "d2d4", "g1f3"]
    assert [round(p, 3) for _, p in found] == [0.865, 0.117, 0.016]
    assert found[0][1] > found[1][1] > found[2][1]


def test_for_black_the_models_answer_is_turned_back_to_the_real_board() -> None:
    board = chess.Board()
    board.push_uci("e2e4")

    found = top_moves(encode(board), logits_favoring("e2e4", "d2d4", "g1f3"), 3)

    assert [move for move, _ in found] == ["e7e5", "d7d5", "g8f6"]
    assert all(chess.Move.from_uci(move) in board.legal_moves for move, _ in found)


def test_a_move_that_is_not_legal_never_wins_whatever_the_model_says() -> None:
    board = chess.Board()
    logits = logits_favoring("e2e5", "a1a8", "e2e4")

    found = top_moves(encode(board), logits, 3)

    assert "e2e5" not in [move for move, _ in found]
    assert "a1a8" not in [move for move, _ in found]
    assert found[0][0] == "e2e4"


def test_the_probabilities_of_all_legal_moves_add_up_to_one() -> None:
    board = chess.Board()
    encoded = encode(board)

    everything = top_moves(encoded, np.zeros(VOCABULARY_SIZE, np.float32), 100)

    assert len(everything) == 20
    assert sum(p for _, p in everything) == pytest.approx(1.0)
    assert [p for _, p in everything] == pytest.approx([0.05] * 20)


def test_fewer_legal_moves_than_asked_gives_fewer_answers() -> None:
    board = chess.Board("7k/8/8/8/8/q7/8/K7 w - - 0 1")

    found = top_moves(encode(board), np.zeros(VOCABULARY_SIZE, np.float32), 3)

    assert [move for move, _ in found] == ["a1b1"]
    assert found[0][1] == pytest.approx(1.0)


def test_a_position_with_no_legal_move_is_refused() -> None:
    board = chess.Board("7k/8/8/8/8/8/6q1/K6q w - - 0 1")
    assert board.is_checkmate()

    with pytest.raises(ValueError, match="legal"):
        top_moves(encode(board), np.zeros(VOCABULARY_SIZE, np.float32), 3)


def test_large_logits_do_not_overflow() -> None:
    board = chess.Board()
    logits = np.full(VOCABULARY_SIZE, 1e4, dtype=np.float32)

    found = top_moves(encode(board), logits, 3)

    assert all(np.isfinite(p) for _, p in found)
