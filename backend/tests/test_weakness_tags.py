from types import SimpleNamespace
from typing import Any

import chess
import pytest

from app.human_view import HumanMove
from app.limits import MAX_HALF_MOVES
from app.weakness_tags import (
    PHASE_VERSION,
    GameTags,
    GoalTag,
    Phase,
    Tagged,
    goal_tag,
    phase_of,
    tag_game,
)
from tests.weakness_data import worst_game

SIX_PIECES = "r1b1k3/8/8/8/8/8/PPPP4/RNB1KQ2 w - - 0 1"
SEVEN_PIECES = "r1b1k3/8/8/8/8/8/PPPP4/RNBQK1N1 w - - 0 1"
FOUR_AND_THREE = "rnb1k3/8/8/8/8/8/PPPP4/RNBQK3 w - - 0 1"
ONLY_PAWNS_AND_KINGS = "4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1"
FOOLS_MOVES = "f2f3 e7e5 g2g4 d8h4"
FOOLS_EVALS: list[dict[str, Any]] = [
    {"cp": 20, "best": "e2e4"},
    {"cp": -30, "best": "e7e5"},
    {"cp": -90, "best": "e2e4"},
    {"mate": -1, "best": "d8h4"},
    {"end": "checkmate"},
]
GROUP_OF_1500_ON_CHESSCOM = 7


def shown(*percents: int) -> list[HumanMove]:
    moves = ["e2e4", "d2d4", "b1c3"]
    return [
        HumanMove(san=m, uci=m, pct=p) for m, p in zip(moves, percents, strict=False)
    ]


def line(ply: int, *picks: tuple[str, int]) -> dict[str, Any]:
    return {"ply": ply, "buckets": [[list(pick) for pick in picks]] * 11}


def game(
    human: list[dict[str, Any]] | None = None,
    color: str = "white",
    evals: list[dict[str, Any]] = FOOLS_EVALS,
) -> SimpleNamespace:
    return SimpleNamespace(
        site="chesscom",
        time_class="rapid",
        user_color=color,
        moves=FOOLS_MOVES,
        evals=evals,
        human_moves=human,
    )


def test_the_phase_function_has_a_version() -> None:
    assert PHASE_VERSION == 1


@pytest.mark.parametrize(
    ("fen", "half_move", "wanted"),
    [
        (SIX_PIECES, 1, "endgame"),
        (SIX_PIECES, 21, "endgame"),
        (SEVEN_PIECES, 1, "opening"),
        (SEVEN_PIECES, 20, "opening"),
        (SEVEN_PIECES, 21, "middlegame"),
        (FOUR_AND_THREE, 20, "opening"),
        (ONLY_PAWNS_AND_KINGS, 1, "endgame"),
        (chess.STARTING_FEN, 1, "opening"),
        (chess.STARTING_FEN, 20, "opening"),
        (chess.STARTING_FEN, 21, "middlegame"),
    ],
)
def test_the_phase_is_six_pieces_or_fewer_then_half_move_20(
    fen: str, half_move: int, wanted: Phase
) -> None:
    assert phase_of(chess.Board(fen), half_move) == wanted


@pytest.mark.parametrize(
    ("moves", "uci", "wanted"),
    [
        (shown(40, 20, 10), "b1c3", "also"),
        (shown(40, 20, 9), "b1c3", "rare"),
        (shown(40, 20, 12), "e2e4", "also"),
        (shown(9, 5, 3), "e2e4", "rare"),
        (shown(40, 20, 9), "g2g4", "rare"),
        (shown(40, 20, 0), "g2g4", "rare"),
        (shown(40, 20, 10), "g2g4", "unknown"),
        (shown(40, 20, 12), "g2g4", "unknown"),
        (shown(40, 20), "g2g4", "unknown"),
        (shown(5), "g2g4", "unknown"),
        (shown(40, 20), "e2e4", "also"),
        (shown(40, 5), "d2d4", "rare"),
        (None, "e2e4", "unknown"),
    ],
)
def test_the_goal_tag_says_only_what_the_stored_three_prove(
    moves: list[HumanMove] | None, uci: str, wanted: GoalTag
) -> None:
    assert goal_tag(moves, uci) == wanted


def test_the_third_move_is_the_least_likely_whatever_the_order_stored() -> None:
    assert goal_tag(shown(9, 40, 20), "g2g4") == "rare"


def test_a_game_gives_the_users_moves_in_each_phase_and_the_flagged_one() -> None:
    tags = tag_game(game(), None)

    assert tags == GameTags(
        {"opening": 2, "middlegame": 0, "endgame": 0},
        (Tagged(3, "blunder", "allowed_mate", "opening", "unknown"),),
    )


