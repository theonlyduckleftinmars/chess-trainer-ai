from typing import get_args

import chess
import pytest

from app.evals import Position
from app.explain import TEMPLATES, MistakeType, explain

GENERAL = "This move made your position worse."
REPLY = "Your opponent's best reply is"
BACK_RANK = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
BACK_RANK_BLACK = "r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1"
OPEN_BACK_RANK = "3r2k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
OPEN_BACK_RANK_BLACK = "r5k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1"
KNIGHT_JUMPS_IN = "4k3/8/3p4/8/8/5N2/PPPP1PPP/4K3 w - - 0 1"
KNIGHT_JUMPS_IN_DEFENDED = "4k3/8/3p4/8/8/2B2N2/PPPP1PPP/4K3 w - - 0 1"
KNIGHT_JUMPS_IN_TO_EQUAL = "4k3/5n2/8/8/8/2B2N2/PPPP1PPP/4K3 w - - 0 1"
KNIGHT_TAKES_KNIGHT = "4k3/8/3p4/4n3/8/5N2/PPPP1PPP/4K3 w - - 0 1"
BISHOP_HITS_PAWN = "4k3/8/8/8/2b5/8/PPPP1PPP/4K3 w - - 0 1"
PAWN_ABOUT_TO_PROMOTE = "4k3/8/8/8/8/8/3p4/2R3K1 w - - 0 1"
EN_PASSANT = "4k3/8/8/8/3p4/8/4P3/4K3 w - - 0 1"
PAWN_ATTACKS_KNIGHT = "4k3/8/8/4n3/3P4/8/8/4K3 w - - 0 1"
PAWN_ATTACKS_DEFENDED_KNIGHT = "4k3/8/3p4/4n3/3P4/8/8/4K3 w - - 0 1"
KNIGHT_ATTACKS_DEFENDED_KNIGHT = "4k3/8/3p4/4n3/8/5N2/8/4K3 w - - 0 1"
TWO_KNIGHTS_HANG = "4k3/8/8/2n1n3/3P4/8/8/4K3 w - - 0 1"
ROOK_ON_THE_CORNER = "r3k3/1P6/8/8/8/8/8/4K3 w - - 0 1"
KNIGHT_DEFENDED_BY_A_PINNED_PAWN = "4k3/8/8/3p4/2b5/3P2N1/4K3/8 w - - 0 1"
DEFENDER_PINNED = "8/4k3/3p4/2B1n3/3P4/8/8/4K3 w - - 0 1"
KNIGHT_TAKES_PAWN_AND_IS_LOST = "4k3/8/3p4/4p3/8/5N2/PPPP1PPP/4K3 w - - 0 1"
BISHOP_LEFT_TO_BE_TRADED_BESIDE_A_FREE_ONE = "2b1k3/8/8/6q1/8/7B/8/4K3 b - - 0 1"
BISHOP_HITS_DEFENDED_PAWN = "4k3/8/8/8/2b5/8/PPPP1PPP/R3K3 w - - 0 1"
KING_HITS_PAWN = "8/8/8/8/8/8/Pk6/7K w - - 0 1"
PAWN_ATTACKS_PAWN = "4k3/8/8/4p3/3P4/8/8/4K3 w - - 0 1"
PAWN_ATTACKS_DEFENDED_PAWN = "4k3/8/3p4/4p3/3P4/8/8/4K3 w - - 0 1"
PAWN_TAKES_PAWN_AND_IS_TAKEN = "4k3/8/3p4/4p3/3P4/8/8/4K3 w - - 0 1"
EN_PASSANT_AVAILABLE = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1"
FREE_KNIGHT_AND_FREE_PAWN = "4k3/8/8/4n3/2PP4/8/8/4K3 w - - 0 1"
KNIGHT_HANGS_BESIDE_FREE_PAWN = "4k3/8/7p/4p3/3P4/5N2/8/4K3 w - - 0 1"
QUEEN_CAN_MATE_OR_STALEMATE = "7k/8/5K2/6Q1/8/8/8/8 w - - 0 1"
KNIGHT_TAKES_THE_LAST_PAWN = "4k3/8/8/8/8/5N2/3p4/4K3 w - - 0 1"
BLACK_BISHOP_HITS_PAWN = "4k3/pppp1ppp/8/2B5/8/8/8/4K3 b - - 0 1"
BLACK_PAWN_ATTACKS_PAWN = "4k3/8/8/3p4/4P3/8/8/4K3 b - - 0 1"
KINGS_AND_TWO_PAWNS = "4k3/8/8/8/2p5/8/2P5/4K3 w - - 0 1"
OTHER_PIECE_TAKES_PAWN_WHILE_BISHOP_HANGS = "4k3/8/1p6/2P5/B2r4/8/8/4K3 w - - 0 1"


