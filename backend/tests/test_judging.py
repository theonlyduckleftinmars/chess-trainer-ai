import math
from collections.abc import Sequence

import chess
import pytest

from app.evals import Position
from app.judging import (
    GOAL_BANDS,
    Cutoffs,
    Flag,
    bucket,
    chances,
    cutoffs_for,
    judge,
    lichess_rating,
    severity,
    white_score,
    win_chance,
)
from app.vocab import Color, Site
from tests.benchmark import games

LOW = Cutoffs(None, 15, 25)
MIDDLE = Cutoffs(None, 10, 20)
HIGH = Cutoffs(5, 10, 15)


def cp(score: int) -> Position:
    return Position(cp=score, best="e2e4")


def mate(moves: int) -> Position:
    return Position(mate=moves, best="e2e4")


MATED = Position(end="checkmate")
DRAWN = Position(end="draw")
SHUFFLE = ("g1f3", "g8f6", "f3g1", "f6g8")
CASTLES = "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 e1g1".split()
PROMOTES = "h2h4 g7g5 h4g5 h7h6 g5h6 f7f6 h6h7 a7a6 h7g8q".split()


def judged(
    evals: Sequence[Position],
    color: Color,
    cutoffs: Cutoffs,
    moves: Sequence[str] | None = None,
) -> list[Flag]:
    played = [SHUFFLE[n % 4] for n in range(len(evals) - 1)] if moves is None else moves
    return judge(evals, played, color, cutoffs)


def ending_in(moves: Sequence[str], best: str) -> list[Position]:
    """Equal scores up to the last move, which drops White's score to -400."""
    return [
        *[cp(0)] * (len(moves) - 1),
        Position(cp=0, best=best),
        Position(cp=-400, best="e7e5"),
    ]


def inverse(drop: float) -> float:
    return 2 / 0.00368208 * math.atanh(drop / 50)


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0, 50.0), (100, 59.10), (-100, 40.90), (300, 75.11), (1000, 97.54)],
)
def test_the_winning_chance_follows_the_published_curve(
    score: int, expected: float
) -> None:
    assert win_chance(score) == pytest.approx(expected, abs=0.01)


def test_a_score_beyond_a_thousand_counts_as_a_thousand_both_ways() -> None:
    assert win_chance(1001) == win_chance(1000)
    assert win_chance(31_000) == win_chance(1000)
    assert win_chance(-5000) == win_chance(-1000)
    assert win_chance(-1000) == pytest.approx(100 - win_chance(1000))


@pytest.mark.parametrize(
    ("position", "white_to_move", "expected"),
    [
        (cp(250), True, 250),
        (cp(-250), False, -250),
        (cp(5000), True, 1000),
        (cp(-5000), False, -1000),
        (mate(3), True, 1000),
        (mate(-2), False, -1000),
        (DRAWN, True, 0),
        (MATED, True, -1000),
        (MATED, False, 1000),
    ],
)
def test_a_score_is_in_centipawns_from_whites_side_capped_with_mates_as_the_cap(
    position: Position, white_to_move: bool, expected: int
) -> None:
    assert white_score(position, white_to_move) == expected


def test_every_kind_of_position_has_a_chance_from_the_side_of_the_player() -> None:
    evals = [cp(0), cp(100), mate(3), mate(-2), DRAWN]

    assert chances(evals, "white") == pytest.approx(
        [50, win_chance(100), win_chance(1000), win_chance(-1000), 50]
    )
    assert chances(evals, "black") == pytest.approx(
        [50, 100 - win_chance(100), 100 - win_chance(1000), 100 - win_chance(-1000), 50]
    )


@pytest.mark.parametrize(
    ("color", "index", "expected"),
    [
        ("white", 1, win_chance(1000)),
        ("black", 1, win_chance(-1000)),
        ("white", 2, win_chance(-1000)),
        ("black", 2, win_chance(1000)),
    ],
)
def test_a_checkmate_counts_as_the_cap_for_the_side_that_gave_it(
    color: Color, index: int, expected: float
) -> None:
    evals = [cp(0)] * index + [MATED]

    assert chances(evals, color)[index] == pytest.approx(expected)


@pytest.mark.parametrize(
    ("site", "goal", "expected"),
    [
        ("chesscom", None, MIDDLE),
        ("lichess", None, MIDDLE),
        ("chesscom", 100, LOW),
        ("chesscom", 999, LOW),
        ("chesscom", 1000, MIDDLE),
        ("chesscom", 1599, MIDDLE),
        ("chesscom", 1600, HIGH),
        ("chesscom", 3500, HIGH),
        ("lichess", 1399, LOW),
        ("lichess", 1400, MIDDLE),
        ("lichess", 1799, MIDDLE),
        ("lichess", 1800, HIGH),
    ],
)
def test_the_cutoffs_depend_on_the_site_and_the_goal(
    site: Site, goal: int | None, expected: Cutoffs
) -> None:
    assert cutoffs_for(site, goal) == expected


