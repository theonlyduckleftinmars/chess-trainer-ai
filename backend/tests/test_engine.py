from pathlib import Path

import chess.engine
import pytest

from app.engine import EngineNotFoundError, evaluate, find_stockfish

BACK_RANK_MATE_IN_ONE = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
STARTING_POSITION = chess.STARTING_FEN
CHECKMATED_POSITION = "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1"


def test_finds_mate_in_one() -> None:
    result = evaluate(BACK_RANK_MATE_IN_ONE)

    assert result.best_move == "a1a8"
    assert result.mate_in == 1
    assert result.centipawns is None


def test_scores_a_quiet_position_in_centipawns() -> None:
    result = evaluate(STARTING_POSITION, depth=8)

    assert result.mate_in is None
    assert result.centipawns is not None
    assert abs(result.centipawns) < 100


def test_rejects_an_invalid_fen() -> None:
    with pytest.raises(ValueError, match="FEN"):
        evaluate("not a fen")


def test_rejects_an_impossible_position() -> None:
    with pytest.raises(ValueError, match="legal"):
        evaluate("8/8/8/8/8/8/8/8 w - - 0 1")


def test_rejects_a_finished_game() -> None:
    with pytest.raises(ValueError, match="over"):
        evaluate(CHECKMATED_POSITION)


def test_reports_a_missing_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STOCKFISH_PATH", "/nonexistent/stockfish")

    with pytest.raises(EngineNotFoundError, match="/nonexistent/stockfish"):
        find_stockfish()


def test_falls_back_to_stockfish_on_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = tmp_path / "stockfish"
    fake.touch(mode=0o700)
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))

    assert find_stockfish() == str(fake)


def test_closes_the_engine_after_evaluating(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[chess.engine.SimpleEngine] = []
    popen_uci = chess.engine.SimpleEngine.popen_uci

    def recording_popen(command: str) -> chess.engine.SimpleEngine:
        engine = popen_uci(command)
        opened.append(engine)
        return engine

    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", recording_popen)

    evaluate(BACK_RANK_MATE_IN_ONE, depth=4)

    assert len(opened) == 1
    opened[0].returncode.result(timeout=5)
