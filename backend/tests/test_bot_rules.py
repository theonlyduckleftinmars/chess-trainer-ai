import chess
import pytest

from app import bot_rules
from app.bot_rules import Ending, Finished, finished, replay

FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]
SCHOLARS_MATE = ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"]
STALEMATE = (
    "e2e3 a7a5 d1h5 a8a6 h5a5 h7h5 h2h4 a6h6 a5c7 f7f6 c7d7 e8f7 d7b7 d8d3 b7b8 d3h7 "
    "b8c8 f7g6 c8e6"
).split(" ")
SHUFFLE = ["g1f3", "g8f6", "f3g1", "f6g8"]
START_SQUARE_KNIGHT_SHUFFLE = ["b1c3", "b8c6", "c3b1"]


def board_after(moves: list[str]) -> chess.Board:
    board = chess.Board()
    for uci in moves:
        board.push_uci(uci)
    return board


@pytest.mark.parametrize(
    ("moves", "expected"),
    [
        (FOOLS_MATE, Finished("black", "checkmate")),
        (SCHOLARS_MATE, Finished("white", "checkmate")),
        (STALEMATE, Finished("draw", "stalemate")),
        (["e2e4", "e7e5"], None),
    ],
)
def test_checkmate_and_stalemate_are_told_apart_and_a_game_in_play_is_not_over(
    moves: list[str], expected: Finished | None
) -> None:
    assert finished(board_after(moves)) == expected


@pytest.mark.parametrize(
    ("fen", "ending"),
    [
        ("8/8/8/8/8/8/8/K6k w - - 0 1", "insufficient_material"),
        ("8/8/8/4k3/8/8/8/R3K3 w - - 150 100", "fifty_moves"),
    ],
)
def test_a_draw_by_material_or_by_seventy_five_moves_since_a_capture_or_pawn_move(
    fen: str, ending: Ending
) -> None:
    assert finished(chess.Board(fen)) == Finished("draw", ending)


def test_fifty_moves_without_a_capture_or_pawn_move_do_not_end_the_game() -> None:
    assert finished(chess.Board("8/8/8/4k3/8/8/8/R3K3 w - - 100 80")) is None
    assert finished(chess.Board("8/8/8/4k3/8/8/8/R3K3 w - - 149 100")) is None


def test_a_repetition_that_can_only_be_claimed_does_not_end_the_game() -> None:
    claimable = [*SHUFFLE, *START_SQUARE_KNIGHT_SHUFFLE]

    assert finished(board_after(SHUFFLE)) is None
    assert finished(board_after(claimable)) is None


@pytest.mark.parametrize("times", [2, 3])
def test_a_position_that_has_occurred_three_or_four_times_does_not_end_the_game(
    times: int,
) -> None:
    board = board_after(SHUFFLE * times)

    assert board.is_repetition(3)
    assert finished(board) is None


def test_five_occurrences_of_a_position_are_a_repetition() -> None:
    board = board_after(SHUFFLE * 4)

    assert finished(board) == Finished("draw", "repetition")


def test_a_game_that_reaches_the_move_cap_without_ending_is_a_draw_by_the_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bot_rules, "BOT_GAME_HALF_MOVES", 4)
    moves = ["e2e4", "e7e5", "g1f3", "b8c6"]

    assert finished(board_after(moves[:3])) is None
    assert finished(board_after(moves)) == Finished("draw", "move_cap")


def test_the_cap_is_three_hundred_half_moves() -> None:
    assert bot_rules.BOT_GAME_HALF_MOVES == 300


def test_a_checkmate_on_the_last_half_move_is_still_a_checkmate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bot_rules, "BOT_GAME_HALF_MOVES", 4)

    assert finished(board_after(FOOLS_MATE)) == Finished("black", "checkmate")


@pytest.mark.parametrize("moves", [FOOLS_MATE, SCHOLARS_MATE, STALEMATE])
def test_replaying_a_finished_game_gives_its_ending(moves: list[str]) -> None:
    assert replay(moves) == finished(board_after(moves))


def test_a_game_that_passes_through_a_threefold_goes_on_to_its_fivefold() -> None:
    assert replay(SHUFFLE * 4) == Finished("draw", "repetition")


@pytest.mark.parametrize(
    ("moves", "reason"),
    [
        (["e2e5"], "not legal"),
        (["e7e5"], "not legal"),
        (["0000"], "not legal"),
        (["e2e4", "e2e4"], "not legal"),
        ([*FOOLS_MATE, "a2a3"], "after the end"),
        ([*SHUFFLE * 4, "e2e4"], "after the end"),
        (SHUFFLE * 2, "not ended"),
        (["e2e4", "e7e5"], "not ended"),
        ([], "not ended"),
    ],
)
def test_a_game_that_is_illegal_goes_on_after_its_end_or_never_ends_is_refused(
    moves: list[str], reason: str
) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        replay(moves)


def test_a_promotion_without_its_piece_is_not_a_move() -> None:
    board = chess.Board("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    moves = ["a7a8"]

    assert not board.is_legal(chess.Move.from_uci(moves[0]))
    with pytest.raises(ValueError):  # noqa: PT011
        replay(moves)