def cp(score: int, best: str) -> Position:
    return Position(cp=score, best=best)


def mate(moves: int, best: str) -> Position:
    return Position(mate=moves, best=best)


def say(
    fen: str,
    played: str,
    before: Position,
    after: Position | None = None,
    history: tuple[str, ...] = (),
) -> str:
    board = chess.Board(fen)
    for earlier in history:
        board.push_uci(earlier)
    after = after or cp(-300, "e8e7")
    return explain(board, chess.Move.from_uci(played), before, after).text


def kind(
    fen: str, played: str, before: Position, after: Position
) -> tuple[str, MistakeType]:
    explained = explain(chess.Board(fen), chess.Move.from_uci(played), before, after)
    return explained.text, explained.type


TYPED_MOVES = [
    pytest.param(
        QUEEN_CAN_MATE_OR_STALEMATE,
        "g5g6",
        mate(1, "g5g7"),
        Position(end="draw"),
        "stalemate",
        id="stalemate",
    ),
    pytest.param(
        BACK_RANK,
        "g1h1",
        mate(1, "a1a8"),
        cp(-300, "e8e7"),
        "missed_mate",
        id="missed_mate",
    ),
    pytest.param(
        OPEN_BACK_RANK,
        "a1a4",
        cp(0, "h2h3"),
        mate(-1, "d8d1"),
        "allowed_mate",
        id="allowed_mate",
    ),
    pytest.param(
        KNIGHT_JUMPS_IN,
        "f3e5",
        cp(0, "h2h3"),
        mate(-1, "d6e5"),
        "left_piece",
        id="left_piece",
    ),
    pytest.param(
        FREE_KNIGHT_AND_FREE_PAWN,
        "e1e2",
        cp(300, "d4e5"),
        cp(0, "e5c4"),
        "missed_piece",
        id="missed_piece",
    ),
    pytest.param(
        BISHOP_HITS_PAWN,
        "h2h3",
        cp(0, "b2b3"),
        cp(-100, "c4a2"),
        "left_pawn",
        id="left_pawn",
    ),
    pytest.param(
        PAWN_ATTACKS_PAWN,
        "e1e2",
        cp(100, "d4e5"),
        cp(0, "e8e7"),
        "missed_pawn",
        id="missed_pawn",
    ),
    pytest.param(
        BACK_RANK, "g1h1", cp(200, "g1f1"), cp(100, "g8f8"), "other", id="other"
    ),
]


@pytest.mark.parametrize(("fen", "played", "before", "after", "wanted"), TYPED_MOVES)
def test_the_type_is_the_template_that_wrote_the_text(
    fen: str, played: str, before: Position, after: Position, wanted: str
) -> None:
    text, found = kind(fen, played, before, after)

    assert found == wanted
    assert text == say(fen, played, before, after)


def test_every_type_has_one_template_and_the_general_message_is_other() -> None:
    kinds = [name for name, _ in TEMPLATES]

    assert len(set(kinds)) == len(kinds)
    assert {*kinds, "other"} == set(get_args(MistakeType))
    assert {param.values[-1] for param in TYPED_MOVES} == set(get_args(MistakeType))


def test_a_forced_mate_in_one_that_was_missed_names_the_mating_move() -> None:
    text = say(BACK_RANK, "g1h1", mate(1, "a1a8"))

    assert text == "You could have given checkmate. Better was Ra8#."


def test_a_missed_mate_works_for_black_too() -> None:
    text = say(BACK_RANK_BLACK, "g8h8", mate(-1, "a8a1"))

    assert text == "You could have given checkmate. Better was Ra1#."


def test_a_longer_forced_mate_that_was_missed_says_how_many_moves() -> None:
    text = say(BACK_RANK, "g1h1", mate(3, "a1a8"))

    assert text == "You had a forced checkmate in 3 moves. Better was Ra8#."


def test_a_claimed_mate_in_one_that_is_not_mate_falls_back_to_the_general_message() -> (
    None
):
    text = say(BACK_RANK, "g1h1", mate(1, "a1a7"))

    assert text == f"{GENERAL} Better was Ra7."


def test_a_claimed_mate_whose_move_is_not_legal_names_nothing() -> None:
    text = say(BACK_RANK, "g1h1", mate(1, "a1a1"))

    assert text == GENERAL


def test_a_mate_against_the_player_is_not_a_missed_mate() -> None:
    text = say(BACK_RANK, "g1h1", mate(-2, "a1a7"), cp(-300, "e8e7"))

    assert text == f"{GENERAL} Better was Ra7."


