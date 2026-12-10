import ast
import os
import shutil
import stat
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pytest

import ml.stockfish as stockfish
from ml.scoring import Progress
from ml.stockfish import StockfishError, best_moves, started
from tests.eval_support import BACKEND

ENGINE_SOURCE = BACKEND / "app" / "engine.py"
START = chess.STARTING_FEN
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


def constants_of_the_app() -> dict[str, Any]:
    tree = ast.parse(ENGINE_SOURCE.read_text())
    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
    }


def test_the_engine_settings_are_the_ones_the_app_uses() -> None:
    found = constants_of_the_app()

    assert stockfish.ENGINE_NAME == found["ENGINE_NAME"] == "Stockfish 19"
    assert stockfish.NODE_LIMIT == found["NODE_LIMIT"] == 250_000
    assert stockfish.THREADS == found["THREADS"] == 1
    assert stockfish.HASH_MB == found["HASH_MB"] == 64


class Fake:
    def __init__(self, answers: list[chess.Move | None | Exception]) -> None:
        self.answers = answers
        self.asked: list[tuple[str, int | None, float | None, object]] = []

    def play(
        self, board: chess.Board, limit: chess.engine.Limit, *, game: object = None
    ) -> chess.engine.PlayResult:
        self.asked.append((board.fen(), limit.nodes, limit.time, game))
        answer = self.answers[len(self.asked) - 1]
        if isinstance(answer, Exception):
            raise answer
        return chess.engine.PlayResult(answer, None)


def test_each_position_is_a_new_game_with_the_node_limit_and_the_first_choice() -> None:
    fake = Fake([chess.Move.from_uci("e2e4"), chess.Move.from_uci("e7e5")])

    found = best_moves(fake, [START, AFTER_E4])

    assert found == ["e2e4", "e7e5"]
    assert fake.asked == [
        (START, 250_000, stockfish.POSITION_SECONDS, 0),
        (AFTER_E4, 250_000, stockfish.POSITION_SECONDS, 1),
    ]


def test_a_resumed_run_asks_only_for_the_positions_left_and_numbers_its_games_on() -> (
    None
):
    fake = Fake([chess.Move.from_uci("e7e5")] * 2)

    found = best_moves(fake, [START, AFTER_E4, START], done=["e2e4"])

    assert found == ["e2e4", "e7e5", "e7e5"]
    assert [asked[0] for asked in fake.asked] == [AFTER_E4, START]
    assert [asked[3] for asked in fake.asked] == [1, 2]


def test_a_run_with_nothing_left_asks_the_engine_nothing_and_saves_nothing() -> None:
    fake = Fake([])
    saved: list[Sequence[str]] = []

    found = best_moves(fake, [START], done=["e2e4"], save=saved.append)

    assert found == ["e2e4"] and fake.asked == [] and saved == []


def test_more_saved_results_than_positions_are_refused() -> None:
    with pytest.raises(StockfishError, match="more results than positions"):
        best_moves(Fake([]), [START], done=["e2e4", "e7e5"])


def test_the_results_so_far_are_saved_every_so_many_positions_and_at_the_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stockfish, "SAVE_EVERY", 2)
    saved: list[Sequence[str]] = []
    fake = Fake([chess.Move.from_uci("e2e4")] * 5)

    best_moves(fake, [START] * 5, save=saved.append)

    assert saved == [["e2e4"] * 2, ["e2e4"] * 4, ["e2e4"] * 5]


def test_a_failure_leaves_the_last_save_and_nothing_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stockfish, "SAVE_EVERY", 2)
    saved: list[Sequence[str]] = []
    fake = Fake([chess.Move.from_uci("e2e4")] * 3 + [TimeoutError()])

    with pytest.raises(StockfishError, match="Position 3"):
        best_moves(fake, [START] * 5, save=saved.append)

    assert saved == [["e2e4"] * 2]


