import contextlib
import itertools
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Protocol

import chess
import chess.engine

ENGINE_NAME = "Stockfish 19"
NODE_LIMIT = 250_000
THREADS = 1
HASH_MB = 64
STARTUP_SECONDS = 10.0
POSITION_SECONDS = 30.0
LOG_EVERY = 500


class StockfishError(Exception):
    pass


class Player(Protocol):
    def play(
        self, board: chess.Board, limit: chess.engine.Limit, *, game: object = None
    ) -> chess.engine.PlayResult: ...


@contextlib.contextmanager
def started(path: Path) -> Iterator[Player]:
    """Stockfish 19 with D27's settings: 250,000 nodes, one thread, 64 MB of hash. It
    gets no environment, which on Colab holds nothing it needs.
    """
    try:
        engine = chess.engine.SimpleEngine.popen_uci(
            str(path), timeout=STARTUP_SECONDS, env={}
        )
    except (OSError, chess.engine.EngineError, TimeoutError) as error:
        raise StockfishError(f"Could not start {path.name}") from error
    try:
        name = engine.id.get("name")
        if name != ENGINE_NAME:
            raise StockfishError(f"Need {ENGINE_NAME}, but the engine is {name!r}")
        engine.configure({"Threads": THREADS, "Hash": HASH_MB})
        yield engine
    finally:
        engine.close()


def best_moves(
    engine: Player,
    fens: Sequence[str],
    log: Callable[[str], None] = print,
    games: Iterator[int] | None = None,
) -> list[str]:
    """The engine's first choice for each position. Each position is a new game, and
    `games` numbers them across the whole run, so nothing carries over from the one
    before and the answers do not depend on order. The time limit is a guard far above
    what 250,000 nodes take: `chess.engine` gives up on the engine `STARTUP_SECONDS`
    after it. Errors name a position by its number only.
    """
    numbers = itertools.count() if games is None else games
    limit = chess.engine.Limit(nodes=NODE_LIMIT, time=POSITION_SECONDS)
    found: list[str] = []
    for number, fen in enumerate(fens):
        try:
            result = engine.play(chess.Board(fen), limit, game=next(numbers))
        except (chess.engine.EngineError, OSError, TimeoutError):
            raise StockfishError(
                f"Position {number}: the engine stopped answering"
            ) from None
        if result.move is None:
            raise StockfishError(f"Position {number}: the engine gave no move")
        found.append(result.move.uci())
        if (number + 1) % LOG_EVERY == 0:
            log(f"Stockfish: {number + 1} of {len(fens)} positions")
    return found
