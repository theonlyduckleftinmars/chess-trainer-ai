import pytest
from sqlalchemy import Engine, text

from stack_tests.data import World

GAME_LIST = (
    "select id from public.games where user_id = :user_id "
    "order by played_at desc, id desc limit 50"
)
LATEST_BOT_GAMES = (
    "select id from public.bot_games where user_id = :user_id "
    "order by created_at desc, id desc limit 10"
)
NEXT_PUZZLES = (
    "select game_id from public.puzzle_progress where user_id = :user_id "
    "order by due_at limit 10"
)
DISABLED_PLAN_TYPES = ("enable_seqscan", "enable_bitmapscan", "enable_sort")
LATEST_SYNC = (
    "select id from public.sync_jobs where user_id = :user_id "
    "order by created_at desc limit 1"
)


@pytest.mark.parametrize(
    ("query", "index"),
    [
        pytest.param(GAME_LIST, "games_user_played_at_idx", id="game-list"),
        pytest.param(LATEST_SYNC, "sync_jobs_user_created_at_idx", id="latest-sync"),
        pytest.param(
            LATEST_BOT_GAMES, "bot_games_user_created_at_idx", id="bot-game-list"
        ),
        pytest.param(NEXT_PUZZLES, "puzzle_progress_user_due_idx", id="next-puzzles"),
    ],
)
def test_the_ordered_queries_read_an_index_in_order(
    admin_engine: Engine, world: World, query: str, index: str
) -> None:
    with admin_engine.connect() as connection:
        for setting in DISABLED_PLAN_TYPES:
            connection.execute(text(f"set local {setting} = off"))
        plan = "\n".join(
            connection.execute(
                text(f"explain {query}"), {"user_id": world.a.user_id}
            ).scalars()
        )

    assert index in plan, plan
    assert "Sort" not in plan, plan