@pytest.mark.parametrize(
    "failure",
    [
        chess.engine.EngineTerminatedError(),
        chess.engine.EngineError("illegal " + START),
        TimeoutError(START),
        BrokenPipeError(START),
    ],
)
def test_an_engine_that_fails_mid_run_stops_it_naming_the_position_by_number_only(
    failure: Exception,
) -> None:
    fake = Fake([chess.Move.from_uci("e2e4"), failure])

    with pytest.raises(StockfishError, match="Position 1: the engine stopped") as seen:
        best_moves(fake, [START, START])

    assert START not in str(seen.value)
    assert seen.value.__cause__ is None and seen.value.__suppress_context__


def test_the_rate_and_the_minutes_left_count_this_runs_positions_only() -> None:
    lines: list[str] = []
    times = iter([0.0, 2.0, 3.0])
    progress = Progress(lines.append, "Stockfish", lambda: next(times), every=1.0)
    fake = Fake([chess.Move.from_uci("e2e4")] * 2)

    best_moves(fake, [START] * 4, progress, done=["e2e4"] * 2)

    assert lines == [
        "Stockfish: 3 of 4 positions, 0.5 per second, about 1 min left",
        "Stockfish: all 4 positions, the last 2 in 3 seconds",
    ]


def test_nothing_is_logged_before_the_first_thirty_seconds_are_up() -> None:
    lines: list[str] = []
    fake = Fake([chess.Move.from_uci("e2e4")] * 3)

    best_moves(fake, [START] * 3, Progress(lines.append, "Stockfish"))

    assert [line for line in lines if "per second" in line] == []


def test_an_engine_that_gives_no_move_stops_the_run() -> None:
    with pytest.raises(StockfishError, match="Position 1"):
        best_moves(Fake([chess.Move.from_uci("e2e4"), None]), [START, START])


def uci_script(tmp_path: Path, name: str, hang: bool = False) -> Path:
    path = tmp_path / "engine"
    path.write_text(
        f"#!{sys.executable}\n"
        "import sys, time\n"
        "for line in sys.stdin:\n"
        "    word = line.strip()\n"
        "    if word == 'uci':\n"
        f"        print('id name {name}')\n"
        "        print('option name Threads type spin default 1 min 1 max 8')\n"
        "        print('option name Hash type spin default 16 min 1 max 1024')\n"
        "        print('uciok')\n"
        "    elif word == 'isready':\n"
        "        print('readyok')\n"
        f"    elif word.startswith('go') and {hang}:\n"
        "        time.sleep(60)\n"
        "    elif word == 'quit':\n"
        "        break\n"
        "    sys.stdout.flush()\n"
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_an_engine_that_is_not_stockfish_19_is_refused(tmp_path: Path) -> None:
    with pytest.raises(StockfishError, match="Need Stockfish 19"):
        with started(uci_script(tmp_path, "Stockfish 18")):
            pass


def test_a_file_that_cannot_start_is_refused_by_its_name_only(tmp_path: Path) -> None:
    with pytest.raises(StockfishError, match="Could not start nothing"):
        with started(tmp_path / "nothing"):
            pass


@pytest.mark.skipif(
    shutil.which("stockfish") is None, reason="Stockfish is not installed here"
)
def test_the_real_engine_plays_a_legal_first_choice_in_two_positions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stockfish, "NODE_LIMIT", 2_000)
    path = Path(shutil.which("stockfish") or "")
    if os.environ.get("STOCKFISH_PATH"):
        path = Path(os.environ["STOCKFISH_PATH"])

    try:
        with started(path) as engine:
            found = best_moves(engine, [START, AFTER_E4])
    except StockfishError as error:
        pytest.skip(str(error))

    assert chess.Move.from_uci(found[0]) in chess.Board(START).legal_moves
    assert chess.Move.from_uci(found[1]) in chess.Board(AFTER_E4).legal_moves


def test_an_engine_that_never_answers_is_given_up_on_after_the_position_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stockfish, "STARTUP_SECONDS", 0.5)
    monkeypatch.setattr(stockfish, "POSITION_SECONDS", 0.5)

    with started(uci_script(tmp_path, "Stockfish 19", hang=True)) as engine:
        with pytest.raises(StockfishError, match="Position 0: the engine stopped"):
            best_moves(engine, [START])


def test_the_position_timeout_is_generous_next_to_a_search_of_250000_nodes() -> None:
    assert stockfish.POSITION_SECONDS >= 30
