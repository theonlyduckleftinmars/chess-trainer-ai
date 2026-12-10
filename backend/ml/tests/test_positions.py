from collections.abc import Callable

import chess
import pytest

from ml import positions
from ml.pgn import GameReader, RawGame
from ml.positions import extract
from tests.pipeline_support import (
    clocks_of,
    feature_moves,
    history_of,
    moves_of,
    rebuilt,
    replayed_fen,
    sample_games,
    with_tag,
)


def raw(game: str) -> RawGame:
    return next(GameReader(game.encode().splitlines(keepends=True)).games())


def found(game: str) -> tuple[list[positions.Position], list[positions.Position]]:
    result = extract(raw(game))
    assert result is not None
    return result


GAME = sample_games()[0]
MOVES, CLOCKS = moves_of(GAME), clocks_of(GAME)


def test_each_player_gets_the_positions_before_their_moves_from_half_move_eleven() -> (
    None
):
    white, black = found(GAME)

    assert [p.half_move for p in white][:3] == [11, 13, 15]
    assert [p.half_move for p in black][:3] == [12, 14, 16]
    first = chess.Board()
    for move in MOVES[:10]:
        first.push_uci(move)
    assert white[0].fen == first.fen()
    assert white[0].move == MOVES[10]
    first.push_uci(MOVES[10])
    assert black[0].fen == first.fen()
    assert black[0].move == MOVES[11]


def test_the_mover_clock_is_the_clock_after_their_own_previous_move() -> None:
    white, black = found(GAME)

    assert white[0].clock == CLOCKS[8]
    assert black[0].clock == CLOCKS[9]


def test_a_short_game_has_only_the_positions_it_reached() -> None:
    short = rebuilt(GAME, MOVES[:12], CLOCKS[:12])

    white, black = found(short)

    assert [p.half_move for p in white] == [11]
    assert [p.half_move for p in black] == [12]
    assert found(rebuilt(GAME, MOVES[:10], CLOCKS[:10])) == ([], [])


def test_both_players_must_have_thirty_seconds_or_more() -> None:
    clocks = [200.0] * len(MOVES)
    clocks[8] = 29
    clocks[13] = 30
    clocks[14] = 29.9

    white, black = found(rebuilt(GAME, MOVES, clocks))

    assert 11 not in [p.half_move for p in white]
    assert 17 not in [p.half_move for p in white]
    assert {13, 15} <= {p.half_move for p in white}
    assert 16 not in [p.half_move for p in black]
    assert {12, 14, 18} <= {p.half_move for p in black}


def test_a_game_whose_clock_count_differs_from_its_move_count_is_refused() -> None:
    fewer = rebuilt(GAME, MOVES, CLOCKS).replace("{ [%clk 0:04:50] }", "", 1)

    assert extract(raw(fewer)) is None


def test_an_illegal_move_is_refused_without_a_trace_of_the_text(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    named = with_tag(GAME, "White", "Zebulon_Quirkle")
    illegal = named.replace(" 4. ", " 4. Qh8 { [%clk 0:04:57] } 4... ", 1)

    assert extract(raw(illegal)) is None
    out = capfd.readouterr()
    assert "Zebulon" not in out.out + out.err + caplog.text


def test_text_that_is_not_utf8_is_refused() -> None:
    game = RawGame([b'[Event "x"]\n', b'[White "\xff"]\n'], [b"\n", b"1. e4 1-0\n"])

    assert extract(game) is None


@pytest.mark.parametrize(
    "change",
    [
        lambda g: with_tag(g, "Variant", "Chess960"),
        lambda g: with_tag(g, "FEN", "8/8/8/8/8/8/8/K6k w - - 0 1"),
        lambda g: with_tag(g, "Result", "*").replace(" 1-0\n", " *\n"),
    ],
)
def test_games_the_app_parser_refuses_are_refused(
    change: Callable[[str], str],
) -> None:
    assert extract(raw(change(GAME))) is None


def test_a_move_outside_the_move_list_refuses_the_game(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(positions, "known_labels", lambda: frozenset())

    assert extract(raw(GAME)) is None


def test_black_labels_are_checked_in_the_mirrored_view() -> None:
    labels = positions.known_labels()

    assert "e2e4" in labels
    assert positions.label_known("e7e5", white_to_move=False)
    assert positions.label_known("e2e4", white_to_move=True)
    assert positions.label_known("e7e8q", white_to_move=True)


def histories(game: str, moves: list[str]) -> list[positions.Position]:
    white, black = found(game)
    return sorted(white + black, key=lambda p: p.half_move)


def test_each_position_carries_the_eight_moves_before_it_and_their_captures() -> None:
    for game in sample_games():
        moves = moves_of(game)
        for position in histories(game, moves):
            assert (position.history, position.history_captures) == history_of(
                moves, position.half_move
            )
            assert len(position.history.split()) == 8
            assert 0 <= position.history_captures < 256


def test_the_history_replays_to_the_row_so_it_never_holds_the_answer() -> None:
    games = [(g, moves_of(g)) for g in sample_games()]
    clocks = [200.0] * len(feature_moves())
    games.append((rebuilt(GAME, feature_moves(), clocks), feature_moves()))
    checked = 0
    for game, moves in games:
        for position in histories(game, moves):
            assert (
                replayed_fen(moves, position.half_move, position.history)
                == position.fen
            )
            assert position.history.split()[-1] == moves[position.half_move - 2]
            assert position.move == moves[position.half_move - 1]
            checked += 1
    assert checked > 100


def test_history_marks_en_passant_castling_and_a_capturing_promotion() -> None:
    moves = feature_moves()
    game = rebuilt(GAME, moves, [200.0] * len(moves))
    white, black = found(game)

    assert white and black
    for position in histories(game, moves):
        assert (position.history, position.history_captures) == history_of(
            moves, position.half_move
        )
    first, last = histories(game, moves)[0], histories(game, moves)[-1]
    assert (first.half_move, last.half_move) == (11, 28)
    assert "g7h8q" in first.history and first.history_captures & (1 << 6)
    en_passant = next(p for p in histories(game, moves) if p.half_move == 21)
    assert en_passant.history.split()[-2] == "e5f6"
    assert en_passant.history_captures >> 6 & 1
    castled = next(p for p in histories(game, moves) if p.half_move == 27)
    assert castled.history.split()[-3:-1] == ["e8c8", "e1g1"]
    assert castled.history_captures >> 5 & 0b11 == 0


def test_a_clock_that_skips_a_position_does_not_skip_its_move_from_the_history() -> (
    None
):
    clocks = [200.0] * len(MOVES)
    clocks[14] = 29.0

    white, black = found(rebuilt(GAME, MOVES, clocks))

    after = next(p for p in white + black if p.half_move == 18)
    assert (after.history, after.history_captures) == history_of(MOVES, 18)
    assert 16 not in [p.half_move for p in white + black]
    assert 17 not in [p.half_move for p in white + black]
