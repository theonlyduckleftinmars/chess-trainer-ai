import json
from pathlib import Path
from typing import Any

import pytest

from shadow import export
from shadow.export import FIRST_TRAINED, family_of, load_games, parse_game
from tests.shadow_support import game_row, rows_for, write_export


def test_a_complete_game_is_read_with_its_family_and_rating_groups() -> None:
    game = parse_game(
        game_row(4, time_class="bullet", user_rating=1650, opponent_rating=1049)
    )

    assert game is not None
    assert (game.key, game.family, game.color) == ("lichess:game-4", "blitz", "white")
    assert (game.self_bucket, game.oppo_bucket) == (6, 0)
    assert len(game.moves) == 40


def test_a_chesscom_rating_is_moved_to_the_lichess_scale_before_it_is_grouped() -> None:
    game = parse_game(game_row(0, site="chesscom", user_rating=1600))

    assert game is not None
    assert game.self_bucket == 8


@pytest.mark.parametrize(
    ("time_class", "family"),
    [
        ("bullet", "blitz"),
        ("blitz", "blitz"),
        ("rapid", "rapid"),
        ("classical", "rapid"),
        ("correspondence", "rapid"),
    ],
)
def test_the_families_are_the_apps(time_class: str, family: str) -> None:
    assert family_of(time_class) == family  # type: ignore[arg-type]


def test_the_users_own_moves_depend_on_the_colour() -> None:
    white, black = parse_game(game_row(0)), parse_game(game_row(1, color="black"))

    assert white is not None
    assert black is not None
    assert white.user_half_moves(11) == list(range(11, 41, 2))
    assert black.user_half_moves(11) == list(range(12, 41, 2))
    assert black.user_half_moves(1) == list(range(2, 41, 2))
    assert white.user_half_moves(41) == []


def bad_rows() -> list[Any]:
    return [
        "a string",
        None,
        {},
        game_row(0, site="elsewhere"),
        game_row(0, time_class="untimed"),
        game_row(0, user_color="green"),
        game_row(0, external_id=""),
        game_row(0, external_id=7),
        game_row(0, played_at="last Tuesday"),
        game_row(0, played_at=5),
        game_row(0, played_at="2026-01-01T00:00:00"),
        game_row(0, user_rating=1500.5),
        game_row(0, user_rating=True),
        game_row(0, opponent_rating="1500"),
        game_row(0, moves=7),
        game_row(0, moves=""),
        game_row(0, moves="e2e4 e2e4"),
        game_row(0, moves="e2e4 0000"),
        game_row(0, moves="e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 e1g1x"),
        game_row(0, moves="E2E4"),
        game_row(0, moves="e2e4  e7e5"),
        game_row(0, moves=" ".join(["g1f3", "g8f6", "f3g1", "f6g8"] * 151)),
    ]


@pytest.mark.parametrize("row", bad_rows())
def test_a_row_that_is_not_a_complete_legal_game_is_not_used(row: Any) -> None:
    assert parse_game(row) is None


def test_a_row_without_a_field_is_not_used() -> None:
    row = game_row(0)
    del row["moves"]

    assert parse_game(row) is None


def test_castling_and_promotion_in_uci_form_are_legal_moves() -> None:
    moves = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 e1g1 f6e4 d2d3 e4f6 c4f7 e8f7"

    assert parse_game(game_row(0, moves=moves)) is not None


def test_only_games_with_a_move_from_half_move_11_are_loaded_and_the_rest_counted(
    tmp_path: Path,
) -> None:
    rows = [
        *rows_for(3, 2),
        game_row(10, plies=10),
        game_row(11, plies=11, color="black"),
        game_row(12, plies=11, color="white"),
        {"not": "a game"},
    ]

    loaded = load_games(write_export(tmp_path / "export.json", rows))

    assert [g.key for g in loaded.games] == [
        *(f"lichess:game-{n}" for n in range(5)),
        "lichess:game-12",
    ]
    assert loaded.unusable == 3
    assert all(g.user_half_moves(FIRST_TRAINED) for g in loaded.games)


def test_a_file_that_is_not_the_export_stops_the_run_with_a_message(
    tmp_path: Path,
) -> None:
    for name, text, message in [
        ("missing.json", None, "not a readable JSON file"),
        ("text.json", "this is not json", "not a readable JSON file"),
        ("list.json", "[]", "no list of games"),
        ("none.json", json.dumps({"games": None}), "no list of games"),
        ("binary.json", b"\xff\xfe", "not a readable JSON file"),
    ]:
        path = tmp_path / name
        if isinstance(text, str):
            path.write_text(text)
        elif text is not None:
            path.write_bytes(text)
        with pytest.raises(SystemExit, match=message):
            load_games(path)


def test_a_file_over_the_size_cap_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(export, "MAX_EXPORT_BYTES", 10)

    with pytest.raises(SystemExit, match="is over 10 bytes"):
        load_games(write_export(tmp_path / "export.json", [game_row(0)]))
