import logging
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pytest

from app import engine
from app.engine import (
    EngineError,
    EngineUnavailable,
    GameTooSlow,
    PositionTooSlow,
    check,
    evaluate_game,
    find_stockfish,
)
from app.evals import Position
from tests.fake_install import Installed, install_fake

FOOLS_MATE = "f2f3 e7e5 g2g4 d8h4"
STALEMATE = (
    "e2e3 a7a5 d1h5 a8a6 h5a5 h7h5 h2h4 a6h6 a5c7 f7f6 c7d7 e8f7 d7b7 d8d3 b7b8 "
    "d3h7 b8c8 f7g6 c8e6"
)
KINGS_ALONE = (
    "e2e4 e7e5 c2c3 g8e7 d1h5 b7b5 f1b5 c8b7 b5d7 e8d7 h5h7 b7e4 h7g7 e4b1 g7e5 b1a2 "
    "a1a2 h8h2 e5c7 d8c7 a2a7 h2h1 a7a8 h1g1 e1e2 g1c1 a8b8 c7c3 b2c3 c1c3 b8f8 c3g3 "
    "f8f7 g3g2 f7e7 d7e7 e2d3 g2f2 d3c2 f2d2 c2d2"
)
FIFTY_QUIET_MOVES = (
    "e2e4 e7e5 d2d4 d7d6 d1d3 c8f5 d3c4 d8d7 e1e2 f5g6 e2d3 d7c8 c1g5 c8d8 g1h3 f8e7 "
    "d3e3 e8f8 c4b5 d8e8 f1c4 g8f6 c4b3 f6h5 b1d2 g6f5 a1e1 e8d7 e3d3 b8c6 g5e3 f5e6 "
    "d2f1 e6d5 d3d2 a8e8 h3g1 d7f5 e3g5 f5e6 b5e2 c6b8 d2e3 e6f5 g1h3 e7f6 g5h4 f5e6 "
    "h4g5 f8e7 e1b1 e6c8 b1e1 d5c4 g5h6 h5g3 f1d2 b8d7 e2h5 g3e2 h3g1 e2g3 h5g6 c8b8 "
    "e1b1 b8c8 b3a4 g3e2 g6f5 c4d5 d2c4 e8g8 f5g6 e7d8 e3d2 e2g3 g6h5 d7c5 a4c6 c8b8 "
    "d2c3 f6e7 c4b6 c5d3 c6e8 g3f1 b6a8 f1d2 h6e3 d5c4 h5h6 e7h4 h6g6 d8c8 e3h6 d3e1 "
    "e8a4 g8d8 g6h5 d8f8 h6f4 f8e8 b1d1 d2f3"
)
SHUFFLE = "g1f3 g8f6 f3g1 f6g8"
TWICE = f"{SHUFFLE} {SHUFFLE}"
OPENING = "e2e4 e7e5 g1f3 b8c6"
GONE_SECONDS = 5.0
CANARY = "canary-6a1d4"


Install = Callable[..., Installed]


def is_gone(pid: int) -> bool:
    deadline = time.monotonic() + GONE_SECONDS
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Install:
    def make(**changes: Any) -> Installed:
        installed = install_fake(tmp_path, **changes)
        monkeypatch.setenv("STOCKFISH_PATH", str(installed.path))
        return installed

    return make


def test_every_position_is_scored_from_whites_side_with_its_best_move(
    install: Install,
) -> None:
    install(score="cp 30")

    positions = evaluate_game(OPENING.split(), drawn=False)

    assert [p.cp for p in positions] == [30, -30, 30, -30, 30]
    board = chess.Board()
    for position, move in zip(positions, [*OPENING.split(), None], strict=True):
        assert position.best == next(iter(board.legal_moves)).uci()
        if move is not None:
            board.push_uci(move)


def test_a_mate_score_is_positive_when_white_is_the_one_mating(
    install: Install,
) -> None:
    install(score="mate 2")

    positions = evaluate_game(OPENING.split()[:2], drawn=False)

    assert [(p.cp, p.mate) for p in positions] == [(None, 2), (None, -2), (None, 2)]


def test_a_game_that_ends_in_checkmate_has_a_last_position_with_no_score(
    install: Install,
) -> None:
    fake = install()

    positions = evaluate_game(FOOLS_MATE.split(), drawn=False)

    assert len(positions) == 5
    assert positions[-1] == Position(end="checkmate")
    assert all(p.end is None for p in positions[:-1])
    assert len([c for c in fake.lines("commands") if c.startswith("go")]) == 4


def test_a_game_that_ends_in_stalemate_counts_as_a_draw(install: Install) -> None:
    install()

    positions = evaluate_game(STALEMATE.split(), drawn=False)

    assert positions[-1] == Position(end="draw")
    assert len(positions) == len(STALEMATE.split()) + 1