@pytest.mark.parametrize(
    ("cutoffs", "drop", "expected"),
    [
        (LOW, 14.99, None),
        (LOW, 15.0, "mistake"),
        (LOW, 24.99, "mistake"),
        (LOW, 25.0, "blunder"),
        (LOW, 100.0, "blunder"),
        (MIDDLE, 9.99, None),
        (MIDDLE, 10.0, "mistake"),
        (MIDDLE, 19.99, "mistake"),
        (MIDDLE, 20.0, "blunder"),
        (HIGH, 4.99, None),
        (HIGH, 5.0, "inaccuracy"),
        (HIGH, 9.99, "inaccuracy"),
        (HIGH, 10.0, "mistake"),
        (HIGH, 14.99, "mistake"),
        (HIGH, 15.0, "blunder"),
        (HIGH, 0.0, None),
        (HIGH, -30.0, None),
    ],
)
def test_a_drop_equal_to_a_cutoff_counts_and_one_just_under_does_not(
    cutoffs: Cutoffs, drop: float, expected: str | None
) -> None:
    assert severity(drop, cutoffs) == expected


@pytest.mark.parametrize(
    ("cutoffs", "cutoff", "below", "above"),
    [
        (HIGH, 5, None, "inaccuracy"),
        (HIGH, 10, "inaccuracy", "mistake"),
        (HIGH, 15, "mistake", "blunder"),
        (MIDDLE, 10, None, "mistake"),
        (MIDDLE, 20, "mistake", "blunder"),
        (LOW, 15, None, "mistake"),
        (LOW, 25, "mistake", "blunder"),
    ],
)
def test_the_flag_flips_between_two_scores_on_either_side_of_each_cutoff(
    cutoffs: Cutoffs, cutoff: int, below: str | None, above: str
) -> None:
    score = math.floor(inverse(cutoff))
    kinds = []
    for after in (score, score + 1):
        evals = [cp(0), cp(-after)]
        flags = judged(evals, "white", cutoffs)
        kinds.append(flags[0].severity if flags else None)

    assert kinds == [below, above]


def test_only_the_moves_of_the_player_are_judged() -> None:
    evals = [cp(0), cp(-300), cp(300), cp(0), cp(300)]

    as_white = judged(evals, "white", MIDDLE)
    as_black = judged(evals, "black", MIDDLE)

    assert [f.half_move for f in as_white] == [1, 3]
    assert [f.half_move for f in as_black] == [2, 4]
    assert {f.severity for f in as_white + as_black} == {"blunder"}


def test_a_flag_carries_the_chance_before_and_after_from_the_player_side() -> None:
    evals = [cp(0), cp(0), cp(300)]

    assert judged(evals, "white", MIDDLE) == []
    [flag] = judged(evals, "black", MIDDLE)

    assert flag.half_move == 2
    assert flag.chance_before == 50.0
    assert flag.chance_after == pytest.approx(100 - win_chance(300))


def test_a_better_move_than_the_one_before_it_is_never_flagged() -> None:
    evals = [cp(-300), cp(0), cp(300)]

    assert judged(evals, "white", HIGH) == []


def test_walking_into_a_forced_mate_and_missing_one_are_judged_by_the_cap() -> None:
    walked_in = [cp(0), mate(-3)]
    missed = [mate(2), cp(100)]
    already_lost = [mate(-4), mate(-2)]

    assert [f.severity for f in judged(walked_in, "white", LOW)] == ["blunder"]
    assert [f.severity for f in judged(missed, "white", LOW)] == ["blunder"]
    assert judged(already_lost, "white", HIGH) == []


def test_giving_checkmate_is_not_a_mistake_and_a_stalemate_from_a_win_is() -> None:
    mated_in_one = [cp(0), cp(100), cp(0), mate(1), MATED]
    won_then_drawn = [cp(900), DRAWN]

    assert judged(mated_in_one, "white", HIGH) == []
    assert [f.severity for f in judged(won_then_drawn, "white", HIGH)] == ["blunder"]


def test_a_draw_that_ends_the_game_counts_as_fifty_percent() -> None:
    saved = [cp(-900), DRAWN]
    thrown_away = [cp(0), DRAWN]
    lost_ground = [cp(150), DRAWN]

    assert judged(saved, "white", HIGH) == []
    assert judged(thrown_away, "white", HIGH) == []
    assert [f.severity for f in judged(lost_ground, "white", HIGH)] == ["mistake"]


def test_the_opponent_giving_checkmate_is_not_the_player_blundering() -> None:
    evals = [cp(0), cp(0), cp(0), mate(-1), MATED]

    assert judged(evals, "white", LOW) == [
        Flag(3, "blunder", 50.0, win_chance(-1000)),
    ]
    assert judged(evals, "black", LOW) == []


def test_the_same_game_gives_the_same_flags_every_time() -> None:
    evals = [cp(n * 97 % 400 - 200) for n in range(60)]

    first = judged(evals, "black", HIGH)
    second = judged(evals, "black", HIGH)

    assert first == second
    assert first


