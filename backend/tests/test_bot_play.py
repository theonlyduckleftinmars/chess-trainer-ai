import json
import os

import chess
import numpy as np
import pytest
from numpy.typing import NDArray

from app import bot_play, bot_rules
from app.bot_play import BOOK_HALF_MOVES, choose, pick, play
from app.bot_rules import replay
from app.human_moves import ModelName
from app.maia import open_model
from app.maia_encoding import VOCABULARY_SIZE, encode, vocabulary
from app.maia_files import NAMES, model_path
from app.openings import Book, parse_line, tag_game
from tests.test_imports import fresh

INDEX = {move: n for n, move in enumerate(vocabulary())}
FAR_BELOW = -1e4
RUY = "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5"
RUY_MOVES = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5".split()
RUY_BOOK = Book([parse_line("C60", "Ruy Lopez", RUY)])


class Infer:
    """A stand-in for the model: every legal move equally likely, or the given chance
    for the favored moves in the view of the side to move."""

    def __init__(self, favored: dict[str, float] | None = None) -> None:
        self.favored = favored
        self.calls: list[tuple[tuple[int, ...], int, int]] = []

    def __call__(
        self,
        boards: NDArray[np.float32],
        self_buckets: NDArray[np.int64],
        oppo_buckets: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        self.calls.append((boards.shape, int(self_buckets[0]), int(oppo_buckets[0])))
        row = np.zeros(VOCABULARY_SIZE, dtype=np.float32)
        if self.favored is not None:
            row[:] = FAR_BELOW
            for move, chance in self.favored.items():
                row[INDEX[move]] = np.log(chance)
        return np.tile(row, (boards.shape[0], 1))


def chosen(favored: dict[str, float], seeds: range) -> set[str]:
    encoded = encode(chess.Board())
    logits = Infer(favored)(encoded.planes[None], np.array([0]), np.array([0]))[0]
    return {pick(encoded, logits, np.random.default_rng(seed)) for seed in seeds}


def test_a_move_the_model_finds_unlikely_is_never_picked() -> None:
    favored = {"e2e4": 0.50, "d2d4": 0.46, "g1f3": 0.04}

    found = chosen(favored, range(200))

    assert found == {"e2e4", "d2d4"}


def test_the_likeliest_moves_are_all_picked_in_proportion_over_many_games() -> None:
    encoded = encode(chess.Board())
    logits = Infer({"e2e4": 0.5, "d2d4": 0.5})(
        encoded.planes[None], np.array([0]), np.array([0])
    )[0]
    rng = np.random.default_rng(7)

    picks = [pick(encoded, logits, rng) for _ in range(400)]

    assert abs(picks.count("e2e4") - 200) < 50
    assert set(picks) == {"e2e4", "d2d4"}


def test_a_move_that_holds_ninety_five_percent_alone_is_always_picked() -> None:
    assert chosen({"e2e4": 0.96, "d2d4": 0.04}, range(100)) == {"e2e4"}


def test_for_black_the_pick_is_a_move_on_the_real_board() -> None:
    board = chess.Board()
    board.push_uci("e2e4")
    encoded = encode(board)
    logits = Infer({"e2e4": 0.99, "d2d4": 0.01})(
        encoded.planes[None], np.array([0]), np.array([0])
    )[0]

    assert pick(encoded, logits, np.random.default_rng(1)) == "e7e5"


def test_a_move_that_holds_ninety_five_percent_of_the_weight_is_always_chosen() -> None:
    ranked = [("e2e4", 39), ("a2a3", 1)]

    assert {choose(ranked, np.random.default_rng(seed)) for seed in range(100)} == {
        "e2e4"
    }


def test_the_walk_follows_the_book_and_the_model_plays_the_rest() -> None:
    infer = Infer()

    moves = play(infer, 3, 6, seed=4, book=RUY_BOOK)

    assert moves[:BOOK_HALF_MOVES] == RUY_MOVES[:BOOK_HALF_MOVES]
    assert len(infer.calls) == len(moves) - BOOK_HALF_MOVES
    assert infer.calls[0][1:] == (3, 6)


def test_a_walk_of_an_odd_length_asks_for_black_against_white(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bot_play, "BOOK_HALF_MOVES", 9)
    infer = Infer()

    moves = play(infer, 3, 6, seed=4, book=RUY_BOOK)

    assert moves[:9] == RUY_MOVES[:9]
    assert len(infer.calls) == len(moves) - 9
    assert infer.calls[0][1:] == (6, 3)


def test_the_cap_ends_the_game_inside_the_walk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bot_rules, "BOT_GAME_HALF_MOVES", 6)
    infer = Infer()

    moves = play(infer, 3, 6, seed=4, book=RUY_BOOK)

    assert moves == RUY_MOVES[:6]
    assert infer.calls == []
    assert replay(moves) == ("draw", "move_cap")