def test_a_move_that_allows_mate_in_one_says_so_and_names_what_to_play_instead() -> (
    None
):
    after = mate(-1, "d8d1")

    text = say(OPEN_BACK_RANK, "a1a4", cp(0, "h2h3"), after)

    assert text == (
        "This move lets your opponent give checkmate next move. Better was h3."
    )


def test_a_move_that_allows_mate_works_for_black_too() -> None:
    text = say(OPEN_BACK_RANK_BLACK, "a8a5", cp(0, "h7h6"), mate(1, "d1d8"))

    assert text == (
        "This move lets your opponent give checkmate next move. Better was h6."
    )


def test_a_move_that_allows_a_longer_mate_says_how_many_moves() -> None:
    text = say(OPEN_BACK_RANK, "a1a4", cp(0, "h2h3"), mate(-4, "d8d1"))

    assert text == (
        "This move lets your opponent force checkmate in 4 moves. Better was h3."
    )


def test_an_allowed_mate_in_one_that_the_reply_does_not_deliver_is_general() -> None:
    text = say(OPEN_BACK_RANK, "a1a4", cp(0, "h2h3"), mate(-1, "d8d2"))

    assert text == f"{GENERAL} {REPLY} Rd2. Better was h3."


def test_a_mate_the_player_was_already_facing_is_not_allowed_by_the_move() -> None:
    text = say(OPEN_BACK_RANK, "a1a4", mate(-1, "h2h3"), mate(-1, "d8d1"))

    assert text.startswith("This move lets your opponent")


def test_a_piece_left_where_nothing_defends_it_is_to_be_taken_for_free() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "h2h3"), cp(-300, "d6e5"))

    assert text == (
        "This move leaves your knight on e5 to be taken for free. Better was h3."
    )


@pytest.mark.parametrize(
    ("fen", "played", "before", "after", "text"),
    [
        (
            "rnbqkbnr/ppp1pppp/8/8/2pPP3/8/PP3PPP/RNBQKBNR b KQkq - 0 3",
            "g7g6",
            cp(38, "e7e5"),
            cp(134, "f1c4"),
            f"{GENERAL} {REPLY} Bxc4. Better was e5.",
        ),
        (
            "r1bqk1nr/pp1p1pbp/2n1p1p1/2p5/4PP2/2NPBN2/PPP3PP/R2QKB1R b KQkq - 1 6",
            "g8e7",
            cp(0, "d7d5"),
            cp(103, "e3c5"),
            f"{GENERAL} {REPLY} Bxc5. Better was d5.",
        ),
        (
            "r4rk1/pp2Rp2/2p3pb/6Np/bPpP1B2/2P4P/P4PP1/2R3K1 b - - 0 22",
            "a8e8",
            cp(1, "f7f6"),
            cp(192, "e7b7"),
            f"{GENERAL} {REPLY} Rxb7. Better was f6.",
        ),
        (
            "5rk1/2b3p1/4p1qp/4Pp2/2PP2nP/3B1Q2/1r3RPK/R3B3 w - - 3 31",
            "h2h1",
            cp(-9, "h2g1"),
            cp(-161, "g4f2"),
            f"{GENERAL} {REPLY} Nxf2+. Better was Kg1.",
        ),
    ],
    ids=["game-0-move-6", "game-15-move-12", "game-16-move-44", "game-12-move-61"],
)
def test_a_piece_the_better_move_leaves_to_be_taken_as_much_is_not_blamed_on_it(
    fen: str, played: str, before: Position, after: Position, text: str
) -> None:
    assert say(fen, played, before, after) == text


def test_a_better_move_that_takes_the_piece_to_safety_takes_the_capture_away() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "f3h4"), cp(-300, "d6e5"))

    assert text == (
        "This move leaves your knight on e5 to be taken for free. Better was Nh4."
    )


def test_a_better_move_that_takes_the_piece_where_it_hangs_too_does_not() -> None:
    fen = "4k3/8/3p3p/8/8/5N2/PPPP1PPP/4K3 w - - 0 1"

    text = say(fen, "f3e5", cp(0, "f3g5"), cp(-300, "d6e5"))

    assert text == f"{GENERAL} {REPLY} dxe5. Better was Ng5."


def test_a_better_move_by_another_piece_that_leaves_the_piece_home_and_safe_holds() -> (
    None
):
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "d2d4"), cp(-300, "d6e5"))

    assert text == (
        "This move leaves your knight on e5 to be taken for free. Better was d4."
    )


