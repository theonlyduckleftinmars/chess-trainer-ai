import chess
import pytest

from app import judging
from app.evals import Position
from app.puzzle_check import Decision, Setup, decide
from app.vocab import Color

MATE = round(judging.win_chance(judging.SCORE_CAP), 4)
SCHOLARS = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
FOOLS = "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2"
STALEMATE_WHITE = "7k/8/6K1/8/8/8/8/5Q2 w - - 0 1"
STALEMATE_BLACK = "5q2/8/8/8/8/6k1/8/7K b - - 0 1"
LAST_PAWN_WHITE = "4k3/8/8/8/8/5p2/8/4K1N1 w - - 0 1"
LAST_PAWN_BLACK = "4k1n1/8/5P2/8/8/8/8/4K3 b - - 0 1"


def setup(
    fen: str,
    best: str,
    played: str,
    before: float = 90.0,
    after: float = 40.0,
    reply: str = "e7e5",
) -> Setup:
    board = chess.Board(fen)
    color: Color = "white" if board.turn == chess.WHITE else "black"
    return Setup(
        board=board,
        color=color,
        flag=judging.Flag(1, "blunder", before, after),
        best=chess.Move.from_uci(best),
        played=chess.Move.from_uci(played),
        before=Position(cp=100, best=best),
        after=Position(cp=-100, best=reply),
    )


def verdict(found: Setup, guess: str) -> Decision:
    return decide(found, chess.Move.from_uci(guess))


def test_the_engine_s_move_solves_it_with_the_chance_the_position_had() -> None:
    found = setup(SCHOLARS, "h5f7", "a2a3", before=88.5)

    assert verdict(found, "h5f7") == Decision("solved", 88.5, None)


@pytest.mark.parametrize(
    ("fen", "best", "played", "reply", "san"),
    [
        (SCHOLARS, "h5f7", "a2a3", "d7d6", "d6"),
        (FOOLS, "d8h4", "a7a6", "e2e4", "e4"),
    ],
)
def test_the_game_s_move_is_not_good_and_names_the_stored_reply_in_words(
    fen: str, best: str, played: str, reply: str, san: str
) -> None:
    found = setup(fen, best, played, before=70.0, after=33.3, reply=reply)

    decision = verdict(found, played)

    assert decision == Decision("game_move", 33.3, san)
    assert found.board.fen() == fen


def test_the_game_s_move_with_no_reply_that_fits_names_none() -> None:
    found = setup(SCHOLARS, "h5f7", "a2a3", reply="h7h5")

    assert verdict(found, "a2a3").reply is None


@pytest.mark.parametrize(
    ("fen", "guess"), [(SCHOLARS, "h5f7"), (FOOLS, "d8h4")], ids=["white", "black"]
)
def test_a_checkmating_guess_is_scored_as_a_win_for_either_colour(
    fen: str, guess: str
) -> None:
    decision = verdict(setup(fen, "a1a2", "b1b2"), guess)

    assert decision.verdict == "solved"
    assert decision.chance_after == pytest.approx(MATE, abs=1e-3)
    assert decision.reply is None


@pytest.mark.parametrize(
    ("fen", "guess"),
    [
        (STALEMATE_WHITE, "f1f7"),
        (STALEMATE_BLACK, "f8f2"),
        (LAST_PAWN_WHITE, "g1f3"),
        (LAST_PAWN_BLACK, "g8f6"),
    ],
    ids=["stalemate-white", "stalemate-black", "last-pawn-white", "last-pawn-black"],
)
def test_a_guess_that_draws_the_game_is_scored_as_half_whoever_plays_it(
    fen: str, guess: str
) -> None:
    found = setup(fen, "a1a2", "b1b2", before=90.0)

    decision = verdict(found, guess)

    assert decision == Decision("not_good", 50.0, None)


@pytest.mark.parametrize(
    ("fen", "guess"),
    [(STALEMATE_WHITE, "f1f7"), (STALEMATE_BLACK, "f8f2")],
    ids=["white", "black"],
)
@pytest.mark.parametrize(
    ("before", "wanted"),
    [(54.9, "solved"), (55.0, "not_good"), (49.0, "solved"), (65.0, "not_good")],
)
def test_a_drop_of_exactly_five_points_is_not_solved_and_four_point_nine_is(
    fen: str, guess: str, before: float, wanted: str
) -> None:
    found = setup(fen, "a1a2", "b1b2", before=before)

    assert verdict(found, guess).verdict == wanted


def test_the_cutoff_is_the_judge_s_own_strictest_one() -> None:
    assert judging.HIGH.inaccuracy == 5


@pytest.mark.parametrize(
    ("fen", "guess"), [(SCHOLARS, "a2a3"), (FOOLS, "a7a6")], ids=["white", "black"]
)
def test_a_guess_that_needs_a_search_is_not_checked_and_never_scored(
    fen: str, guess: str
) -> None:
    found = setup(fen, "a1a2", "b1b2")

    assert verdict(found, guess) == Decision("not_checked", None, None, "no_engine")
