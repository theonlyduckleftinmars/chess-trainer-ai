import logging
import sys
from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

import pytest
from rq.timeouts import JobTimeoutException

from app import analysis_job
from app.analysis_job import run
from app.analysis_store import Claimed, GameGone
from app.engine import EngineUnavailable, GameTooSlow, PositionTooSlow
from app.evals import Position
from app.human_moves import HumanPly

USER = uuid4()
GAME = uuid4()
CANARY = "canary-7f3a9"
POSITIONS = [Position(cp=20, best="e2e4"), Position(cp=-18, best="e7e5")]
LINES = [HumanPly(ply=1, buckets=[[("e2e4", 41)]] * 11)]


class FakeStore:
    def __init__(
        self, moves: str | None = "e2e4", gone: bool = False, drawn: bool = False
    ) -> None:
        self.claimed = (
            None
            if moves is None
            else Claimed(moves, drawn, "white", "lichess", "blitz", 1500)
        )
        self.gone = gone
        self.calls: list[tuple[Any, ...]] = []

    def claim(self, user_id: UUID, game_id: UUID) -> Claimed | None:
        self.calls.append(("claim", user_id, game_id))
        return self.claimed

    def save(
        self,
        user_id: UUID,
        game_id: UUID,
        positions: Sequence[Position],
        human_moves: Sequence[HumanPly],
    ) -> None:
        self.calls.append(
            ("save", user_id, game_id, list(positions), list(human_moves))
        )
        if self.gone:
            raise GameGone

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None:
        self.calls.append(("fail", user_id, game_id, code))

    def kinds(self) -> list[str]:
        return [call[0] for call in self.calls]


class FakeEngine:
    def __init__(self, store: FakeStore, error: BaseException | None = None) -> None:
        self.store = store
        self.error = error
        self.asked: list[list[str]] = []
        self.drawn: list[bool] = []

    def __call__(self, moves: Sequence[str], drawn: bool) -> list[Position]:
        self.asked.append(list(moves))
        self.drawn.append(drawn)
        self.store.calls.append(("engine",))
        if self.error is not None:
            raise self.error
        return POSITIONS


class FakeHumanize:
    def __init__(self, store: FakeStore, error: BaseException | None = None) -> None:
        self.store = store
        self.error = error
        self.asked: list[tuple[Claimed, list[Position]]] = []

    def __call__(
        self, claimed: Claimed, positions: Sequence[Position]
    ) -> list[HumanPly]:
        self.asked.append((claimed, list(positions)))
        self.store.calls.append(("humanize",))
        if self.error is not None:
            raise self.error
        return LINES


def do(
    store: FakeStore | None = None,
    error: BaseException | None = None,
    humanize_error: BaseException | None = None,
) -> tuple[FakeStore, FakeEngine]:
    store = store or FakeStore()
    engine = FakeEngine(store, error)
    run(GAME, USER, store, engine, FakeHumanize(store, humanize_error))
    return store, engine


def test_maia_runs_after_the_engine_and_before_the_save_with_what_was_claimed() -> None:
    store = FakeStore(moves="e2e4 e7e5")
    humanize = FakeHumanize(store)

    run(GAME, USER, store, FakeEngine(store), humanize)

    assert store.kinds() == ["claim", "engine", "humanize", "save"]
    assert humanize.asked == [
        (Claimed("e2e4 e7e5", False, "white", "lichess", "blitz", 1500), POSITIONS)
    ]


def test_the_engine_runs_between_the_claim_and_the_save_and_nothing_else_is_open() -> (
    None
):
    store, engine = do(FakeStore(moves="e2e4 e7e5 g1f3"))

    assert store.kinds() == ["claim", "engine", "humanize", "save"]
    assert engine.asked == [["e2e4", "e7e5", "g1f3"]]
    assert store.calls[0] == ("claim", USER, GAME)
    assert store.calls[3] == ("save", USER, GAME, POSITIONS, LINES)


@pytest.mark.parametrize("drawn", [False, True])
def test_the_engine_is_told_whether_the_game_was_a_draw(drawn: bool) -> None:
    _, engine = do(FakeStore(drawn=drawn))

    assert engine.drawn == [drawn]


def test_a_game_that_is_not_queued_is_left_alone() -> None:
    store, engine = do(FakeStore(moves=None))

    assert store.kinds() == ["claim"]
    assert engine.asked == []


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (EngineUnavailable("missing"), "engine_unavailable"),
        (PositionTooSlow(), "position_timed_out"),
        (GameTooSlow(), "game_timed_out"),
        (JobTimeoutException("slow"), "analysis_timed_out"),
    ],
)
def test_an_engine_error_or_a_timeout_becomes_its_code_and_nothing_is_saved(
    error: BaseException, code: str
) -> None:
    store, _ = do(error=error)

    assert store.kinds() == ["claim", "engine", "fail"]
    assert store.calls[-1] == ("fail", USER, GAME, code)