def test_a_better_move_that_gives_check_leaves_the_capture_unplayable() -> None:
    fen = "4k3/8/8/8/2b5/8/P7/4K2R w - - 0 1"

    text = say(fen, "e1d1", cp(0, "h1h8"), cp(-100, "c4a2"))

    assert text == (
        "This move leaves your pawn on a2 to be taken for free. Better was Rh8+."
    )


def test_a_better_move_that_does_nothing_about_the_capture_does_not_hold() -> None:
    text = say(BISHOP_HITS_PAWN, "h2h3", cp(0, "d2d4"), cp(-100, "c4a2"))

    assert text == f"{GENERAL} {REPLY} Bxa2. Better was d4."


def test_a_new_queen_taken_after_a_capturing_promotion_is_not_blamed_on_the_move() -> (
    None
):
    fen = "r2r2k1/4P1pp/8/8/8/8/5PPP/6K1 w - - 0 1"

    text = say(fen, "e7d8q", cp(900, "e7e8q"), cp(350, "a8d8"))

    assert text == f"{GENERAL} {REPLY} Rxd8. Better was e8=Q+."


def test_a_piece_left_to_be_taken_beside_a_promotion_is_still_named() -> None:
    fen = "4k3/P7/8/8/3p4/2N5/8/4K3 w - - 0 1"

    text = say(fen, "a7a8n", cp(0, "c3d5"), cp(-300, "d4c3"))

    assert text == (
        "This move leaves your knight on c3 to be taken for free. Better was Nd5."
    )


def test_a_defended_piece_that_a_cheaper_piece_can_take_is_still_lost_value() -> None:
    text = say(KNIGHT_JUMPS_IN_DEFENDED, "f3e5", cp(0, "h2h3"), cp(-200, "d6e5"))

    assert text == (
        "This move leaves your knight on e5 to be taken by a pawn. Better was h3."
    )


def test_a_defended_piece_taken_by_an_equal_piece_is_only_a_trade() -> None:
    text = say(KNIGHT_JUMPS_IN_TO_EQUAL, "f3e5", cp(0, "h2h3"), cp(-30, "f7e5"))

    assert text == f"{GENERAL} {REPLY} Nxe5. Better was h3."


def test_a_piece_whose_only_defender_is_pinned_is_free() -> None:
    board = chess.Board(KNIGHT_DEFENDED_BY_A_PINNED_PAWN)
    assert board.is_pinned(chess.WHITE, chess.D3)

    text = say(
        KNIGHT_DEFENDED_BY_A_PINNED_PAWN, "g3e4", cp(0, "e2f2"), cp(-300, "d5e4")
    )

    assert text == (
        "This move leaves your knight on e4 to be taken for free. Better was Kf2."
    )


def test_a_piece_left_to_be_taken_works_for_black_too() -> None:
    text = say(
        "4k3/pppp1ppp/5n2/8/8/3P4/8/4K3 b - - 0 1",
        "f6e4",
        cp(0, "h7h6"),
        cp(300, "d3e4"),
    )

    assert text == (
        "This move leaves your knight on e4 to be taken for free. Better was h6."
    )


def test_an_en_passant_capture_counts_as_taking_a_pawn_when_a_piece_is_then_lost() -> (
    None
):
    text = say(
        "4k3/8/7b/3pP3/5N2/8/8/4K3 w - d6 0 1", "e5d6", cp(0, "f4e6"), cp(-250, "h6f4")
    )

    assert text == (
        "This move leaves your knight on f4 to be taken for free. Better was Ne6."
    )


def test_capturing_a_piece_and_losing_the_capturer_for_nothing_extra_is_a_trade() -> (
    None
):
    text = say(KNIGHT_TAKES_KNIGHT, "f3e5", cp(0, "h2h3"), cp(-300, "d6e5"))

    assert text == f"{GENERAL} {REPLY} dxe5. Better was h3."


def test_a_pawn_that_nothing_can_retake_is_left_to_be_taken_for_free() -> None:
    text = say(BISHOP_HITS_PAWN, "h2h3", cp(0, "b2b3"), cp(-100, "c4a2"))

    assert text == (
        "This move leaves your pawn on a2 to be taken for free. Better was b3."
    )


def test_a_pawn_that_can_be_retaken_is_not_described() -> None:
    text = say(BISHOP_HITS_DEFENDED_PAWN, "h2h3", cp(0, "b2b3"), cp(-100, "c4a2"))

    assert text == f"{GENERAL} {REPLY} Bxa2. Better was b3."


def test_a_pawn_taken_by_a_king_is_left_for_free() -> None:
    text = say(KING_HITS_PAWN, "h1h2", cp(0, "a2a4"), cp(-100, "b2a2"))

    assert text == (
        "This move leaves your pawn on a2 to be taken for free. Better was a4."
    )


