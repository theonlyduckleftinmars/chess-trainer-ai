import math

import pytest

from app.evals import Position
from app.judging import (
    Cutoffs,
    Flag,
    chances,
    cutoffs_for,
    judge,
    severity,
    white_score,
    win_chance,
)
from app.vocab import Color, Site

LOW = Cutoffs(None, 15, 25)
MIDDLE = Cutoffs(None, 10, 20)
HIGH = Cutoffs(5, 10, 15)


def cp(score: int) -> Position:
    return Position(cp=score, best="e2e4")


def mate(moves: int) -> Position:
    return Position(mate=moves, best="e2e4")


MATED = Position(end="checkmate")
DRAWN = Position(end="draw")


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
        flags = judge(chances(evals, "white"), "white", cutoffs)
        kinds.append(flags[0].severity if flags else None)

    assert kinds == [below, above]


def test_only_the_moves_of_the_player_are_judged() -> None:
    evals = [cp(0), cp(-300), cp(300), cp(0), cp(300)]

    as_white = judge(chances(evals, "white"), "white", MIDDLE)
    as_black = judge(chances(evals, "black"), "black", MIDDLE)

    assert [f.half_move for f in as_white] == [1, 3]
    assert [f.half_move for f in as_black] == [2, 4]
    assert {f.severity for f in as_white + as_black} == {"blunder"}


def test_a_flag_carries_the_chance_before_and_after_from_the_player_side() -> None:
    evals = [cp(0), cp(0), cp(300)]

    assert judge(chances(evals, "white"), "white", MIDDLE) == []
    [flag] = judge(chances(evals, "black"), "black", MIDDLE)

    assert flag.half_move == 2
    assert flag.chance_before == 50.0
    assert flag.chance_after == pytest.approx(100 - win_chance(300))


def test_a_better_move_than_the_one_before_it_is_never_flagged() -> None:
    evals = [cp(-300), cp(0), cp(300)]

    assert judge(chances(evals, "white"), "white", HIGH) == []


def test_walking_into_a_forced_mate_and_missing_one_are_judged_by_the_cap() -> None:
    walked_in = [cp(0), mate(-3)]
    missed = [mate(2), cp(100)]
    already_lost = [mate(-4), mate(-2)]

    assert [f.severity for f in judge(chances(walked_in, "white"), "white", LOW)] == [
        "blunder"
    ]
    assert [f.severity for f in judge(chances(missed, "white"), "white", LOW)] == [
        "blunder"
    ]
    assert judge(chances(already_lost, "white"), "white", HIGH) == []


def test_giving_checkmate_is_not_a_mistake_and_a_stalemate_from_a_win_is() -> None:
    mated_in_one = [cp(0), cp(100), cp(0), mate(1), MATED]
    won_then_drawn = [cp(900), DRAWN]

    assert judge(chances(mated_in_one, "white"), "white", HIGH) == []
    assert [
        f.severity for f in judge(chances(won_then_drawn, "white"), "white", HIGH)
    ] == ["blunder"]


def test_a_draw_that_ends_the_game_counts_as_fifty_percent() -> None:
    saved = [cp(-900), DRAWN]
    thrown_away = [cp(0), DRAWN]
    lost_ground = [cp(150), DRAWN]

    assert judge(chances(saved, "white"), "white", HIGH) == []
    assert judge(chances(thrown_away, "white"), "white", HIGH) == []
    assert [
        f.severity for f in judge(chances(lost_ground, "white"), "white", HIGH)
    ] == ["mistake"]


def test_the_opponent_giving_checkmate_is_not_the_player_blundering() -> None:
    evals = [cp(0), cp(0), cp(0), mate(-1), MATED]

    assert judge(chances(evals, "white"), "white", LOW) == [
        Flag(3, "blunder", 50.0, win_chance(-1000)),
    ]
    assert judge(chances(evals, "black"), "black", LOW) == []


def test_the_same_game_gives_the_same_flags_every_time() -> None:
    evals = [cp(n * 97 % 400 - 200) for n in range(60)]

    first = judge(chances(evals, "black"), "black", HIGH)
    second = judge(chances(evals, "black"), "black", HIGH)

    assert first == second
    assert first