def test_a_timeout_while_maia_runs_fails_the_review_like_any_other_timeout() -> None:
    store, _ = do(humanize_error=JobTimeoutException("slow"))

    assert store.kinds() == ["claim", "engine", "humanize", "fail"]
    assert store.calls[-1] == ("fail", USER, GAME, "analysis_timed_out")


def test_a_game_that_goes_away_while_the_engine_runs_stops_quietly() -> None:
    store, _ = do(FakeStore(gone=True))

    assert store.kinds() == ["claim", "engine", "humanize", "save"]


def test_an_unexpected_error_is_a_general_code_and_the_log_has_no_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        store, _ = do(error=RuntimeError(f"failed for {CANARY}"))

    assert store.calls[-1] == ("fail", USER, GAME, "internal_error")
    assert CANARY not in caplog.text
    assert "analysis failed RuntimeError" in caplog.text


def test_a_database_error_while_saving_is_a_general_code() -> None:
    class Broken(FakeStore):
        def save(self, *args: Any) -> None:
            raise ConnectionError

    store, _ = do(Broken())

    assert store.calls[-1] == ("fail", USER, GAME, "internal_error")


class Closable:
    def __init__(self) -> None:
        self.closed = False

    def dispose(self) -> None:
        self.closed = True


def env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "ENVIRONMENT": "development",
        "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:1/postgres",
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
        "WEB_ORIGIN": "http://localhost:5173",
        "REDIS_URL": "redis://127.0.0.1:1/0",
    }.items():
        monkeypatch.setenv(name, value)


def test_the_queue_entry_builds_everything_from_the_environment_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env(monkeypatch)
    database = Closable()
    store = FakeStore()
    engine = FakeEngine(store)
    monkeypatch.setattr(analysis_job, "Database", lambda url, ca: database)
    monkeypatch.setattr(analysis_job, "AnalysisStore", lambda db: store)
    monkeypatch.setattr(analysis_job, "evaluate_game", engine)
    monkeypatch.setattr(analysis_job, "humanize", FakeHumanize(store))
    logging.getLogger("chess").setLevel(logging.NOTSET)

    analysis_job.analyze_game(str(GAME), str(USER))

    assert logging.getLogger("chess").level == logging.CRITICAL
    assert store.kinds() == ["claim", "engine", "humanize", "save"]
    assert database.closed


def test_the_queue_entry_cleans_up_even_when_the_ids_are_bad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env(monkeypatch)
    database = Closable()
    monkeypatch.setattr(analysis_job, "Database", lambda url, ca: database)

    with pytest.raises(ValueError, match="badly formed"):
        analysis_job.analyze_game("not-a-uuid", str(USER))

    assert database.closed


CLAIMED = Claimed("e2e4 e7e5", False, "black", "chesscom", "rapid", 950)


def test_maia_is_asked_with_the_moves_the_color_the_site_and_the_opponent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import maia

    asked: list[tuple[Any, ...]] = []

    def human_moves(*args: Any) -> list[HumanPly]:
        asked.append(args)
        return LINES

    monkeypatch.setattr(maia, "human_moves", human_moves)

    assert analysis_job.humanize(CLAIMED, POSITIONS) == LINES
    assert asked == [(["e2e4", "e7e5"], POSITIONS, "black", "chesscom", "rapid", 950)]


def test_a_maia_failure_gives_no_lines_and_one_log_line_without_the_message(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from app import maia

    def broken(*args: Any) -> list[HumanPly]:
        raise RuntimeError(f"failed for {CANARY}")

    monkeypatch.setattr(maia, "human_moves", broken)

    with caplog.at_level(logging.DEBUG):
        assert analysis_job.humanize(CLAIMED, POSITIONS) == []

    assert caplog.text.count("maia failed RuntimeError") == 1
    assert CANARY not in caplog.text


def test_a_maia_that_cannot_be_imported_gives_no_lines(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setitem(sys.modules, "app.maia", None)

    with caplog.at_level(logging.DEBUG):
        assert analysis_job.humanize(CLAIMED, POSITIONS) == []

    assert "maia failed ModuleNotFoundError" in caplog.text


def test_a_job_timeout_in_maia_is_not_swallowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import maia

    def slow(*args: Any) -> list[HumanPly]:
        raise JobTimeoutException("slow")

    monkeypatch.setattr(maia, "human_moves", slow)

    with pytest.raises(JobTimeoutException):
        analysis_job.humanize(CLAIMED, POSITIONS)