def test_a_free_pawn_that_was_there_to_win_and_was_missed_is_named() -> None:
    text = say(PAWN_ATTACKS_PAWN, "e1e2", cp(100, "d4e5"), cp(0, "e8e7"))

    assert text == "You missed a chance to win a free pawn on e5. Better was dxe5."


def test_a_pawn_that_could_have_been_retaken_is_not_a_missed_win() -> None:
    text = say(PAWN_ATTACKS_DEFENDED_PAWN, "e1e2", cp(0, "d4e5"), cp(0, "e8e7"))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was dxe5."


TOOK_ON_D4 = "4k3/8/8/4p3/3P4/5N2/8/4K3 b - - 0 1"


def test_taking_back_a_pawn_the_opponent_just_took_is_said_as_taking_back() -> None:
    text = say(TOOK_ON_D4, "e1e2", cp(0, "f3d4"), cp(-100, "e8e7"), ("e5d4",))

    assert text == "You could have taken back on d4. Better was Nxd4."


def test_taking_back_copies_only_the_last_move_of_a_long_game(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = chess.Board.copy
    sizes: list[int] = []

    def spy(self: chess.Board, *, stack: bool | int = True) -> chess.Board:
        found = original(self, stack=stack)
        sizes.append(len(found.move_stack))
        return found

    monkeypatch.setattr(chess.Board, "copy", spy)
    shuffle = ("e8d8", "e1d1", "d8e8", "d1e1") * 10

    text = say(TOOK_ON_D4, "e1e2", cp(0, "f3d4"), cp(-100, "e8e7"), (*shuffle, "e5d4"))

    assert text == "You could have taken back on d4. Better was Nxd4."
    assert sizes
    assert max(sizes) <= 1


def test_taking_back_works_for_black_too() -> None:
    fen = "4k3/8/5n2/3p4/4P3/8/8/4K3 w - - 0 1"

    text = say(fen, "e8e7", cp(0, "f6d5"), cp(100, "e1e2"), ("e4d5",))

    assert text == "You could have taken back on d5. Better was Nxd5."


def test_taking_back_a_piece_for_a_piece_is_said_as_taking_back() -> None:
    fen = "4k3/8/3p4/4n3/8/5N2/8/4K3 w - - 0 1"

    text = say(fen, "e8e7", cp(0, "d6e5"), cp(100, "e1e2"), ("f3e5",))

    assert text == "You could have taken back on e5. Better was dxe5."


def test_a_taking_back_that_loses_more_than_it_wins_is_not_said() -> None:
    fen = "3qk3/8/8/4p3/3P4/5N2/8/4K3 b - - 0 1"

    text = say(fen, "e1e2", cp(0, "f3d4"), cp(-100, "e8e7"), ("e5d4",))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was Nxd4."


def test_a_pawn_taken_back_follows_the_same_limit_as_the_other_pawn_messages() -> None:
    text = say(TOOK_ON_D4, "e1e2", cp(0, "f3d4"), cp(-200, "e8e7"), ("e5d4",))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was Nxd4."


def test_a_capture_with_no_move_before_it_is_not_taking_back() -> None:
    fen = "4k3/8/8/8/3p4/5N2/8/4K3 w - - 0 1"

    text = say(fen, "e1e2", cp(0, "f3d4"), cp(-100, "e8e7"))

    assert text == "You missed a chance to win a free pawn on d4. Better was Nxd4."


def test_the_first_move_of_a_game_has_no_last_move_to_take_back() -> None:
    board = chess.Board()

    text = explain(
        board, chess.Move.from_uci("a2a3"), cp(0, "e2e4"), cp(-50, "e7e5")
    ).text

    assert text == f"{GENERAL} {REPLY} e5. Better was e4."


def test_taking_the_piece_that_took_a_cheaper_one_is_still_a_free_piece() -> None:
    fen = "4k3/8/8/3q4/3P4/5N2/8/4K3 b - - 0 1"

    text = say(fen, "e1e2", cp(0, "f3d4"), cp(-100, "e8e7"), ("d5d4",))

    assert text == "You missed a chance to win a free queen on d4. Better was Nxd4."


def test_a_free_pawn_on_the_square_the_opponent_just_moved_to_is_still_named() -> None:
    fen = "4k3/8/4p3/8/3P4/8/8/4K3 b - - 0 1"

    text = say(fen, "e1e2", cp(0, "d4e5"), cp(-100, "e8e7"), ("e6e5",))

    assert text == "You missed a chance to win a free pawn on e5. Better was dxe5."


def test_a_pawn_lost_for_the_pawn_the_move_took_is_not_described() -> None:
    text = say(PAWN_TAKES_PAWN_AND_IS_TAKEN, "d4e5", cp(0, "e1d2"), cp(-100, "d6e5"))

    assert text == f"{GENERAL} {REPLY} dxe5. Better was Kd2."


def test_a_missed_en_passant_capture_is_not_described_as_a_free_pawn() -> None:
    text = say(EN_PASSANT_AVAILABLE, "e1d2", cp(100, "e5d6"), cp(0, "e8e7"))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was exd6."


def test_a_capture_that_also_promotes_is_not_described_as_a_piece_for_free() -> None:
    text = say(PAWN_ABOUT_TO_PROMOTE, "g1f1", cp(0, "c1d1"), cp(-900, "d2c1q"))

    assert text == f"{GENERAL} {REPLY} dxc1=Q+. Better was Rd1."


def test_an_en_passant_capture_is_not_described_as_a_piece_for_free() -> None:
    text = say(EN_PASSANT, "e2e4", cp(0, "e1f2"), cp(-100, "d4e3"))

    assert text == f"{GENERAL} {REPLY} dxe3. Better was Kf2."


def test_a_reply_that_is_not_a_capture_is_named_in_the_general_message() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "h2h3"), cp(-300, "d6d5"))

    assert text == f"{GENERAL} {REPLY} d5. Better was h3."


