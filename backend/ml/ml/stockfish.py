import contextlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol

import chess
import chess.engine

from ml.scoring import Progress, report

ENGINE_NAME = "Stockfish 19"
NODE_LIMIT = 250_000
THREADS = 1
HASH_MB = 64
STARTUP_SECONDS = 10.0
POSITION_SECONDS = 30.0
SAVE_EVERY = 250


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
    progress: Progress = Progress(print, "Stockfish"),
    done: Sequence[str] = (),
    save: Callable[[Sequence[str]], None] | None = None,
) -> list[str]:
    """The engine's first choice for each position. `done` holds the choices already
    made for the first positions by a run that stopped; the rest are played, and
    `save` gets everything so far every `SAVE_EVERY` positions and at the end. Each
    position is a new game, numbered by its place in `fens`, so nothing carries over
    from the one before and the answers do not depend on order or on a restart. The
    time limit is a guard far above what 250,000 nodes take: `chess.engine` gives up
    on the engine `STARTUP_SECONDS` after it. Errors name a position by its number
    only.
    """
    if len(done) > len(fens):
        raise StockfishError("The saved results hold more results than positions")
    limit = chess.engine.Limit(nodes=NODE_LIMIT, time=POSITION_SECONDS)
    found = list(done)
    progress = replace(progress, before=len(done))
    started = last = progress.clock()
    for number in range(len(done), len(fens)):
        try:
            result = engine.play(chess.Board(fens[number]), limit, game=number)
        except (chess.engine.EngineError, OSError, TimeoutError):
            raise StockfishError(
                f"Position {number}: the engine stopped answering"
            ) from None
        if result.move is None:
            raise StockfishError(f"Position {number}: the engine gave no move")
        found.append(result.move.uci())
        last = report(progress, number + 1, len(fens), started, last)
        if save is not None and (
            (number + 1) % SAVE_EVERY == 0 or number + 1 == len(fens)
        ):
            save(list(found))
    return found
