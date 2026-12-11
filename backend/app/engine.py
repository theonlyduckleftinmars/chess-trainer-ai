import contextlib
import os
import shutil
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import chess
import chess.engine

from app.evals import Position
from app.logs import PROBLEMS

STOCKFISH_PATH_ENV = "STOCKFISH_PATH"
ENGINE_NAME = "Stockfish 19"
NODE_LIMIT = 250_000
THREADS = 1
HASH_MB = 64
POSITION_SECONDS = 10.0
GAME_SECONDS = 15 * 60.0
STARTUP_SECONDS = 10.0
EXIT_WAIT_SECONDS = 5.0


class EngineError(Exception):
    code = "engine_failed"


class EngineUnavailable(EngineError):
    code = "engine_unavailable"


class PositionTooSlow(EngineError):
    code = "position_timed_out"


class GameTooSlow(EngineError):
    code = "game_timed_out"


def find_stockfish() -> str:
    command = os.environ.get(STOCKFISH_PATH_ENV) or "stockfish"
    path = shutil.which(command)
    if path is None:
        raise EngineUnavailable(
            f"Stockfish not found at '{command}'. "
            f"Install it or set {STOCKFISH_PATH_ENV} to the binary's path."
        )
    return path


def _close(simple: chess.engine.SimpleEngine) -> None:
    simple.close()
    try:
        simple.returncode.result(timeout=EXIT_WAIT_SECONDS)
    except TimeoutError:
        PROBLEMS.error("engine process did not exit")


def _prepare(simple: chess.engine.SimpleEngine) -> None:
    try:
        name = simple.id.get("name")
        if name != ENGINE_NAME:
            raise EngineUnavailable(f"Need {ENGINE_NAME}, but the engine is {name!r}.")
        simple.configure({"Threads": THREADS, "Hash": HASH_MB})
    except (chess.engine.EngineError, TimeoutError) as error:
        raise EngineUnavailable(f"Could not set up {ENGINE_NAME}.") from error


@contextmanager
def started() -> Iterator[chess.engine.SimpleEngine]:
    path = find_stockfish()
    try:
        # Stockfish needs nothing from the environment, which holds our secrets
        simple = chess.engine.SimpleEngine.popen_uci(
            path, timeout=STARTUP_SECONDS, env={}
        )
    except (OSError, chess.engine.EngineError, TimeoutError) as error:
        raise EngineUnavailable(f"Could not start {path}.") from error
    try:
        _prepare(simple)
        yield simple
    finally:
        _close(simple)


def check() -> None:
    with started():
        pass


def _search(
    simple: chess.engine.SimpleEngine,
    board: chess.Board,
    seconds: float,
    too_slow: type[EngineError],
) -> Position:
    expired = threading.Event()

    def kill() -> None:
        expired.set()
        with contextlib.suppress(RuntimeError):
            simple.protocol.loop.call_soon_threadsafe(simple.transport.kill)

    watchdog = threading.Timer(seconds, kill)
    watchdog.start()
    try:
        info = simple.analyse(board, chess.engine.Limit(nodes=NODE_LIMIT))
    except (chess.engine.EngineError, OSError, TimeoutError) as error:
        if expired.is_set():
            raise too_slow from None
        raise EngineError("The engine stopped answering.") from error
    finally:
        watchdog.cancel()
    score, line = info.get("score"), info.get("pv")
    if score is None or not line:
        raise EngineError("The engine gave no score or move.")
    white = score.white()
    return Position(cp=white.score(), mate=white.mate(), best=line[0].uci())


def _evaluate(
    simple: chess.engine.SimpleEngine, board: chess.Board, deadline: float
) -> Position:
    left = deadline - time.monotonic()
    if left <= 0:
        raise GameTooSlow
    if left < POSITION_SECONDS:
        return _search(simple, board, left, GameTooSlow)
    return _search(simple, board, POSITION_SECONDS, PositionTooSlow)


def _ending(board: chess.Board, drawn: bool) -> Position | None:
    if board.is_checkmate():
        return Position(end="checkmate")
    stuck = board.is_stalemate() or board.is_insufficient_material()
    claimed = drawn and (board.is_repetition(3) or board.is_fifty_moves())
    return Position(end="draw") if stuck or claimed else None


def evaluate_position(board: chess.Board) -> Position:
    """One position, searched with a fresh engine that ends before this returns. The
    board's move stack goes to the engine, so it sees repetitions the way a review does.
    """
    with started() as simple:
        return _search(simple, board, POSITION_SECONDS, PositionTooSlow)


def evaluate_game(moves: Sequence[str], drawn: bool) -> list[Position]:
    """Every position of the game, from the start. Only the last one can be an ending.
    A repetition or the fifty-move rule is one only if the game was a draw, because a
    game can go on past a repetition.
    """
    deadline = time.monotonic() + GAME_SECONDS
    board = chess.Board()
    positions: list[Position] = []
    with started() as simple:
        for move in moves:
            positions.append(_evaluate(simple, board, deadline))
            board.push_uci(move)
        positions.append(_ending(board, drawn) or _evaluate(simple, board, deadline))
    return positions
