import chess
import numpy as np
import pytest
from numpy.typing import NDArray

from app import bot_play, bot_rules
from app.bot_play import pick, play
from app.bot_rules import replay
from app.human_moves import ModelName
from app.maia import open_model
from app.maia_encoding import VOCABULARY_SIZE, encode, vocabulary
from app.maia_files import NAMES, model_path

INDEX = {move: n for n, move in enumerate(vocabulary())}
FAR_BELOW = -1e4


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

    moves = play(infer, 2, 8, seed=5)

    assert len(infer.calls) == len(moves)
    for number, (shape, own, other) in enumerate(infer.calls):
        assert shape == (1, 18, 8, 8)
        assert (own, other) == ((2, 8) if number % 2 == 0 else (8, 2))


def test_the_game_stops_at_the_cap_as_a_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bot_rules, "BOT_GAME_HALF_MOVES", 6)
    script = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d4"]
    monkeypatch.setattr(bot_play, "pick", lambda *_: script.pop(0))
    infer = Infer()

    moves = play(infer, 1, 1, seed=3)

    assert moves == ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6"]
    assert len(infer.calls) == 6
    assert replay(moves) == ("draw", "move_cap")


def test_the_model_is_never_asked_after_the_game_has_ended() -> None:
    infer = Infer()

    moves = play(infer, 5, 5, seed=2)

    board = chess.Board()
    for uci in moves[:-1]:
        board.push_uci(uci)
    assert bot_rules.finished(board) is None
    assert len(infer.calls) == len(moves)


def test_two_bots_that_shuffle_a_knight_play_on_to_the_fifth_repetition() -> None:
    shuffling = Infer({"g1f3": 0.5, "f3g1": 0.5})

    moves = play(shuffling, 3, 3, seed=1)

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
