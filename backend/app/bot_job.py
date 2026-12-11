import os
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from rq.timeouts import JobTimeoutException

from app.bot_rules import BotResult, Ending, replay
from app.bot_state import TIMED_OUT
from app.bot_store import BotGameGone, BotStore, Claimed
from app.db import Database
from app.human_view import group_for
from app.logs import PROBLEMS, configure_logging, describe_error
from app.settings import load_settings

INTERNAL_ERROR = "internal_error"


class Store(Protocol):
    def claim(self, user_id: UUID, game_id: UUID) -> Claimed | None: ...

    def save(
        self,
        user_id: UUID,
        game_id: UUID,
        moves: str,
        result: BotResult,
        ending: Ending,
    ) -> None: ...

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None: ...


class Play(Protocol):
    def __call__(self, claimed: Claimed) -> Sequence[str]: ...


def play_game_moves(claimed: Claimed) -> list[str]:
    """The only place that imports the Maia modules, so the API and the workers never
    load numpy or ONNX Runtime until a game is played. The model is opened for this
    job and goes with it.
    """
    from app.bot_play import play
    from app.maia import open_model
    from app.maia_files import model_path

    yours = group_for(claimed.site, claimed.your_rating)
    goal = group_for(claimed.site, claimed.goal_rating)
    white, black = (yours, goal) if claimed.your_color == "white" else (goal, yours)
    return play(open_model(model_path(claimed.model)), white, black, claimed.seed)


def run(game_id: UUID, user_id: UUID, store: Store, play: Play) -> None:
    claimed = store.claim(user_id, game_id)
    if claimed is None:
        return
    try:
        moves = play(claimed)
        ended = replay(moves)
        store.save(user_id, game_id, " ".join(moves), ended.result, ended.ending)
    except BotGameGone:
        return
    except JobTimeoutException:
        store.fail(user_id, game_id, TIMED_OUT)
    except Exception as error:
        PROBLEMS.error("bot game failed %s", describe_error(error))
        store.fail(user_id, game_id, INTERNAL_ERROR)


def play_game(game_id: str, user_id: str) -> None:
    configure_logging()
    settings = load_settings(os.environ)
    database = Database(
        settings.database_url.get_secret_value(), settings.database_ca_file
    )
    try:
        run(UUID(game_id), UUID(user_id), BotStore(database), play_game_moves)
    finally:
        database.dispose()
