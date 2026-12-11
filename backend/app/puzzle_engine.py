import threading
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

import chess
from fastapi.concurrency import run_in_threadpool

from app.engine import EngineError, evaluate_position
from app.envelope import ApiError
from app.evals import Position
from app.limits import PUZZLE_CHECKS_PER_DAY, PUZZLE_ENGINE_SLOTS
from app.logs import PROBLEMS
from app.puzzle_check import NotChecked
from app.ratelimit import RateLimited, RateLimiter
from app.reviews import day_key, seconds_left

DAY_LIMIT_CODE = "daily_puzzle_check_limit"
DAY_LIMIT_MESSAGE = (
    f"You can have {PUZZLE_CHECKS_PER_DAY} moves checked a day. They start again "
    "tomorrow (UTC). The engine's move and the game's move can still be checked."
)


async def _count(limiter: RateLimiter, user_id: UUID) -> None:
    now = datetime.now(UTC)
    try:
        await limiter.check(
            day_key(user_id, now, "puzzle_checks"),
            PUZZLE_CHECKS_PER_DAY,
            read=False,
            window_seconds=seconds_left(now),
        )
    except RateLimited as refusal:
        raise ApiError(
            429, DAY_LIMIT_CODE, DAY_LIMIT_MESSAGE, headers=refusal.headers
        ) from None


class EngineSlot:
    """Lets at most `PUZZLE_ENGINE_SLOTS` engines run at once in this process. A check
    takes the slot, counts against the user's day, then searches in a thread. The
    request owns the slot until the thread starts, and the thread owns it from then
    until its engine has exited, whatever happens to the request meanwhile.
    """

    def __init__(
        self, search: Callable[[chess.Board], Position] = evaluate_position
    ) -> None:
        self._search = search
        self._free = threading.BoundedSemaphore(PUZZLE_ENGINE_SLOTS)

    async def check(
        self, limiter: RateLimiter, user_id: UUID, board: chess.Board
    ) -> Position | NotChecked:
        if not self._free.acquire(blocking=False):
            return "busy"
        handoff = threading.Lock()
        try:
            await _count(limiter, user_id)
            return await run_in_threadpool(self._run, board, handoff)
        finally:
            if handoff.acquire(blocking=False):
                self._free.release()

    def _run(
        self, board: chess.Board, handoff: threading.Lock
    ) -> Position | NotChecked:
        if not handoff.acquire(blocking=False):
            return "busy"  # the request already left and freed the slot; unread
        try:
            return self._search(board)
        except EngineError as error:
            PROBLEMS.error("puzzle check failed error=%s", error.code)
            return "engine_failed"
        finally:
            self._free.release()
