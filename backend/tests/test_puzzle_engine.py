import asyncio
import logging
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

import chess
import chess.engine
import pytest
from fastapi.testclient import TestClient

from app import engine, puzzle_engine
from app.engine import EngineUnavailable, PositionTooSlow
from app.envelope import ApiError
from app.evals import Position
from app.limits import PUZZLE_CHECKS_PER_DAY
from app.puzzle_engine import DAY_LIMIT_CODE, EngineSlot
from app.ratelimit import LimiterUnavailable, RateLimiter
from tests.fake_install import Installed, install_fake
from tests.support import FakeCounter, build_app, settings_for

FOUND = Position(cp=10, best="e2e4")
GAME = "f2f3 e7e5 g2g4".split()
WAIT_SECONDS = 5.0
CANARY = "canary-9b4e2"


def board_of(moves: list[str]) -> chess.Board:
    board = chess.Board()
    for move in moves:
        board.push_uci(move)
    return board


def check(
    slot: EngineSlot,
    counter: FakeCounter,
    user_id: UUID | None = None,
    board: chess.Board | None = None,
) -> Position | str:
    return asyncio.run(
        slot.check(RateLimiter(counter), user_id or uuid4(), board or chess.Board())
    )


def key_of(counter: FakeCounter) -> str:
    [key] = {call for call in counter.calls if call.startswith("rl:")}
    return key