def searches(fake: Installed) -> int:
    return len([c for c in fake.lines("commands") if c.startswith("go")])


@pytest.mark.parametrize("drawn", [False, True])
def test_a_game_that_goes_on_after_a_fivefold_repetition_is_searched_to_the_end(
    install: Install, drawn: bool
) -> None:
    fake = install()
    moves = [*(SHUFFLE.split() * 5), "e2e4", "e7e5"]

    positions = evaluate_game(moves, drawn)

    assert all(p.end is None and p.cp is not None for p in positions)
    assert len(positions) == len(moves) + 1
    assert searches(fake) == len(moves) + 1


@pytest.mark.parametrize(
    ("moves", "drawn", "ending"),
    [
        (FOOLS_MATE, False, "checkmate"),
        (FOOLS_MATE, True, "checkmate"),
        (STALEMATE, False, "draw"),
        (STALEMATE, True, "draw"),
        (KINGS_ALONE, False, "draw"),
        (KINGS_ALONE, True, "draw"),
        (TWICE, True, "draw"),
        (TWICE, False, None),
        (FIFTY_QUIET_MOVES, True, "draw"),
        (FIFTY_QUIET_MOVES, False, None),
    ],
    ids=[
        "mate-decisive",
        "mate-drawn",
        "stalemate-decisive",
        "stalemate-drawn",
        "kings-alone-decisive",
        "kings-alone-drawn",
        "threefold-drawn",
        "threefold-decisive",
        "fifty-drawn",
        "fifty-decisive",
    ],
)
def test_only_the_last_position_can_end_a_game_and_repetition_needs_a_draw(
    install: Install, moves: str, drawn: bool, ending: str | None
) -> None:
    fake = install()

    positions = evaluate_game(moves.split(), drawn)

    assert len(positions) == len(moves.split()) + 1
    assert all(p.end is None for p in positions[:-1])
    assert positions[-1].end == ending
    assert searches(fake) == len(positions) - (ending is not None)


def test_a_game_with_no_moves_is_one_position(install: Install) -> None:
    install()

    assert len(evaluate_game([], drawn=False)) == 1


def test_one_process_searches_every_position_with_the_pinned_settings(
    install: Install,
) -> None:
    fake = install()

    evaluate_game(OPENING.split(), drawn=False)

    commands = fake.lines("commands")
    assert len(fake.pids()) == 1
    assert "setoption name Threads value 1" in commands
    assert "setoption name Hash value 64" in commands
    searches = [c for c in commands if c.startswith("go")]
    assert searches == ["go nodes 250000"] * 5
    assert sum(c == "ucinewgame" for c in commands) == 1
    assert is_gone(fake.pids()[0])


def test_the_engine_gets_no_environment_variables(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install()
    monkeypatch.setenv("DATABASE_URL", CANARY)

    evaluate_game(OPENING.split()[:1], drawn=False)

    assert CANARY not in fake.directory.joinpath("env.log").read_text()
    assert "DATABASE_URL" not in fake.lines("env")[0]


@pytest.mark.parametrize("name", ["Stockfish 18", "Stockfish 19.1", "stockfish 19", ""])
def test_any_engine_but_stockfish_19_is_refused_and_not_left_running(
    install: Install, name: str
) -> None:
    fake = install(name=name)

    with pytest.raises(EngineUnavailable, match="Stockfish 19"):
        evaluate_game(OPENING.split(), drawn=False)

    assert not [c for c in fake.lines("commands") if c.startswith("go")]
    assert is_gone(fake.pids()[0])


def test_the_check_at_startup_refuses_a_wrong_version_and_accepts_the_right_one(
    install: Install,
) -> None:
    fake = install(name="Stockfish 18")
    with pytest.raises(EngineUnavailable):
        check()

    fake = install()
    check()

    assert is_gone(fake.pids()[0])


def test_an_engine_that_cannot_be_set_up_is_reported_as_unavailable(
    install: Install,
) -> None:
    fake = install(options=False)

    with pytest.raises(EngineUnavailable, match="set up"):
        evaluate_game(OPENING.split(), drawn=False)

    assert is_gone(fake.pids()[0])


def test_an_answer_with_no_score_fails_the_review(install: Install) -> None:
    fake = install(score=None)

    with pytest.raises(EngineError, match="no score"):
        evaluate_game(OPENING.split(), drawn=False)

    assert is_gone(fake.pids()[0])


def test_a_game_with_no_time_left_is_not_searched_at_all(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install()
    monkeypatch.setattr(engine, "GAME_SECONDS", 0)

    with pytest.raises(GameTooSlow):
        evaluate_game(OPENING.split(), drawn=False)

    assert not [c for c in fake.lines("commands") if c.startswith("go")]
    assert is_gone(fake.pids()[0])


def test_a_missing_binary_is_reported_with_where_it_looked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STOCKFISH_PATH", "/nonexistent/stockfish")

    with pytest.raises(EngineUnavailable, match="/nonexistent/stockfish"):
        evaluate_game(OPENING.split(), drawn=False)


def test_a_file_that_is_not_an_engine_is_reported_as_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = tmp_path / "stockfish"
    broken.write_text("#!/bin/sh\nexit 1\n")
    broken.chmod(0o700)
    monkeypatch.setenv("STOCKFISH_PATH", str(broken))

    with pytest.raises(EngineUnavailable):
        evaluate_game(OPENING.split(), drawn=False)


def test_a_file_that_cannot_be_run_is_reported_as_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "stockfish"
    plain.write_text("not a program")
    monkeypatch.setenv("STOCKFISH_PATH", str(plain))
    monkeypatch.setattr(shutil, "which", lambda command: command)

    with pytest.raises(EngineUnavailable):
        evaluate_game(OPENING.split(), drawn=False)


def test_stockfish_on_the_path_is_the_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = tmp_path / "stockfish"
    fake.touch(mode=0o700)
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))

    assert find_stockfish() == str(fake)


