import json
import logging
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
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

FOOLS_MATE = "f2f3 e7e5 g2g4 d8h4"
STALEMATE = (
    "e2e3 a7a5 d1h5 a8a6 h5a5 h7h5 h2h4 a6h6 a5c7 f7f6 c7d7 e8f7 d7b7 d8d3 b7b8 "
    "d3h7 b8c8 f7g6 c8e6"
)
OPENING = "e2e4 e7e5 g1f3 b8c6"
FAKE = Path(__file__).with_name("fake_engine.py")
GONE_SECONDS = 5.0
CANARY = "canary-6a1d4"


@dataclass(frozen=True)
class Installed:
    directory: Path

    def lines(self, name: str) -> list[str]:
        path = self.directory / f"{name}.log"
        return path.read_text().splitlines() if path.exists() else []

    def pids(self) -> list[int]:
        return [int(line) for line in self.lines("pids")]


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
        names = ("pids", "env", "commands")
        config = {
            "name": "Stockfish 19",
            "score": "cp 30",
            "options": True,
            "go_seconds": 0,
            "die_on_search": 0,
            **{name: str(tmp_path / f"{name}.log") for name in names},
            **changes,
        }
        (tmp_path / "config.json").write_text(json.dumps(config))
        wrapper = tmp_path / "stockfish"
        config_path = tmp_path / "config.json"
        wrapper.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "{config_path}"\n'
        )
        wrapper.chmod(0o700)
        monkeypatch.setenv("STOCKFISH_PATH", str(wrapper))
        return Installed(tmp_path)

    return make


def test_every_position_is_scored_from_whites_side_with_its_best_move(
    install: Install,
) -> None:
    install(score="cp 30")

    positions = evaluate_game(OPENING.split())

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

    positions = evaluate_game(OPENING.split()[:2])

    assert [(p.cp, p.mate) for p in positions] == [(None, 2), (None, -2), (None, 2)]


def test_a_game_that_ends_in_checkmate_has_a_last_position_with_no_score(
    install: Install,
) -> None:
    fake = install()

    positions = evaluate_game(FOOLS_MATE.split())

    assert len(positions) == 5
    assert positions[-1] == Position(end="checkmate")
    assert all(p.end is None for p in positions[:-1])
    assert len([c for c in fake.lines("commands") if c.startswith("go")]) == 4


def test_a_game_that_ends_in_stalemate_counts_as_a_draw(install: Install) -> None:
    install()

    positions = evaluate_game(STALEMATE.split())

    assert positions[-1] == Position(end="draw")
    assert len(positions) == len(STALEMATE.split()) + 1


def test_a_game_with_no_moves_is_one_position(install: Install) -> None:
    install()

    assert len(evaluate_game([])) == 1


def test_one_process_searches_every_position_with_the_pinned_settings(
    install: Install,
) -> None:
    fake = install()

    evaluate_game(OPENING.split())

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

    evaluate_game(OPENING.split()[:1])

    assert CANARY not in fake.directory.joinpath("env.log").read_text()
    assert "DATABASE_URL" not in fake.lines("env")[0]


@pytest.mark.parametrize("name", ["Stockfish 18", "Stockfish 19.1", "stockfish 19", ""])
def test_any_engine_but_stockfish_19_is_refused_and_not_left_running(
    install: Install, name: str
) -> None:
    fake = install(name=name)

    with pytest.raises(EngineUnavailable, match="Stockfish 19"):
        evaluate_game(OPENING.split())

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
        evaluate_game(OPENING.split())

    assert is_gone(fake.pids()[0])


def test_an_answer_with_no_score_fails_the_review(install: Install) -> None:
    fake = install(score=None)

    with pytest.raises(EngineError, match="no score"):
        evaluate_game(OPENING.split())

    assert is_gone(fake.pids()[0])


def test_a_game_with_no_time_left_is_not_searched_at_all(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install()
    monkeypatch.setattr(engine, "GAME_SECONDS", 0)

    with pytest.raises(GameTooSlow):
        evaluate_game(OPENING.split())

    assert not [c for c in fake.lines("commands") if c.startswith("go")]
    assert is_gone(fake.pids()[0])


def test_a_missing_binary_is_reported_with_where_it_looked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STOCKFISH_PATH", "/nonexistent/stockfish")

    with pytest.raises(EngineUnavailable, match="/nonexistent/stockfish"):
        evaluate_game(OPENING.split())


def test_a_file_that_is_not_an_engine_is_reported_as_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = tmp_path / "stockfish"
    broken.write_text("#!/bin/sh\nexit 1\n")
    broken.chmod(0o700)
    monkeypatch.setenv("STOCKFISH_PATH", str(broken))

    with pytest.raises(EngineUnavailable):
        evaluate_game(OPENING.split())


def test_a_file_that_cannot_be_run_is_reported_as_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "stockfish"
    plain.write_text("not a program")
    monkeypatch.setenv("STOCKFISH_PATH", str(plain))
    monkeypatch.setattr(shutil, "which", lambda command: command)

    with pytest.raises(EngineUnavailable):
        evaluate_game(OPENING.split())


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
        evaluate_game(OPENING.split())

    assert failed.value.code == "engine_failed"
    assert is_gone(fake.pids()[0])


def test_a_position_that_runs_past_its_cap_fails_and_the_engine_is_killed(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install(go_seconds=30)
    monkeypatch.setattr(engine, "POSITION_SECONDS", 0.5)
    started = time.monotonic()

    with pytest.raises(PositionTooSlow) as failed:
        evaluate_game(OPENING.split())

    assert failed.value.code == "position_timed_out"
    assert time.monotonic() - started < 10
    assert is_gone(fake.pids()[0])


def test_a_game_that_runs_past_its_cap_fails_even_when_every_position_is_fast(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = install(go_seconds=0.3)
    monkeypatch.setattr(engine, "GAME_SECONDS", 1.0)

    with pytest.raises(GameTooSlow) as failed:
        evaluate_game((OPENING + " " + OPENING).split())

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
        evaluate_game(OPENING.split())


def test_an_illegal_move_stops_the_review_and_leaves_nothing_running(
    install: Install,
) -> None:
    fake = install()

    with pytest.raises(ValueError, match="e2e5"):
        evaluate_game(["e2e4", "e2e5"])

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
        evaluate_game(OPENING.split())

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

    evaluate_game([])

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
