import os
import subprocess
import sys
import time
from pathlib import Path

import chess
import pytest

from app.engine import check, evaluate_game, evaluate_position
from app.evals import Position
from tests.benchmark import BenchmarkGame, games

SHORTEST = sorted(games(), key=lambda game: len(game.moves))[:2]
FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]
GONE_SECONDS = 5.0


def is_gone(pid: int) -> bool:
    deadline = time.monotonic() + GONE_SECONDS
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


@pytest.mark.parametrize("game", SHORTEST, ids=lambda g: f"{len(g.moves)}-moves")
def test_the_real_engine_gives_the_saved_evaluations_every_time(
    game: BenchmarkGame,
) -> None:
    assert evaluate_game(game.moves, game.result == "1/2-1/2") == game.evals


def test_the_real_engine_sees_the_mate_fools_mate_allows_and_ends_on_it() -> None:
    positions = evaluate_game(FOOLS_MATE, drawn=False)

    assert positions[3] == Position(mate=-1, best="d8h4")
    assert positions[4] == Position(end="checkmate")
    assert positions[0].best is not None


def test_the_real_engine_searches_one_position_given_with_its_game_and_exits() -> None:
    board = chess.Board()
    for move in FOOLS_MATE[:3]:
        board.push_uci(move)

    assert evaluate_position(board) == Position(mate=-1, best="d8h4")


def test_the_real_engine_passes_the_startup_check() -> None:
    check()


def test_the_real_engine_dies_when_the_process_that_started_it_is_killed() -> None:
    code = (
        "import time\n"
        "from app.engine import started\n"
        "with started() as engine:\n"
        "    print(engine.transport.get_pid(), flush=True)\n"
        "    time.sleep(60)\n"
    )
    parent = subprocess.Popen(  # noqa: S603 - fixed arguments
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert parent.stdout is not None
        pid = int(parent.stdout.readline())
        os.kill(pid, 0)
        parent.kill()
        parent.wait(timeout=10)
        assert is_gone(pid)
    finally:
        parent.kill()
        parent.wait(timeout=10)
        if parent.stdout is not None:
            parent.stdout.close()