def test_an_engine_that_dies_in_the_middle_fails_the_review_and_leaves_nothing(
    install: Install,
) -> None:
    fake = install(die_on_search=3)

    with pytest.raises(EngineError) as failed:
        evaluate_game(OPENING.split(), drawn=False)

    assert failed.value.code == "engine_failed"
    assert is_gone(fake.pids()[0])


def test_a_position_that_runs_past_its_cap_fails_and_the_engine_is_killed(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install(go_seconds=30)
    monkeypatch.setattr(engine, "POSITION_SECONDS", 0.5)
    started = time.monotonic()

    with pytest.raises(PositionTooSlow) as failed:
        evaluate_game(OPENING.split(), drawn=False)

    assert failed.value.code == "position_timed_out"
    assert time.monotonic() - started < 10
    assert is_gone(fake.pids()[0])


def test_a_game_that_runs_past_its_cap_fails_even_when_every_position_is_fast(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install(go_seconds=0.3)
    monkeypatch.setattr(engine, "GAME_SECONDS", 1.0)

    with pytest.raises(GameTooSlow) as failed:
        evaluate_game((OPENING + " " + OPENING).split(), drawn=False)

    assert failed.value.code == "game_timed_out"
    assert len([c for c in fake.lines("commands") if c.startswith("go")]) < 8
    assert is_gone(fake.pids()[0])


def test_the_game_cap_also_stops_a_position_that_would_outlast_it(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(go_seconds=30)
    monkeypatch.setattr(engine, "GAME_SECONDS", 1.5)
    monkeypatch.setattr(engine, "POSITION_SECONDS", 10.0)

    with pytest.raises(GameTooSlow):
        evaluate_game(OPENING.split(), drawn=False)


def test_an_illegal_move_stops_the_review_and_leaves_nothing_running(
    install: Install,
) -> None:
    fake = install()

    with pytest.raises(ValueError, match="e2e5"):
        evaluate_game(["e2e4", "e2e5"], drawn=False)

    assert is_gone(fake.pids()[0])


class Interrupted(BaseException):
    pass


def test_the_engine_is_gone_whatever_stops_the_job(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install()
    search = engine._search  # noqa: SLF001

    def stop_job(*args: Any) -> Position:
        search(*args)
        raise Interrupted

    monkeypatch.setattr(engine, "_search", stop_job)

    with pytest.raises(Interrupted):
        evaluate_game(OPENING.split(), drawn=False)

    assert is_gone(fake.pids()[0])


def test_an_engine_that_will_not_exit_is_logged(
    install: Install, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    install()
    close = chess.engine.SimpleEngine.close
    opened: list[chess.engine.SimpleEngine] = []

    def lazy_close(self: chess.engine.SimpleEngine) -> None:
        opened.append(self)

    monkeypatch.setattr(chess.engine.SimpleEngine, "close", lazy_close)
    monkeypatch.setattr(engine, "EXIT_WAIT_SECONDS", 0.1)
    caplog.set_level(logging.ERROR, logger="app.problems")

    evaluate_game([], drawn=False)

    assert "engine process did not exit" in caplog.text
    close(opened[0])


def test_the_engine_dies_with_the_process_that_started_it(install: Install) -> None:
    fake = install()
    code = (
        "import time\n"
        "from app.engine import started\n"
        "with started():\n"
        "    print('ready', flush=True)\n"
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
        assert parent.stdout.readline().strip() == "ready"
        [pid] = fake.pids()
        parent.kill()
        parent.wait(timeout=10)
        assert is_gone(pid)
    finally:
        parent.kill()
        parent.wait(timeout=10)
        if parent.stdout is not None:
            parent.stdout.close()