def test_a_reply_that_is_not_legal_names_nothing() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "h2h3"), cp(-300, "a1a2"))

    assert text == f"{GENERAL} Better was h3."


def test_a_free_piece_that_was_there_to_win_and_was_missed_is_named() -> None:
    text = say(PAWN_ATTACKS_KNIGHT, "e1e2", cp(300, "d4e5"), cp(0, "e8e7"))

    assert text == ("You missed a chance to win a free knight on e5. Better was dxe5.")


def test_a_defended_piece_that_a_pawn_could_have_taken_is_won_for_the_pawn() -> None:
    text = say(PAWN_ATTACKS_DEFENDED_KNIGHT, "e1e2", cp(200, "d4e5"), cp(0, "e8e7"))

    assert text == ("You missed a chance to win a knight for a pawn. Better was dxe5.")


def test_a_trade_of_equal_pieces_that_was_missed_is_not_a_missed_win() -> None:
    text = say(KNIGHT_ATTACKS_DEFENDED_KNIGHT, "e1e2", cp(30, "f3e5"), cp(0, "e8e7"))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was Nxe5."


def test_a_free_piece_is_not_missed_when_the_move_played_took_one_as_good() -> None:
    text = say(TWO_KNIGHTS_HANG, "d4c5", cp(300, "d4e5"), cp(0, "e8e7"))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was dxe5."


def test_a_capture_that_promotes_is_not_described_as_a_free_piece() -> None:
    text = say(ROOK_ON_THE_CORNER, "e1e2", cp(900, "b7a8q"), cp(0, "e8e7"))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was bxa8=Q+."


def test_a_piece_whose_defender_is_pinned_is_free_to_take() -> None:
    board = chess.Board(DEFENDER_PINNED)
    assert board.is_pinned(chess.BLACK, chess.D6)

    text = say(DEFENDER_PINNED, "e1e2", cp(300, "d4e5"), cp(0, "e7e8"))

    assert text == ("You missed a chance to win a free knight on e5. Better was dxe5.")


def test_the_first_template_that_applies_decides() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", mate(3, "h2h3"), cp(-300, "d6e5"))

    assert text == "You had a forced checkmate in 3 moves. Better was h3."


def test_a_move_with_nothing_special_gets_the_general_message_and_the_better_move() -> (
    None
):
    text = say(BACK_RANK, "g1h1", cp(200, "g1f1"), cp(100, "g8f8"))

    assert text == f"{GENERAL} {REPLY} Kf8. Better was Kf1."


def test_the_better_move_is_written_as_the_position_needs_it() -> None:
    castling = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"

    text = say(castling, "e1d1", cp(100, "e1g1"))

    assert text == f"{GENERAL} {REPLY} Ke7. Better was O-O."


@pytest.mark.parametrize("best", ["e2e5", "a1a1", "h8h7"])
def test_a_better_move_that_is_not_legal_is_not_named(best: str) -> None:
    text = say(BACK_RANK, "g1h1", cp(200, best), cp(100, "g8f8"))

    assert text == f"{GENERAL} {REPLY} Kf8."


def test_the_move_that_ended_the_game_has_no_reply_to_look_at() -> None:
    text = say(BACK_RANK, "g1h1", cp(200, "g1f1"), Position(end="draw"))

    assert text == f"{GENERAL} Better was Kf1."