class Held:
    """A search that waits for `release`, to hold the slot while the test looks."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()
        self.ended = threading.Event()

    def __call__(self, board: chess.Board) -> Position:
        self.started.set()
        try:
            assert self.release.wait(WAIT_SECONDS)
            return FOUND
        finally:
            self.ended.set()


class Recorded:
    def __init__(self) -> None:
        self.boards: list[chess.Board] = []

    def __call__(self, board: chess.Board) -> Position:
        self.boards.append(board)
        return FOUND


def free_soon(slot: EngineSlot, counter: FakeCounter) -> bool:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if check(slot, counter) != "busy":
            return True
        time.sleep(0.02)
    return False


def test_a_check_takes_the_slot_counts_the_user_s_day_then_searches() -> None:
    counter = FakeCounter()
    user_id = uuid4()
    boards: list[chess.Board] = []

    def search(board: chess.Board) -> Position:
        counter.calls.append("search")
        boards.append(board)
        return FOUND

    asked = board_of(GAME)
    found = check(EngineSlot(search), counter, user_id, asked)

    assert found == FOUND
    assert boards == [asked]
    assert counter.calls[0].startswith(f"rl:user:{user_id}:puzzle_checks:")
    assert counter.calls[1:] == ["search"]


def test_the_day_count_ends_at_midnight_utc() -> None:
    counter = FakeCounter()

    check(EngineSlot(lambda board: FOUND), counter)

    _, expires = counter.cells[key_of(counter)]
    assert 0 < expires - counter.now() <= 24 * 60 * 60


def test_a_second_check_while_one_runs_is_busy_and_counts_and_searches_nothing() -> (
    None
):
    held, counter, searches = Held(), FakeCounter(), []

    def search(board: chess.Board) -> Position:
        searches.append(board)
        return held(board)

    slot = EngineSlot(search)
    first: list[Position | str] = []
    thread = threading.Thread(target=lambda: first.append(check(slot, counter)))
    thread.start()
    assert held.started.wait(WAIT_SECONDS)

    second = check(slot, counter)
    held.release.set()
    thread.join(WAIT_SECONDS)

    assert second == "busy"
    assert first == [FOUND]
    assert len(searches) == 1
    assert len(counter.calls) == 1
    assert check(slot, counter) == FOUND


@pytest.mark.parametrize(
    "failure", [PositionTooSlow, EngineUnavailable("no engine")], ids=["slow", "gone"]
)
def test_an_engine_failure_is_not_checked_still_counted_and_frees_the_slot(
    failure: Exception | type[Exception], caplog: pytest.LogCaptureFixture
) -> None:
    counter = FakeCounter()
    attempts = 0

    def search(board: chess.Board) -> Position:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise failure
        return FOUND

    slot = EngineSlot(search)
    with caplog.at_level(logging.ERROR, logger="app.problems"):
        failed = check(slot, counter, board=board_of(GAME))

    assert failed == "engine_failed"
    assert counter.cells[key_of(counter)][0] == 1
    [line] = [r.getMessage() for r in caplog.records if r.name == "app.problems"]
    assert line in (
        "puzzle check failed error=position_timed_out",
        "puzzle check failed error=engine_unavailable",
    )
    assert check(slot, counter) == FOUND


def test_an_error_nobody_expected_shows_and_still_frees_the_slot() -> None:
    counter = FakeCounter()
    calls = 0

    def search(board: chess.Board) -> Position:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError(CANARY)
        return FOUND

    slot = EngineSlot(search)

    with pytest.raises(RuntimeError, match=CANARY):
        check(slot, counter)

    assert check(slot, counter) == FOUND


def test_the_hundredth_check_of_the_day_searches_and_the_next_is_a_429() -> None:
    counter, user_id, searches = FakeCounter(), uuid4(), []

    def search(board: chess.Board) -> Position:
        searches.append(board)
        return FOUND

    slot = EngineSlot(search)
    for _ in range(PUZZLE_CHECKS_PER_DAY):
        assert check(slot, counter, user_id) == FOUND

    with pytest.raises(ApiError) as refused:
        check(slot, counter, user_id)

    assert len(searches) == PUZZLE_CHECKS_PER_DAY
    assert refused.value.status_code == 429
    assert refused.value.code == DAY_LIMIT_CODE
    assert 0 < int(refused.value.headers["Retry-After"]) <= 24 * 60 * 60
    assert "100" in refused.value.message
    assert check(slot, counter, uuid4()) == FOUND


def test_a_refused_day_count_searches_nothing_and_frees_the_slot() -> None:
    counter, search = FakeCounter(), Recorded()
    slot = EngineSlot(search)
    user_id = uuid4()
    check(slot, counter, user_id)
    counter.cells[key_of(counter)] = (PUZZLE_CHECKS_PER_DAY, counter.now() + 60)
    search.boards.clear()

    with pytest.raises(ApiError):
        check(slot, counter, user_id)

    assert search.boards == []
    assert check(slot, counter, uuid4()) == FOUND


def test_when_the_limiter_is_down_nothing_is_searched_and_the_slot_is_freed() -> None:
    counter, search = FakeCounter(), Recorded()
    counter.failure = ConnectionError("redis is down")
    slot = EngineSlot(search)

    with pytest.raises(LimiterUnavailable):
        check(slot, counter)

    counter.failure = None
    assert search.boards == []
    assert check(slot, counter) == FOUND


def test_a_request_cancelled_while_counting_frees_the_slot() -> None:
    class Stuck(FakeCounter):
        async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
            await asyncio.sleep(WAIT_SECONDS)
            return 1, 1

    async def run() -> None:
        slot = EngineSlot(lambda board: FOUND)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(
                slot.check(RateLimiter(Stuck()), uuid4(), chess.Board()), 0.05
            )
        found = await slot.check(RateLimiter(FakeCounter()), uuid4(), chess.Board())
        assert found == FOUND

    asyncio.run(run())


def cancel_before_the_thread_starts(
    slot: EngineSlot, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], object]:
    """Cancels a check right after its day count, and returns the thread's work, which
    the pool may still run later.
    """
    queued: list[Callable[[], object]] = []

    async def cancelled(func: Callable[..., object], *args: object) -> object:
        queued.append(lambda: func(*args))
        raise asyncio.CancelledError

    async def run() -> None:
        with monkeypatch.context() as patched:
            patched.setattr(puzzle_engine, "run_in_threadpool", cancelled)
            with pytest.raises(asyncio.CancelledError):
                await slot.check(RateLimiter(FakeCounter()), uuid4(), chess.Board())

    asyncio.run(run())
    [late] = queued
    return late


def test_a_request_cancelled_before_its_thread_starts_frees_the_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = EngineSlot(lambda board: FOUND)

    cancel_before_the_thread_starts(slot, monkeypatch)

    assert check(slot, FakeCounter()) == FOUND


def test_a_thread_that_starts_after_its_request_left_searches_and_frees_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held, counter = Held(), FakeCounter()
    slot = EngineSlot(held)
    late = cancel_before_the_thread_starts(slot, monkeypatch)
    running: list[Position | str] = []
    thread = threading.Thread(target=lambda: running.append(check(slot, counter)))
    thread.start()
    assert held.started.wait(WAIT_SECONDS)
    held.started.clear()

    late()

    assert not held.started.is_set()
    assert check(slot, counter) == "busy"
    held.release.set()
    thread.join(WAIT_SECONDS)
    assert running == [FOUND]
    assert check(slot, counter) == FOUND


def test_a_request_cancelled_while_searching_keeps_the_slot_until_the_search_ends() -> (
    None
):
    held, counter = Held(), FakeCounter()
    slot = EngineSlot(held)

    async def run() -> None:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(
                slot.check(RateLimiter(counter), uuid4(), chess.Board()), 0.3
            )

    thread = threading.Thread(target=lambda: asyncio.run(run()))
    thread.start()
    assert held.started.wait(WAIT_SECONDS)
    thread.join(WAIT_SECONDS)

    assert not held.ended.is_set()
    assert check(slot, counter) == "busy"
    held.release.set()
    assert free_soon(slot, counter)


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Installed]:
    def make(**changes: object) -> Installed:
        installed = install_fake(tmp_path, **changes)
        monkeypatch.setenv("STOCKFISH_PATH", str(installed.path))
        return installed

    return make


def is_gone(pid: int) -> bool:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_the_engine_gets_the_whole_game_with_the_pinned_settings_and_is_gone_after(
    fake: Callable[..., Installed],
) -> None:
    installed = fake(score="cp 30")
    counter = FakeCounter()

    found = check(EngineSlot(), counter, board=board_of(GAME))

    assert isinstance(found, Position)
    assert found.cp == -30
    [pid] = installed.pids()
    assert is_gone(pid)
    commands = installed.lines("commands")
    assert "position startpos moves f2f3 e7e5 g2g4" in commands
    assert "setoption name Threads value 1" in commands
    assert "setoption name Hash value 64" in commands
    assert len([c for c in commands if c.startswith("go")]) == 1


def test_the_slot_stays_taken_until_the_engine_process_has_exited(
    fake: Callable[..., Installed], tmp_path: Path
) -> None:
    gate = tmp_path / "gate"
    gate.touch()
    installed = fake(gate=str(gate))
    counter, slot = FakeCounter(), EngineSlot()
    first: list[Position | str] = []
    thread = threading.Thread(target=lambda: first.append(check(slot, counter)))
    thread.start()
    deadline = time.monotonic() + WAIT_SECONDS
    while not installed.pids() and time.monotonic() < deadline:
        time.sleep(0.02)
    [pid] = installed.pids()

    assert check(slot, counter) == "busy"
    os.kill(pid, 0)
    gate.unlink()
    thread.join(WAIT_SECONDS)

    assert isinstance(first[0], Position)
    assert is_gone(pid)
    assert isinstance(check(slot, counter), Position)


@pytest.mark.parametrize("how", ["dies", "too_slow"])
def test_an_engine_that_dies_or_runs_past_its_cap_is_not_checked_and_leaves_nothing(
    fake: Callable[..., Installed],
    monkeypatch: pytest.MonkeyPatch,
    how: str,
) -> None:
    changes = {"die_on_search": 1} if how == "dies" else {"go_seconds": 30}
    installed = fake(**changes)
    monkeypatch.setattr(engine, "POSITION_SECONDS", 0.5)
    counter, slot = FakeCounter(), EngineSlot()

    started = time.monotonic()
    found = check(slot, counter)

    assert found == "engine_failed"
    assert time.monotonic() - started < 10
    [pid] = installed.pids()
    assert is_gone(pid)
    assert counter.cells[key_of(counter)][0] == 1
    fake(go_seconds=0)
    assert isinstance(check(slot, counter), Position)


def test_a_cancelled_request_leaves_the_engine_running_to_its_end_and_then_nothing(
    fake: Callable[..., Installed], tmp_path: Path
) -> None:
    gate = tmp_path / "gate"
    gate.touch()
    installed = fake(gate=str(gate))
    counter, slot = FakeCounter(), EngineSlot()

    async def run() -> None:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(
                slot.check(RateLimiter(counter), uuid4(), chess.Board()), 0.5
            )

    asker = threading.Thread(target=lambda: asyncio.run(run()))
    asker.start()
    asker.join(WAIT_SECONDS)
    [pid] = installed.pids()

    os.kill(pid, 0)
    assert check(slot, counter) == "busy"
    gate.unlink()
    assert is_gone(pid)
    assert free_soon(slot, counter)


def test_creating_and_starting_the_app_never_starts_an_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the API started an engine")

    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", refuse)
    app = build_app(settings_for("http://127.0.0.1:1"), FakeCounter())

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
