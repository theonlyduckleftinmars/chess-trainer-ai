import json
from dataclasses import FrozenInstanceError, asdict, fields

import chess
import pytest

from app.evals import Position
from app.explanation_facts import (
    MAX_LOOSE,
    BoardFacts,
    ExplanationFacts,
    GoalMove,
    Loose,
    NamedSquare,
    Piece,
    build_facts,
)
from app.human_view import HumanMove
from app.judging import Flag
from tests.fake_provider import italian_facts

FLAG = Flag(1, "blunder", 50.0, 10.0)


def build(
    fen: str,
    played: str,
    before: Position,
    after: Position,
    goal: list[HumanMove] | None = None,
    flag: Flag = FLAG,
) -> ExplanationFacts:
    board = chess.Board(fen)
    return build_facts(
        board, chess.Move.from_uci(played), before, after, flag, "other", "x", goal
    )


def test_the_sheet_holds_only_what_the_ruling_lists_and_no_fen_or_move_number() -> None:
    assert {field.name for field in fields(ExplanationFacts)} == {
        "side",
        "played",
        "best",
        "reply",
        "chance_before",
        "chance_after",
        "severity",
        "type",
        "fact",
        "board_facts",
        "goal_moves",
        "squares",
    }
    assert {field.name for field in fields(BoardFacts)} == {
        "took",
        "your_loose",
        "their_loose",
    }


def test_nothing_that_points_to_the_game_or_the_user_is_in_the_serialized_sheet() -> (
    None
):
    dump = json.dumps(asdict(italian_facts()))

    assert "/" not in dump
    assert "r1bqkb1r" not in dump
    for word in ("fen", "user", "game", "rating", "date", "name", "half_move"):
        assert word not in dump.replace('"name":', "")


def test_the_sheet_is_frozen_and_the_same_inputs_give_equal_sheets() -> None:
    facts = italian_facts()

    with pytest.raises(FrozenInstanceError):
        facts.played = "Nf3"  # type: ignore[misc]
    assert italian_facts() == facts
    assert hash(italian_facts()) == hash(facts)


def test_the_moves_are_in_san_and_the_allowed_ones_are_each_named_once() -> None:
    facts = italian_facts()

    assert (facts.side, facts.played, facts.best, facts.reply) == (
        "white",
        "Ng5",
        "d3",
        "d5",
    )
    assert facts.goal_moves == (GoalMove("d3", 41), GoalMove("O-O", 22))
    assert facts.allowed_moves == ("Ng5", "d3", "d5", "O-O")


def test_the_chances_are_whole_percents() -> None:
    facts = italian_facts()

    assert (facts.chance_before, facts.chance_after) == (62, 31)
    assert facts.severity == "mistake"


def test_a_black_move_is_from_blacks_side() -> None:
    facts = build(
        "4k3/8/8/8/8/8/8/R3K3 b - - 0 1",
        "e8d8",
        Position(cp=0, best="e8e7"),
        Position(cp=0, best="a1a8"),
    )

    assert (facts.side, facts.played, facts.best, facts.reply) == (
        "black",
        "Kd8",
        "Ke7",
        "Ra8+",
    )


def test_a_position_with_no_best_move_or_no_reply_has_none_of_them() -> None:
    facts = build(
        "4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1",
        "d1d5",
        Position(end="draw"),
        Position(end="checkmate"),
    )

    assert (facts.best, facts.reply) == (None, None)
    assert facts.allowed_moves == ("Rxd5",)
    assert facts.board_facts.their_loose == ()


def test_the_moves_the_goal_group_plays_come_with_their_percent_and_no_uci() -> None:
    facts = italian_facts()

    assert "d2d3" not in json.dumps(asdict(facts))
    assert [asdict(move) for move in facts.goal_moves] == [
        {"san": "d3", "pct": 41},
        {"san": "O-O", "pct": 22},
    ]


def test_a_goal_move_is_written_from_the_board_not_from_the_text_it_came_with() -> None:
    facts = build(
        "4k3/8/8/8/8/8/3P4/R3K3 w - - 0 1",
        "a1a2",
        Position(cp=0, best="a1a8"),
        Position(cp=0, best="e8d8"),
        [HumanMove(san="Nf6", uci="d2d4", pct=30)],
    )

    assert facts.goal_moves == (GoalMove("d4", 30),)


