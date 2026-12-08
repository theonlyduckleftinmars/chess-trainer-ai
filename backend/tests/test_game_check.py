import dataclasses
import logging
import time
from datetime import UTC, datetime

import pytest

from app.game_check import (
    ImportedGame,
    rating,
    result_for,
    standard_game,
    timestamp,
    uci_from_san,
    uci_moves,
)
from app.limits import MAX_HALF_MOVES, MAX_PGN_CHARS
from app.vocab import Color

FOOLS_MATE = (
    '[Event "Live Chess"]\n[Result "0-1"]\n\n1. f3 {[%clk 0:03:00]} e5 2. g4 Qh4# 0-1\n'
)
FOOLS_MOVES = "f2f3 e7e5 g2g4 d8h4"
SHUFFLE = ("Nf3", "Nf6", "Ng1", "Ng8")
FREE_FEN = '[FEN "8/8/8/8/8/8/8/K1k5 w - - 0 1"]'
CHESS960_FEN = '[FEN "bbqnnrkr/pppppppp/8/8/8/8/PPPPPPPP/BBQNNRKR w KQkq - 0 1"]'


def with_result(movetext: str, result: str = "1-0", headers: str = "") -> str:
    return f'[Event "Live Chess"]\n[Result "{result}"]\n{headers}\n{movetext}\n'


