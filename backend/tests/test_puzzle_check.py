import chess
import pytest

from app import judging
from app.evals import Position
from app.puzzle_check import Decision, Setup, after_guess, decide, judged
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


def maybe(found: Setup, guess: str) -> Decision | None:
    return decide(found, chess.Move.from_uci(guess))


def verdict(found: Setup, guess: str) -> Decision:
    decision = maybe(found, guess)
    assert decision is not None
    return decision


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
def test_a_guess_that_needs_a_search_is_not_decided_from_stored_data(
    fen: str, guess: str
) -> None:
    found = setup(fen, "a1a2", "b1b2")

    assert maybe(found, guess) is None


def searched(found: Setup, guess: str, said: Position) -> Decision:
    return judged(found, after_guess(found, chess.Move.from_uci(guess)), said)


@pytest.mark.parametrize(
    ("fen", "guess", "reply", "san"),
    [(SCHOLARS, "a2a3", "d7d6", "d6"), (FOOLS, "a7a6", "e2e4", "e4")],
    ids=["white", "black"],
)
@pytest.mark.parametrize(
    ("before", "wanted"),
    [(54.9, "solved"), (55.0, "not_good"), (49.0, "solved"), (65.0, "not_good")],
)
def test_a_searched_guess_is_solved_by_the_judge_s_own_test_for_either_colour(
    fen: str, guess: str, reply: str, san: str, before: float, wanted: str
) -> None:
    found = setup(fen, "a1a2", "b1b2", before=before)

    decision = searched(found, guess, Position(cp=0, best=reply))

    assert (decision.verdict, decision.chance_after, decision.reply) == (
        wanted,
        50.0,
        san,
    )


@pytest.mark.parametrize(
    ("fen", "guess", "reply", "kept", "lost"),
    [(SCHOLARS, "a2a3", "d7d6", 3, -2), (FOOLS, "a7a6", "e2e4", -3, 2)],
    ids=["white", "black"],
)
def test_a_forced_mate_kept_is_solved_and_a_forced_mate_against_is_not(
    fen: str, guess: str, reply: str, kept: int, lost: int
) -> None:
    found = setup(fen, "a1a2", "b1b2", before=97.5)

    keeps = searched(found, guess, Position(mate=kept, best=reply))
    loses = searched(found, guess, Position(mate=lost, best=reply))

    assert keeps.verdict == "solved"
    assert keeps.chance_after == pytest.approx(MATE, abs=1e-3)
    assert loses.verdict == "not_good"
    assert loses.chance_after == pytest.approx(100 - MATE, abs=1e-3)


def test_a_searched_guess_names_the_reply_the_search_found_or_none_that_fits() -> None:
    found = setup(SCHOLARS, "a1a2", "b1b2")

    assert searched(found, "a2a3", Position(cp=0, best="h7h6")).reply == "h6"
    assert searched(found, "a2a3", Position(cp=0, best="a1a2")).reply is None


def test_the_engine_gets_the_whole_game_before_the_guess_never_a_fen() -> None:
    board = chess.Board()
    for move in ("f2f3", "e7e5"):
        board.push_uci(move)
    found = setup(board.fen(), "e2e4", "g2g4")
    found = Setup(**{**found.__dict__, "board": board})

    ahead = after_guess(found, chess.Move.from_uci("a2a3"))

    assert [m.uci() for m in ahead.move_stack] == ["f2f3", "e7e5", "a2a3"]
    assert ahead.root() == chess.Board()
    assert [m.uci() for m in board.move_stack] == ["f2f3", "e7e5"]