def test_the_reply_is_named_from_the_side_of_the_opponent() -> None:
    text = say(OPEN_BACK_RANK_BLACK, "g8h8", cp(-200, "h7h6"), cp(300, "d1d8"))

    assert text == f"{GENERAL} {REPLY} Rd8+. Better was h6."


def test_a_reply_that_castles_or_promotes_is_written_the_way_the_game_needs_it() -> (
    None
):
    castles = "r3k2r/8/8/8/8/8/8/4K3 w kq - 0 1"

    assert say(castles, "e1d1", cp(100, "e1e2"), cp(-100, "e8g8")) == (
        f"{GENERAL} {REPLY} O-O. Better was Ke2."
    )
    assert say(PAWN_ABOUT_TO_PROMOTE, "g1f1", cp(0, "c1d1"), cp(-900, "d2d1q")) == (
        f"{GENERAL} {REPLY} d1=Q+. Better was Rd1."
    )


def test_the_reply_is_named_without_a_better_move_when_that_is_not_legal() -> None:
    text = say(BACK_RANK, "g1h1", cp(200, "a1a1"), cp(100, "g8f8"))

    assert text == f"{GENERAL} {REPLY} Kf8."


def test_a_reply_is_named_when_a_template_that_did_not_check_out_falls_back() -> None:
    text = say(BACK_RANK, "g1h1", mate(1, "a1a7"), cp(100, "g8f8"))

    assert text == f"{GENERAL} {REPLY} Kf8. Better was Ra7."


def test_the_specific_messages_do_not_name_the_reply() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "h2h3"), cp(-300, "d6e5"))

    assert "reply" not in text


def test_a_move_after_which_the_game_is_a_draw_has_no_reply_to_name() -> None:
    text = say(BACK_RANK, "g1h1", cp(200, "g1f1"), Position(end="draw"))

    assert text == f"{GENERAL} Better was Kf1."


def test_a_piece_that_took_something_and_is_then_taken_for_free_says_what_it_took() -> (
    None
):
    text = say(KNIGHT_TAKES_PAWN_AND_IS_LOST, "f3e5", cp(0, "h2h3"), cp(-200, "d6e5"))

    assert text == (
        "This move takes a pawn, but leaves your knight on e5 to be taken for free. "
        "Better was h3."
    )


def test_another_piece_left_to_be_taken_for_free_is_not_blamed_on_the_capture() -> None:
    text = say(
        OTHER_PIECE_TAKES_PAWN_WHILE_BISHOP_HANGS,
        "c5b6",
        cp(0, "a4b3"),
        cp(-300, "d4a4"),
    )

    assert text == (
        "This move leaves your bishop on a4 to be taken for free. Better was Bb3."
    )


def test_a_reply_and_a_better_move_written_the_same_say_which_one_is_yours() -> None:
    text = say(KINGS_AND_TWO_PAWNS, "e1d1", cp(100, "c2c3"), cp(-100, "c4c3"))

    assert text == f"{GENERAL} {REPLY} c3. Better was c3 for you."


def test_a_trade_that_is_not_free_leaves_room_for_the_free_piece_missed() -> None:
    text = say(
        BISHOP_LEFT_TO_BE_TRADED_BESIDE_A_FREE_ONE,
        "c8g4",
        cp(0, "c8h3"),
        cp(-100, "h3g4"),
    )

    assert text == "You missed a chance to win a free bishop on h3. Better was Bxh3."


def test_an_allowed_mate_not_delivered_leaves_room_for_a_hanging_piece() -> None:
    text = say(KNIGHT_JUMPS_IN, "f3e5", cp(0, "h2h3"), mate(-1, "d6e5"))

    assert text == (
        "This move leaves your knight on e5 to be taken for free. Better was h3."
    )


def test_a_missed_mate_that_is_not_mate_leaves_room_for_a_missed_piece() -> None:
    text = say(PAWN_ATTACKS_KNIGHT, "e1e2", mate(1, "d4e5"), cp(0, "e8e7"))

    assert text == "You missed a chance to win a free knight on e5. Better was dxe5."


def test_a_free_piece_that_was_missed_comes_before_a_pawn_left_to_be_taken() -> None:
    text = say(FREE_KNIGHT_AND_FREE_PAWN, "e1e2", cp(300, "d4e5"), cp(0, "e5c4"))

    assert text == "You missed a chance to win a free knight on e5. Better was dxe5."


def test_a_piece_left_to_be_taken_comes_before_a_free_pawn_that_was_missed() -> None:
    text = say(KNIGHT_HANGS_BESIDE_FREE_PAWN, "f3g5", cp(100, "d4e5"), cp(0, "h6g5"))

    assert text == (
        "This move leaves your knight on g5 to be taken for free. Better was dxe5."
    )