def shuffle(half_moves: int) -> str:
    return " ".join((SHUFFLE * (half_moves // len(SHUFFLE) + 1))[:half_moves])


def moves_of(pgn: str) -> str | None:
    game = standard_game(pgn)
    return None if game is None else uci_moves(game)


def test_a_legal_standard_game_gives_its_moves_in_uci() -> None:
    game = standard_game(FOOLS_MATE)

    assert game is not None
    assert uci_moves(game) == FOOLS_MOVES
    assert game.headers["Result"] == "0-1"


def test_castling_and_promotion_are_written_as_plain_uci() -> None:
    castling = "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. O-O"
    promotion = "1. a4 b5 2. axb5 a6 3. bxa6 Nc6 4. a7 Nb8 5. axb8=Q"

    assert moves_of(with_result(castling)) == "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 e1g1"
    assert (moves_of(with_result(promotion)) or "").endswith("a7b8q")


def test_variations_are_skipped_and_never_checked() -> None:
    movetext = "1. e4 e5 (1... c5 2. Zz9 (2. Qq) 3. Nf3) 2. Nf3 Nc6 1-0"

    assert moves_of(with_result(movetext)) == "e2e4 e7e5 g1f3 b8c6"


def test_a_null_move_inside_a_variation_is_skipped_with_the_variation() -> None:
    movetext = "1. e4 e5 (1... -- 2. d4) 2. Nf3 1-0"

    assert moves_of(with_result(movetext)) == "e2e4 e7e5 g1f3"


def test_an_unclosed_comment_swallows_the_rest_of_the_game() -> None:
    movetext = "1. e4 e5 {never closed 2. Nf3 Nc6"

    assert moves_of(with_result(movetext)) == "e2e4 e7e5"


@pytest.mark.parametrize(
    "movetext",
    [
        "{a}" * 33_000 + " 1. e4 e5 1-0",
        "1. e4 e5 " + "{a} " * 24_000 + "1-0",
        "1. e4 e5 " + "$1 " * 33_000 + "1-0",
        "1. e4 {" + "x\n" * 45_000 + "} e5 1-0",
    ],
)
def test_floods_of_comments_and_annotations_are_cheap(movetext: str) -> None:
    started = time.monotonic()
    moves = moves_of(with_result(movetext))

    assert moves is not None
    assert moves.startswith("e2e4")
    assert time.monotonic() - started < 1


def test_thousands_of_nested_variations_are_cheap() -> None:
    depth = 9_000
    movetext = "1. e4 e5 " + "(1... c5 " * depth + ")" * depth + " 2. Nf3 1-0"
    assert len(movetext) < MAX_PGN_CHARS

    started = time.monotonic()
    moves = moves_of(with_result(movetext))

    assert moves == "e2e4 e7e5 g1f3"
    assert time.monotonic() - started < 2


def test_a_wall_of_unclosed_parentheses_ends_the_game_without_a_crash() -> None:
    movetext = "1. e4 e5 " + "(" * (MAX_PGN_CHARS - 200) + " 2. Nf3"

    assert moves_of(with_result(movetext)) == "e2e4 e7e5"


def test_a_header_flood_is_cheap() -> None:
    pgn = with_result("1. e4 e5 1-0", headers='[Tag "v"]\n' * 9_000)
    assert len(pgn) < MAX_PGN_CHARS

    started = time.monotonic()
    game = standard_game(pgn)

    assert game is not None
    assert time.monotonic() - started < 2


@pytest.mark.parametrize(
    "pgn",
    [
        with_result("1. e5 e6 1-0"),
        with_result("1. e4 e5 2. Ke3 1-0"),
        with_result("1. e4 e5 2. Nf3 Nc6 3. Nxe5 Nxe5 4. Qd8 1-0"),
        with_result("1. e4 -- 2. d4"),
        with_result("1. e4 Z0 2. d4"),
        with_result("1. e4 0000 2. d4"),
        with_result("1. e4 @@@@ 2. d4"),
        with_result("1. e4 e5 2. Qh5 Nc6 3. Qxf7+ -- 4. Qxe8"),
        with_result("{all of it is a comment 1. e4 e5}"),
        with_result(""),
        with_result("1-0"),
        FOOLS_MATE.replace('[Result "0-1"]', '[Result "*"]').replace(" 0-1", " *"),
        FOOLS_MATE.replace('[Result "0-1"]\n', "").replace(" 0-1", ""),
        FOOLS_MATE.replace('"0-1"', '"Qh5 Nc6 Qxf7"'),
        FOOLS_MATE.replace('"0-1"', '"2-0"'),
        with_result("1. e4 e5", headers='[Variant "Crazyhouse"]'),
        with_result("1. e4 e5", headers='[Variant "Atomic"]'),
        with_result("1. e4 e5", headers='[Variant "Not a variant"]'),
        with_result("1. e4 e5", headers='[Variant "Chess960"]'),
        with_result("1. e4 e5", headers=f'[Variant "Chess960"]\n{CHESS960_FEN}'),
        with_result("1. Kb1", headers=FREE_FEN),
        with_result("1. e4", headers='[FEN "not a fen"]'),
        "not a pgn at all",
        "",
        "x" * (MAX_PGN_CHARS + 1),
    ],
)
def test_anything_but_a_legal_finished_standard_game_is_refused(pgn: str) -> None:
    assert standard_game(pgn) is None


@pytest.mark.parametrize(
    "value", [None, 5, b"1. e4 e5 1-0", ["1. e4"], {"pgn": FOOLS_MATE}]
)
def test_a_pgn_that_is_not_text_is_refused(value: object) -> None:
    assert standard_game(value) is None


ODD_CHARACTERS = [
    "\x00",
    "\x01",
    "\x0b",
    "\x0c",
    "\x1b",
    "\x1c",
    "\x1f",
    "\x7f",
    "\x85",
    " ",
    " ",
    " ",
    " ",
    "​",
    "‮",
    "　",
    "﻿",
    "\ud800",
]


@pytest.mark.parametrize("char", ODD_CHARACTERS)
@pytest.mark.parametrize("where", ["header", "comment", "own line"])
def test_control_characters_and_odd_line_breaks_refuse_the_game(
    char: str, where: str
) -> None:
    pgn = {
        "header": FOOLS_MATE.replace("Live Chess", f"Live{char}Chess"),
        "comment": FOOLS_MATE.replace("e5 2.", f"e5 {{a{char}b}} 2."),
        "own line": FOOLS_MATE.replace("1. f3", f"1. f3\n{char}\n"),
    }[where]

    assert standard_game(pgn) is None


def test_printable_non_ascii_text_is_fine() -> None:
    pgn = FOOLS_MATE.replace("Live Chess", "Partie é ☃ \U0001f600")

    assert moves_of(pgn) == FOOLS_MOVES


def test_tabs_and_windows_line_endings_are_fine() -> None:
    pgn = FOOLS_MATE.replace("\n", "\r\n").replace("f3 {", "f3\t{")

    assert moves_of(pgn) == FOOLS_MOVES


def test_the_half_move_limit_is_exact() -> None:
    assert len((moves_of(with_result(shuffle(MAX_HALF_MOVES))) or "").split()) == (
        MAX_HALF_MOVES
    )

    assert standard_game(with_result(shuffle(MAX_HALF_MOVES + 1))) is None


def test_the_pgn_size_limit_is_exact() -> None:
    base = with_result("1. e4 e5 {}")
    exact = base.replace("{}", "{" + "x" * (MAX_PGN_CHARS - len(base)) + "}")
    assert len(exact) == MAX_PGN_CHARS

    assert standard_game(exact) is not None
    assert standard_game(exact + " ") is None


def test_reading_a_game_logs_nothing_about_the_players(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        standard_game('[White "SecretName"]\n[Result "1-0"]\n\n1. e5 1-0\n')

    assert "SecretName" not in caplog.text
    assert [r for r in caplog.records if r.name.startswith("chess")] == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("e4 e5 Nf3 Nc6 Bb5 a6 O-O", "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 e1g1"),
        (
            "a4 b5 axb5 a6 bxa6 Nc6 a7 Nb8 axb8=Q",
            "a2a4 b7b5 a4b5 a7a6 b5a6 b8c6 a6a7 c6b8 a7b8q",
        ),
        ("f3 e5 g4 Qh4#", FOOLS_MOVES),
    ],
)
def test_lichess_moves_become_uci(text: str, expected: str) -> None:
    assert uci_from_san(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "e4  e5",
        "e4 e5 ",
        " e4",
        "e5",
        "e4 e5 Ke3",
        "e4 -- d4",
        "e4 Z0 d4",
        "e4 0000",
        "e4\ne5",
        "e4 e5",
        "e4 e5\x00",
        "1-0",
        "e4 e5 1-0",
        None,
        5,
        ["e4"],
        "x" * (MAX_PGN_CHARS + 1),
        " ".join(["e4"] * (MAX_HALF_MOVES + 1)),
    ],
)
def test_lichess_moves_that_are_not_a_legal_game_are_refused(text: object) -> None:
    assert uci_from_san(text) is None


def test_lichess_moves_accept_exactly_the_half_move_limit() -> None:
    assert len((uci_from_san(shuffle(MAX_HALF_MOVES)) or "").split()) == MAX_HALF_MOVES
    assert uci_from_san(shuffle(MAX_HALF_MOVES + 1)) is None


@pytest.mark.parametrize("value", [100, 1500, 3500])
def test_ratings_from_100_to_3500_are_kept(value: int) -> None:
    assert rating(value) == value


@pytest.mark.parametrize(
    "value", [99, 3501, 0, -5, True, False, 1500.0, "1500", None, [1500], 10**30]
)
def test_other_ratings_are_refused(value: object) -> None:
    assert rating(value) is None


@pytest.mark.parametrize(
    ("color", "winner", "expected"),
    [
        ("white", "white", "win"),
        ("white", "black", "loss"),
        ("white", None, "draw"),
        ("black", "black", "win"),
        ("black", "white", "loss"),
        ("black", None, "draw"),
    ],
)
def test_the_result_is_from_the_users_side(
    color: Color, winner: Color | None, expected: str
) -> None:
    assert result_for(color, winner) == expected


def test_an_imported_game_holds_only_what_the_design_lists() -> None:
    assert {f.name for f in dataclasses.fields(ImportedGame)} == {
        "external_id",
        "played_at",
        "time_class",
        "user_color",
        "result",
        "user_rating",
        "opponent_rating",
        "moves",
    }


def test_seconds_and_milliseconds_become_utc_times() -> None:
    assert timestamp(1_700_000_000) == datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)
    assert timestamp(1_700_000_000_500, 1000) == datetime(
        2023, 11, 14, 22, 13, 20, 500_000, tzinfo=UTC
    )


@pytest.mark.parametrize(
    "value", [0, -1, True, 1.5, "1700000000", None, [1], 10**30, -(10**30)]
)
def test_other_times_are_refused(value: object) -> None:
    assert timestamp(value) is None