def test_no_goal_moves_is_an_empty_tuple() -> None:
    facts = build(
        "4k3/8/8/8/8/8/8/R3K3 w - - 0 1",
        "a1a2",
        Position(cp=0, best="a1a8"),
        Position(cp=0, best="e8d8"),
    )

    assert facts.goal_moves == ()


def test_what_a_move_took_is_named_and_en_passant_takes_a_pawn() -> None:
    quiet = build(
        "4k3/8/8/8/8/8/8/R3K3 w - - 0 1",
        "a1a2",
        Position(cp=0, best="a1a8"),
        Position(cp=0, best="e8d8"),
    )
    knight = build(
        "4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1",
        "d1d5",
        Position(cp=0, best="d1d5"),
        Position(cp=0, best="e8d8"),
    )
    en_passant = build(
        "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
        "e5d6",
        Position(cp=0, best="e5d6"),
        Position(cp=0, best="e8d8"),
    )

    assert quiet.board_facts.took is None
    assert knight.board_facts.took == "knight"
    assert en_passant.board_facts.took == "pawn"


def test_pieces_attacked_and_not_defended_are_listed_for_both_sides() -> None:
    facts = build(
        "4k3/8/8/3n4/8/8/r7/R3K2R w - - 0 1",
        "h1h2",
        Position(cp=0, best="a1d1"),
        Position(cp=-300, best="a2a1"),
    )

    assert facts.board_facts == BoardFacts(
        took=None,
        your_loose=(Loose("rook", "a1"), Loose("rook", "h2")),
        their_loose=(Loose("knight", "d5"),),
    )


def test_a_defended_piece_and_a_king_are_not_loose() -> None:
    facts = build(
        "4k3/8/8/8/8/8/r7/R3K2R w - - 0 1",
        "h1h2",
        Position(cp=0, best="a1a2"),
        Position(cp=-300, best="a2a1"),
    )

    assert facts.board_facts.their_loose == ()
    assert all(piece.kind != "king" for piece in facts.board_facts.your_loose)


def test_the_most_valuable_loose_pieces_come_first_and_at_most_four_are_listed() -> (
    None
):
    facts = build(
        "4k3/6P1/8/4P3/B2q3B/8/N2P4/R6K w - - 0 1",
        "h1h2",
        Position(cp=0, best="h1g2"),
        Position(cp=0, best="e8d8"),
    )

    assert facts.board_facts.your_loose == (
        Loose("rook", "a1"),
        Loose("bishop", "a4"),
        Loose("bishop", "h4"),
        Loose("pawn", "d2"),
    )
    assert len(facts.board_facts.your_loose) == MAX_LOOSE


def test_every_square_the_sheet_names_says_what_stood_there_before_and_after() -> None:
    squares = {square.name: square for square in italian_facts().squares}
    knight = Piece("white", "knight")

    assert list(squares) == sorted(squares)
    assert squares["f3"] == NamedSquare("f3", knight, None)
    assert squares["g5"] == NamedSquare("g5", None, knight)
    assert squares["d7"] == NamedSquare(
        "d7", Piece("black", "pawn"), Piece("black", "pawn")
    )
    assert squares["g1"] == NamedSquare("g1", None, None)
    assert set(squares) == {"d2", "d3", "d5", "d7", "e1", "f3", "g1", "g5"}


def test_the_squares_of_the_template_and_of_the_loose_pieces_are_named_too() -> None:
    board = chess.Board("4k3/8/8/3n4/8/8/r7/R3K2R w - - 0 1")
    facts = build_facts(
        board,
        chess.Move.from_uci("h1h2"),
        Position(cp=0, best="a1d1"),
        Position(cp=-300, best="a2a1"),
        FLAG,
        "left_piece",
        "This move leaves your rook on h2 to be taken for free.",
        None,
    )

    assert {"a1", "a2", "d1", "d5", "h1", "h2"} <= {s.name for s in facts.squares}