def test_the_same_seed_gives_the_same_game_and_another_seed_a_different_one() -> None:
    first = play(Infer(), 3, 6, seed=11)
    again = play(Infer(), 3, 6, seed=11)
    other = play(Infer(), 3, 6, seed=12)

    assert first == again
    assert first != other


@pytest.mark.parametrize("seed", range(6))
def test_every_move_of_every_game_is_legal_and_the_game_ends(seed: int) -> None:
    moves = play(Infer(), 2, 8, seed)

    ended = replay(moves)
    assert ended.ending in {
        "checkmate",
        "stalemate",
        "repetition",
        "fifty_moves",
        "insufficient_material",
        "move_cap",
    }
    assert len(moves) <= bot_rules.BOT_GAME_HALF_MOVES


def test_each_side_asks_for_its_own_group_against_the_others() -> None:
    infer = Infer()

    moves = play(infer, 2, 8, seed=5, book=Book([]))

    assert len(infer.calls) == len(moves)
    for number, (shape, own, other) in enumerate(infer.calls):
        assert shape == (1, 18, 8, 8)
        assert (own, other) == ((2, 8) if number % 2 == 0 else (8, 2))


def test_the_game_stops_at_the_cap_as_a_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bot_rules, "BOT_GAME_HALF_MOVES", 6)
    script = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d4"]
    monkeypatch.setattr(bot_play, "pick", lambda *_: script.pop(0))
    infer = Infer()

    moves = play(infer, 1, 1, seed=3, book=Book([]))

    assert moves == ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6"]
    assert len(infer.calls) == 6
    assert replay(moves) == ("draw", "move_cap")


def test_the_model_is_never_asked_after_the_game_has_ended() -> None:
    infer = Infer()

    moves = play(infer, 5, 5, seed=2, book=Book([]))

    board = chess.Board()
    for uci in moves[:-1]:
        board.push_uci(uci)
    assert bot_rules.finished(board) is None
    assert len(infer.calls) == len(moves)


def test_two_bots_that_shuffle_a_knight_play_on_to_the_fifth_repetition() -> None:
    shuffling = Infer({"g1f3": 0.5, "f3g1": 0.5})

    moves = play(shuffling, 3, 3, seed=1, book=Book([]))

    assert len(moves) == 16
    assert moves[:4] == ["g1f3", "g8f6", "f3g1", "f6g8"]
    assert replay(moves) == ("draw", "repetition")


@pytest.mark.skipif(
    not all(model_path(name).is_file() for name in NAMES),
    reason="the exported models are not in this checkout",
)
@pytest.mark.parametrize("name", NAMES)
def test_a_real_model_plays_a_legal_game_that_ends_and_the_same_seed_repeats_it(
    name: ModelName,
) -> None:
    infer = open_model(model_path(name))

    first = play(infer, 4, 7, seed=0)
    again = play(infer, 4, 7, seed=0)

    assert first == again
    assert replay(first) is not None
    assert 4 <= len(first) <= bot_rules.BOT_GAME_HALF_MOVES


def test_with_the_real_book_the_model_first_plays_half_move_11(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bot_rules, "BOT_GAME_HALF_MOVES", BOOK_HALF_MOVES + 2)
    for seed in range(50):
        infer = Infer()

        moves = play(infer, 3, 6, seed)

        tag = tag_game(" ".join(moves[:BOOK_HALF_MOVES]), "white")
        assert tag.book_exit_ply is None
        assert len(moves) == BOOK_HALF_MOVES + 2
        assert [call[1:] for call in infer.calls] == [(3, 6), (6, 3)]


def test_the_first_ten_half_moves_do_not_depend_on_the_hash_order() -> None:
    code = """
import json
from app import bot_rules
from app.bot_play import play

bot_rules.BOT_GAME_HALF_MOVES = 10
print(json.dumps([play(None, 3, 6, seed) for seed in range(20)]))
"""

    walks = [
        fresh(code, {**os.environ, "PYTHONHASHSEED": hash_seed})
        for hash_seed in ("1", "2")
    ]

    assert walks[0] == walks[1]
    assert {len(walk) for walk in walks[0]} == {10}
    assert len({json.dumps(walk) for walk in walks[0]}) > 1


@pytest.mark.skipif(
    not all(model_path(name).is_file() for name in NAMES),
    reason="the exported models are not in this checkout",
)
def test_a_real_model_plays_on_from_a_book_opening_and_the_game_replays() -> None:
    infer = open_model(model_path("blitz"))

    games = [play(infer, 4, 7, seed) for seed in range(10)]

    for moves in games:
        exit_ply = tag_game(" ".join(moves), "white").book_exit_ply
        assert exit_ply is None or exit_ply > BOOK_HALF_MOVES
        assert replay(moves) is not None
    assert play(infer, 4, 7, 0) == games[0]