def test_the_engines_own_best_move_is_never_flagged_whatever_the_drop() -> None:
    own_best = [Position(cp=0, best="g1f3"), cp(-400)]
    other = [Position(cp=0, best="e2e4"), cp(-400)]

    assert judged(own_best, "white", LOW) == []
    assert [f.severity for f in judged(other, "white", LOW)] == ["blunder"]


def test_only_the_move_played_is_excused_not_another_from_the_same_square() -> None:
    own_best = [Position(cp=0, best="g1f3"), cp(0), Position(cp=0, best="g1f3")]
    evals = [*own_best, cp(-400)]

    assert [f.half_move for f in judged(evals, "white", HIGH)] == [3]


@pytest.mark.parametrize(
    ("best", "flagged"),
    [("h7g8q", False), ("h7g8n", True), ("h7g8r", True), ("h7h8q", True)],
)
def test_a_promotion_is_the_same_move_only_with_the_same_piece(
    best: str, flagged: bool
) -> None:
    evals = ending_in(PROMOTES, best)

    found = judged(evals, "white", LOW, PROMOTES)

    assert [f.half_move for f in found] == ([9] if flagged else [])


@pytest.mark.parametrize(
    ("best", "flagged"),
    [("e1g1", False), ("e1e2", True), ("e1f1", True)],
)
def test_castling_is_the_same_move_written_with_the_king_going_two_squares(
    best: str, flagged: bool
) -> None:
    evals = ending_in(CASTLES, best)

    found = judged(evals, "white", LOW, CASTLES)

    assert [f.half_move for f in found] == ([7] if flagged else [])


@pytest.mark.parametrize("best", ["e7e5", "a1a1", "e2e5"])
def test_a_best_move_that_is_not_legal_there_excuses_nothing(best: str) -> None:
    evals = [Position(cp=0, best=best), cp(-400)]

    assert [f.half_move for f in judged(evals, "white", LOW)] == [1]


def test_judging_never_replays_the_game(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> None:
        raise AssertionError("the game was replayed")

    monkeypatch.setattr(chess, "Board", refuse)

    assert judged(ending_in(CASTLES, "e1g1"), "white", LOW, CASTLES) == []
    assert [
        f.half_move for f in judged(ending_in(CASTLES, "e1e2"), "white", LOW, CASTLES)
    ] == [7]


def test_the_engine_and_the_importer_write_every_move_in_the_same_form() -> None:
    castling = promotion = 0
    for game in games():
        board = chess.Board()
        for position, uci in zip(game.evals, game.moves, strict=False):
            played = board.parse_uci(uci)
            assert (position.best == uci) == (position.best_move(board) == played)
            castling += board.is_castling(played) and position.best == uci
            promotion += len(uci) == 5 and position.best == uci
            board.push(played)
    assert castling and promotion


@pytest.mark.parametrize(
    ("site", "rating", "converted"),
    [
        ("lichess", 1500, 1500),
        ("lichess", 100, 100),
        ("chesscom", 1000, 1400),
        ("chesscom", 1001, 1401),
        ("chesscom", 1600, 1800),
        ("chesscom", 100, 800),
        ("chesscom", 3500, 3067),
    ],
)
def test_a_rating_is_put_on_the_lichess_scale_that_maia_was_trained_on(
    site: Site, rating: int, converted: int
) -> None:
    assert lichess_rating(site, rating) == converted


def test_the_conversion_maps_the_chesscom_band_edges_onto_the_lichess_ones() -> None:
    chesscom, lichess = GOAL_BANDS["chesscom"], GOAL_BANDS["lichess"]

    assert [lichess_rating("chesscom", edge) for edge in chesscom] == list(
        (lichess[0], lichess[1])
    )


@pytest.mark.parametrize(
    ("rating", "expected"),
    [
        (100, 0),
        (999, 0),
        (1099, 0),
        (1100, 1),
        (1199, 1),
        (1200, 2),
        (1999, 9),
        (2000, 10),
        (3500, 10),
    ],
)
def test_a_rating_falls_in_one_of_the_eleven_maia_buckets(
    rating: int, expected: int
) -> None:
    assert bucket(rating) == expected


def test_the_high_cutoffs_flag_every_drop_that_any_lower_row_flags() -> None:
    for tenth in range(0, 1001):
        drop = tenth / 10
        for lower in (LOW, MIDDLE):
            if severity(drop, lower) is not None:
                assert severity(drop, HIGH) is not None, drop


@pytest.mark.parametrize("color", ["white", "black"])
def test_in_every_benchmark_game_the_high_row_flags_every_move_a_lower_row_does(
    color: Color,
) -> None:
    for game in games():
        high = {f.half_move for f in judge(game.evals, game.moves, color, HIGH)}
        for lower in (LOW, MIDDLE):
            found = {f.half_move for f in judge(game.evals, game.moves, color, lower)}
            assert found <= high