def test_black_is_judged_on_its_own_moves() -> None:
    tags = tag_game(game(color="black"), None)

    assert tags.your_moves == {"opening": 2, "middlegame": 0, "endgame": 0}
    assert tags.flagged == ()


def test_a_higher_goal_flags_more_moves_at_the_goal_s_cutoffs() -> None:
    evals = [FOOLS_EVALS[0], {"cp": -60, "best": "e7e5"}, *FOOLS_EVALS[2:]]

    assert [t.half_move for t in tag_game(game(evals=evals), 1500).flagged] == [3]
    tags = tag_game(game(evals=evals), 1700)

    assert [(t.half_move, t.severity, t.type) for t in tags.flagged] == [
        (1, "inaccuracy", "other"),
        (3, "blunder", "allowed_mate"),
    ]


@pytest.mark.parametrize(
    ("picks", "wanted"),
    [
        ((("e2e4", 50), ("d2d4", 30), ("g2g4", 12)), "also"),
        ((("e2e4", 50), ("d2d4", 30), ("g2g4", 9)), "rare"),
        ((("e2e4", 50), ("d2d4", 30), ("b1c3", 15)), "unknown"),
        ((("e2e4", 50), ("d2d4", 30), ("b1c3", 8)), "rare"),
        ((("e2e4", 50), ("d2d4", 30)), "unknown"),
    ],
)
def test_the_goal_tag_comes_from_the_line_of_the_goal_s_group(
    picks: tuple[tuple[str, int], ...], wanted: str
) -> None:
    tags = tag_game(game([line(3, *picks)]), 1500)

    assert [t.goal for t in tags.flagged] == [wanted]


def test_a_move_with_no_line_or_no_goal_is_unknown() -> None:
    picks = (("g2g4", 50), ("d2d4", 30), ("b1c3", 15))

    assert [t.goal for t in tag_game(game([line(5, *picks)]), 1500).flagged] == [
        "unknown"
    ]
    assert [t.goal for t in tag_game(game([line(3, *picks)]), None).flagged] == [
        "unknown"
    ]
    assert [t.goal for t in tag_game(game(None), 1500).flagged] == ["unknown"]
    assert [t.goal for t in tag_game(game([]), 1500).flagged] == ["unknown"]


def test_a_line_of_another_group_is_not_the_goal_s() -> None:
    plain = [["e2e4", 50], ["d2d4", 30], ["b1c3", 15]]
    played = [["g2g4", 50], ["d2d4", 30], ["b1c3", 15]]
    elsewhere = [played if n == 3 else plain for n in range(11)]
    at_the_goal = [
        played if n == GROUP_OF_1500_ON_CHESSCOM else plain for n in range(11)
    ]

    def tags(buckets: list[Any]) -> list[str]:
        found = tag_game(game([{"ply": 3, "buckets": buckets}]), 1500).flagged
        return [t.goal for t in found]

    assert tags(elsewhere) == ["unknown"]
    assert tags(at_the_goal) == ["also"]


def test_the_worst_game_the_database_allows_is_counted_move_by_move() -> None:
    row = SimpleNamespace(
        site="chesscom", time_class="blitz", user_color="white", **worst_game()
    )

    tags = tag_game(row, 1500)

    assert sum(tags.your_moves.values()) == MAX_HALF_MOVES // 2
    assert len(tags.flagged) == MAX_HALF_MOVES // 2
    assert {t.half_move % 2 for t in tags.flagged} == {1}
    assert {t.goal for t in tags.flagged if t.half_move > 10} <= {"also", "rare"}
    assert {t.goal for t in tags.flagged if t.half_move <= 10} == {"unknown"}


def test_a_flagged_move_carries_the_position_before_it_and_the_best_move_there() -> (
    None
):
    [found] = tag_game(game(), None).flagged

    assert found.spot is not None
    assert found.spot.best == chess.Move.from_uci("e2e4")
    assert found.spot.board.fen().split(" ")[:2] == [
        "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR",
        "w",
    ]
    assert [move.uci() for move in found.spot.board.move_stack] == ["e7e5"]


def test_a_best_move_that_does_not_fit_the_board_leaves_the_spot_out() -> None:
    evals = [*FOOLS_EVALS[:2], {"cp": -90, "best": "a3a4"}, *FOOLS_EVALS[3:]]

    [found] = tag_game(game(evals=evals), None).flagged

    assert found.half_move == 3
    assert found.spot is None