def test_a_move_that_stalemates_the_opponent_says_so_before_a_missed_mate() -> None:
    text = say(
        QUEEN_CAN_MATE_OR_STALEMATE, "g5g6", mate(1, "g5g7"), Position(end="draw")
    )

    assert text == "This move is stalemate, so the game is a draw. Better was Qg7#."


def test_a_stalemate_is_said_before_a_longer_missed_mate_too() -> None:
    text = say(
        QUEEN_CAN_MATE_OR_STALEMATE, "g5g6", mate(3, "g5g7"), Position(end="draw")
    )

    assert text == "This move is stalemate, so the game is a draw. Better was Qg7#."


def test_a_stalemate_with_no_legal_better_move_names_none() -> None:
    text = say(
        QUEEN_CAN_MATE_OR_STALEMATE, "g5g6", cp(900, "a1a1"), Position(end="draw")
    )

    assert text == "This move is stalemate, so the game is a draw."


def test_a_stalemate_is_found_on_the_board_not_in_the_engine_s_answer() -> None:
    text = say(QUEEN_CAN_MATE_OR_STALEMATE, "g5g6", cp(900, "g5g7"), cp(0, "h8h7"))

    assert text == "This move is stalemate, so the game is a draw. Better was Qg7#."


def test_a_draw_that_is_not_a_stalemate_keeps_the_general_message() -> None:
    text = say(
        KNIGHT_TAKES_THE_LAST_PAWN, "f3d2", cp(100, "e1d2"), Position(end="draw")
    )

    assert text == f"{GENERAL} Better was Kxd2."


def test_a_move_that_leaves_the_opponent_a_legal_move_is_not_a_stalemate() -> None:
    text = say(QUEEN_CAN_MATE_OR_STALEMATE, "g5g4", mate(1, "g5g7"), cp(0, "h8g8"))

    assert text == "You could have given checkmate. Better was Qg7#."


def side(kind: str, value: int, best: str, white: bool) -> Position:
    signed = value if white else -value
    return Position(**{kind: signed}, best=best)  # type: ignore[arg-type]


PAWN_CASES = {
    "left by white": (
        BISHOP_HITS_PAWN,
        "h2h3",
        "b2b3",
        "c4a2",
        True,
        "This move leaves your pawn on a2 to be taken for free. Better was b3.",
        f"{GENERAL} {REPLY} Bxa2. Better was b3.",
    ),
    "left by black": (
        BLACK_BISHOP_HITS_PAWN,
        "h7h6",
        "b7b6",
        "c5a7",
        False,
        "This move leaves your pawn on a7 to be taken for free. Better was b6.",
        f"{GENERAL} {REPLY} Bxa7. Better was b6.",
    ),
    "missed by white": (
        PAWN_ATTACKS_PAWN,
        "e1e2",
        "d4e5",
        "e8e7",
        True,
        "You missed a chance to win a free pawn on e5. Better was dxe5.",
        f"{GENERAL} {REPLY} Ke7. Better was dxe5.",
    ),
    "missed by black": (
        BLACK_PAWN_ATTACKS_PAWN,
        "e8e7",
        "d5e4",
        "e1e2",
        False,
        "You missed a chance to win a free pawn on e4. Better was dxe4.",
        f"{GENERAL} {REPLY} Ke2. Better was dxe4.",
    ),
}
DROPS = [
    (("cp", 0), ("cp", -199), True),
    (("cp", 0), ("cp", -200), False),
    (("cp", 0), ("cp", -201), False),
    (("cp", 0), ("cp", 100), True),
    (("cp", 5000), ("cp", 801), True),
    (("cp", 5000), ("cp", 800), False),
    (("cp", -5000), ("cp", -9000), True),
    (("mate", 1), ("cp", 801), True),
    (("mate", 1), ("cp", 800), False),
    (("mate", -3), ("cp", -300), True),
    (("cp", 0), ("mate", -1), False),
    (("cp", 0), ("mate", 2), True),
    (("mate", -4), ("mate", -1), True),
]


@pytest.mark.parametrize("name", list(PAWN_CASES))
@pytest.mark.parametrize(("before", "after", "named"), DROPS)
def test_a_pawn_is_named_only_when_the_players_drop_is_under_two_pawns(
    name: str,
    before: tuple[str, int],
    after: tuple[str, int],
    named: bool,
) -> None:
    fen, played, best, reply, white, pawn_text, general_text = PAWN_CASES[name]

    text = say(
        fen,
        played,
        side(*before, best, white),
        side(*after, reply, white),
    )

    assert text == (pawn_text if named else general_text)
