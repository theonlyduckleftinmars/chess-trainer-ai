import os
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from rq.timeouts import JobTimeoutException

from app.analysis_state import TIMED_OUT
from app.analysis_store import AnalysisStore, Claimed, GameGone
from app.db import Database
from app.engine import EngineError, evaluate_game
from app.evals import Position
from app.human_moves import HumanPly
from app.logs import PROBLEMS, configure_logging, describe_error
from app.settings import load_settings

INTERNAL_ERROR = "internal_error"


class Store(Protocol):
    def claim(self, user_id: UUID, game_id: UUID) -> Claimed | None: ...

    def save(
        self,
        user_id: UUID,
        game_id: UUID,
        positions: Sequence[Position],
        human_moves: Sequence[HumanPly],
    ) -> None: ...

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None: ...


class Evaluate(Protocol):
    def __call__(self, moves: Sequence[str], drawn: bool) -> list[Position]: ...


class Humanize(Protocol):
    def __call__(
        self, claimed: Claimed, positions: Sequence[Position]
    ) -> list[HumanPly]: ...


def humanize(claimed: Claimed, positions: Sequence[Position]) -> list[HumanPly]:
    """What players would play instead of the user's flagged moves. It is the only
    place that imports the Maia module, so Stockfish has exited by then and the API and
    the workers never load numpy or ONNX Runtime. Any failure gives no lines, never a
    failed review.
    """
    try:
        from app.maia import human_moves

        return human_moves(
            claimed.moves.split(" "),
            positions,
            claimed.color,
            claimed.site,
            claimed.time_class,
            claimed.opponent_rating,
        )
    except JobTimeoutException:
        raise
    except Exception as error:
        PROBLEMS.error("maia failed %s", describe_error(error))
        return []


def run(
    game_id: UUID,
    user_id: UUID,
    store: Store,
    evaluate: Evaluate,
    humanize: Humanize,
) -> None:
    claimed = store.claim(user_id, game_id)
    if claimed is None:
        return
    try:
        positions = evaluate(claimed.moves.split(" "), claimed.drawn)
        store.save(user_id, game_id, positions, humanize(claimed, positions))
    except GameGone:
        return
    except EngineError as error:
        store.fail(user_id, game_id, error.code)
    except JobTimeoutException:
        store.fail(user_id, game_id, TIMED_OUT)
    except Exception as error:
        PROBLEMS.error("analysis failed %s", describe_error(error))
        store.fail(user_id, game_id, INTERNAL_ERROR)


def analyze_game(game_id: str, user_id: str) -> None:
    configure_logging()
    settings = load_settings(os.environ)
    database = Database(
        settings.database_url.get_secret_value(), settings.database_ca_file
    )
    try:
        run(
            UUID(game_id),
            UUID(user_id),
            AnalysisStore(database),
            evaluate_game,
            humanize,
        )
    finally:
        database.dispose()
