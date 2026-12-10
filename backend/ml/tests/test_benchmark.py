import json
from pathlib import Path
from typing import Any

import chess
import pytest

from ml.benchmark import BenchmarkError, load
from ml.stockfish import ENGINE_NAME, NODE_LIMIT
from tests.eval_support import BACKEND
from tests.pipeline_support import history_of, replayed_fen

FILE = BACKEND / "tests" / "fixtures" / "benchmark_games.json"
GAMES: list[dict[str, Any]] = json.loads(FILE.read_text())["games"]


def test_the_rows_are_every_position_from_half_move_eleven_with_the_movers_rating() -> (
    None
):
    found = load(FILE)

    assert found.games == 18
    assert len(found.rows["fen"]) == sum(len(g["moves"].split()) - 10 for g in GAMES)
    first = GAMES[0]
    moves = first["moves"].split()
    board = chess.Board()
    for uci in moves[:10]:
        board.push_uci(uci)
    assert found.rows["fen"][0] == board.fen()
    assert found.rows["move"][0] == moves[10]
    assert found.rows["mover_rating"][:2] == [
        first["white_rating"],
        first["black_rating"],
    ]
    assert found.rows["opponent_rating"][:2] == [
        first["black_rating"],
        first["white_rating"],
    ]


def test_stockfishs_saved_choice_belongs_to_the_position_before_the_move() -> None:
    found = load(FILE)

    for fen, best in zip(found.rows["fen"], found.stockfish, strict=True):
        assert chess.Move.from_uci(best) in chess.Board(fen).legal_moves


def test_bullet_and_blitz_games_use_the_blitz_model_and_the_rest_the_rapid_one() -> (
    None
):
    found = load(FILE)
    expected = [
        "blitz" if g["time_class"] in ("bullet", "blitz") else "rapid"
        for g in GAMES
        for _ in range(len(g["moves"].split()) - 10)
    ]

    assert found.models == expected
    assert set(found.models) == {"blitz", "rapid"}


def broken(tmp_path: Path, change: Any) -> Path:
    document = json.loads(FILE.read_text())
    change(document["games"][0])
    path = tmp_path / "games.json"
    path.write_text(json.dumps(document))
    return path


def test_a_file_that_cannot_be_read_or_is_not_a_game_list_is_refused(
    tmp_path: Path,
) -> None:
    for path in (tmp_path / "missing.json", broken(tmp_path, lambda g: g.pop("moves"))):
        with pytest.raises(BenchmarkError, match="cannot be read"):
            load(path)
    (tmp_path / "text.json").write_text("nope")
    with pytest.raises(BenchmarkError, match="cannot be read"):
        load(tmp_path / "text.json")


def test_an_illegal_move_or_a_missing_engine_move_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BenchmarkError, match="cannot be read"):
        load(broken(tmp_path, lambda g: g.update(moves="d2d5" + g["moves"][4:])))
    with pytest.raises(BenchmarkError, match="no engine move"):
        load(broken(tmp_path, lambda g: g["evals"].pop()))


def test_a_file_whose_engine_choices_are_not_stockfish_19_at_250000_nodes_is_refused(
    tmp_path: Path,
) -> None:
    document = json.loads(FILE.read_text())

    assert document["engine"] == ENGINE_NAME and document["node_limit"] == NODE_LIMIT
    for key, value in (("engine", "Stockfish 18"), ("node_limit", 100_000)):
        path = tmp_path / f"{key}.json"
        path.write_text(json.dumps({**document, key: value}))
        with pytest.raises(BenchmarkError, match="Stockfish 19 at 250,000 nodes"):
            load(path)
    absent = {k: v for k, v in document.items() if k != "engine"}
    (tmp_path / "absent.json").write_text(json.dumps(absent))
    with pytest.raises(BenchmarkError, match="cannot be read"):
        load(tmp_path / "absent.json")


def test_each_row_holds_the_eight_moves_before_it_and_replays_to_its_position() -> None:
    found = load(FILE)

    wanted = [
        (g["moves"].split(), half_move)
        for g in GAMES
        for half_move in range(11, len(g["moves"].split()) + 1)
    ]
    assert len(wanted) == len(found.rows["fen"])
    for n, (moves, half_move) in enumerate(wanted):
        history = found.rows["history"][n]
        assert len(history.split()) == 8
        assert (history, found.rows["history_captures"][n]) == history_of(
            moves, half_move
        )
        assert replayed_fen(moves, half_move, history) == found.rows["fen"][n]
    assert any(found.rows["history_captures"])
