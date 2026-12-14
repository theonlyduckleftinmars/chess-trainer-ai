from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import insert, null, update
from sqlalchemy.exc import DBAPIError

from app.db import Database
from stack_tests.data import (
    CHECK_VIOLATION,
    FIRST_SITE,
    FOREIGN_KEY_VIOLATION,
    GAME_KEYED,
    SECOND_SITE,
    UNIQUE_VIOLATION,
    pg_error,
    seed,
    table,
    valid_values,
)

SITES = ("chesscom", "lichess")
TIME_CLASSES = ("bullet", "blitz", "rapid", "classical", "correspondence")
ANALYSIS_STATUSES = ("none", "queued", "running", "done", "failed")
SYNC_STATUSES = ("queued", "running", "done", "failed")
BOT_ENDINGS = (
    "checkmate",
    "stalemate",
    "repetition",
    "fifty_moves",
    "insufficient_material",
    "move_cap",
)
PUZZLE_RESULTS = ("clean", "helped", "missed")
NOT_NULL_VIOLATION = "23502"
VISION = "board_vision_progress"
BOT_GAME_HALF_MOVES = 300
ONE_MOVE = "e2e4"
MAX_HALF_MOVES = 600
RATING_LIMITS = ((100, 1500, 3500), (-5, 0, 99, 3501))
ONE_ACTIVE_SYNC = "sync_jobs_one_active_per_user_idx"
ONE_ACTIVE_BOT_GAME = "bot_games_one_active_per_user_idx"
NOT_PLAYED = {"moves": None, "result": None, "ending": None}


@dataclass(frozen=True)
class Context:
    user_id: UUID
    game_id: UUID


@pytest.fixture
def context(database: Database, new_user: Callable[[], UUID]) -> Context:
    user_id = new_user()
    first = seed(database, user_id, FIRST_SITE)
    seed(database, user_id, SECOND_SITE)
    return Context(user_id, first.spare_game_id)


@pytest.fixture
def bare_user(new_user: Callable[[], UUID]) -> Context:
    return Context(new_user(), UUID(int=0))


@pytest.fixture
def linked_user(database: Database, new_user: Callable[[], UUID]) -> Context:
    user_id = new_user()
    for site in SITES:
        insert_row(
            database,
            user_id,
            "chess_accounts",
            valid_values("chess_accounts", user_id, site=site),
        )
    return Context(user_id, UUID(int=0))


def row(name: str, context: Context, **overrides: Any) -> dict[str, Any]:
    if name in GAME_KEYED:
        overrides = {"game_id": context.game_id, **overrides}
    if name == "bot_games" and overrides.get("status", "done") != "done":
        overrides = {**NOT_PLAYED, **overrides}
    return valid_values(name, context.user_id, **overrides)


def insert_row(
    database: Database, user_id: UUID, name: str, values: dict[str, Any]
) -> None:
    with database.transaction(user_id) as session:
        session.execute(insert(table(name)).values(**values))


def set_status(
    database: Database,
    user_id: UUID,
    current: str,
    new: str,
    name: str = "sync_jobs",
) -> None:
    jobs = table(name)
    with database.transaction(user_id) as session:
        session.execute(update(jobs).where(jobs.c.status == current).values(status=new))


def assert_rejected(
    database: Database,
    user_id: UUID,
    name: str,
    values: dict[str, Any],
    code: str,
    constraint: str,
) -> None:
    with pytest.raises(DBAPIError) as caught:
        insert_row(database, user_id, name, values)

    error = pg_error(caught.value)
    assert (error["C"], error["n"]) == (code, constraint)


def cases(
    name: str, column: str, accepted: tuple[Any, ...], rejected: tuple[Any, ...]
) -> list[Any]:
    return [
        pytest.param(name, column, value, ok, id=f"{name}.{column}={value!r:.30}")
        for ok, values in ((True, accepted), (False, rejected))
        for value in values
    ]


def listed(name: str, column: str, allowed: tuple[str, ...]) -> list[Any]:
    return cases(name, column, allowed, ("", allowed[0].upper(), "other"))


def ranged(name: str, column: str) -> list[Any]:
    return cases(name, column, *RATING_LIMITS)


MANY_EVALS = [{"cp": 1}] * 601
SHA = "0123456789abcdef" * 4
CASES = [
    *listed("chess_accounts", "site", SITES),
    *listed("rating_goals", "site", SITES),
    *listed("rating_goals", "time_class", TIME_CLASSES),
    *listed("games", "site", SITES),
    *listed("games", "time_class", TIME_CLASSES),
    *listed("games", "user_color", ("white", "black")),
    *listed("games", "result", ("win", "loss", "draw")),
    *listed("games", "analysis_status", ANALYSIS_STATUSES),
    *listed("sync_jobs", "site", SITES),
    *listed("sync_jobs", "status", SYNC_STATUSES),
    *listed("bot_games", "site", SITES),
    *listed("bot_games", "time_class", TIME_CLASSES),
    *listed("bot_games", "model", ("blitz", "rapid")),
    *listed("bot_games", "your_color", ("white", "black")),
    *listed("bot_games", "your_source", ("rating", "shadow")),
    *listed("bot_games", "status", SYNC_STATUSES),
    *listed("bot_games", "result", ("white", "black", "draw")),
    *listed("bot_games", "ending", BOT_ENDINGS),
    *ranged("bot_games", "your_rating"),
    *ranged("bot_games", "goal_rating"),
    *cases("bot_games", "seed", (0, 1, 2**63 - 1), (-1,)),
    *cases(
        "bot_games",
        "error_code",
        (None, "bot_game_timed_out"),
        ("", "Timed out", "x" * 65),
    ),
    *cases(
        "bot_games",
        "moves",
        (
            ONE_MOVE,
            "e7e8q a7a8n",
            " ".join([ONE_MOVE] * BOT_GAME_HALF_MOVES),
        ),
        (
            "",
            " ",
            "e2e4 ",
            "E2E4",
            "e2e9",
            "e7e8k",
            "0000",
            " ".join([ONE_MOVE] * (BOT_GAME_HALF_MOVES + 1)),
        ),
    ),
    *listed("account_ratings", "site", SITES),
    *listed("account_ratings", "time_class", TIME_CLASSES),
    *ranged("account_ratings", "rating"),
    *ranged("rating_goals", "current_rating"),
    *ranged("rating_goals", "goal_rating"),
    *ranged("games", "user_rating"),
    *ranged("games", "opponent_rating"),
    *cases("sync_jobs", "imported_count", (0, 100), (-1,)),
    *cases("sync_jobs", "skipped_count", (0, 100), (-1,)),
    *cases("analyses", "node_limit", (1, 250000), (0, -1)),
    *cases(
        "chess_accounts",
        "username",
        ("ab", "a_b-1", "a" * 30, "9lives"),
        ("", "a", "a" * 31, "Alice", "ali ce", "ali.ce", "ali\n"),
    ),
    *cases(
        "games",
        "external_id",
        ("a", "AbC_-9", "x" * 64),
        ("", "a b", "x" * 65, "a/b"),
    ),
    *cases(
        "games",
        "analysis_error",
        (None, "engine_timeout", "e1"),
        ("", "Timeout", "a b", "x" * 65),
    ),
    *cases(
        "sync_jobs",
        "error_code",
        (None, "rate_limited"),
        ("", "Rate limited", "x" * 65),
    ),
    *cases(
        "games",
        "opening_eco",
        (None, "A00", "E99", "C20"),
        ("", "F00", "a00", "A0", "A000", "A00\n", "00A", "A 0"),
    ),
    *cases(
        "games",
        "opening_name",
        (None, "x", "x" * 120, "Sicilian Defense: Najdorf Variation"),
        ("", "x" * 121),
    ),
    *cases("games", "book_exit_ply", (None, 1, 7, 600), (0, -1, 601)),
    *cases("analyses", "engine", ("Stockfish 19", "x" * 64), ("", "x" * 65)),
    *cases(
        "analyses",
        "human_moves",
        ([], [{"ply": 1}], [{}] * 300, null()),
        ({}, "text", 5, None, [{}] * 301),
    ),
    *cases(
        "analyses",
        "evals",
        ([{"cp": 1}], MANY_EVALS),
        ([], {}, {"cp": 1}, "text", 5, None, [{"cp": 1}] * 602),
    ),
    *cases("explanations", "half_move", (1, 300, 600), (0, -1, 601)),
    *cases(
        "explanations",
        "facts_sha256",
        ("a" * 64, SHA),
        ("", "a" * 63, "a" * 65, "A" * 64, "g" * 64, SHA + "\n", " " + SHA[1:]),
    ),
    *cases("explanations", "text", ("x", "x" * 400), ("", "x" * 401)),
    *cases("explanations", "provider", ("x", "x" * 40), ("", "x" * 41)),
    *cases("explanations", "model", ("x", "x" * 100), ("", "x" * 101)),
    *cases("explanations", "prompt_version", (1, 2), (0, -1)),
    *cases("puzzle_progress", "half_move", (1, 300, 600), (0, -1, 601)),
    *cases("puzzle_progress", "step", (0, 1, 4), (-1, 5)),
    *listed("puzzle_progress", "last_result", PUZZLE_RESULTS),
    *cases(
        "games",
        "moves",
        (
            ONE_MOVE,
            "e2e4 e7e5",
            "e7e8q a7a8n",
            " ".join([ONE_MOVE] * MAX_HALF_MOVES),
        ),
        (
            "",
            " ",
            "e2e4 ",
            " e2e4",
            "e2e4  e7e5",
            "E2E4",
            "e2e9",
            "i2e4",
            "e7e8k",
            "e2e4\ne7e5",
            "e2e4 e7e5",
            "e2e4,e7e5",
            "0000",
            " ".join([ONE_MOVE] * (MAX_HALF_MOVES + 1)),
        ),
    ),
]


def violated_constraint(name: str, column: str, value: Any) -> str:
    if column == "moves":
        longest = BOT_GAME_HALF_MOVES if name == "bot_games" else MAX_HALF_MOVES
        too_long = value.count(" ") >= longest
        return f"{name}_moves_{'count' if too_long else 'format'}"
    return f"{name}_{column}_check"


@pytest.mark.parametrize(("name", "column", "value", "accepted"), CASES)
def test_the_check_constraints(
    request: pytest.FixtureRequest,
    database: Database,
    name: str,
    column: str,
    value: Any,
    accepted: bool,
) -> None:
    needs_games = name in ("games", *GAME_KEYED)
    fixture = "linked_user" if name == "account_ratings" else "bare_user"
    context: Context = request.getfixturevalue("context" if needs_games else fixture)
    values = row(name, context, **{column: value})
    if accepted:
        insert_row(database, context.user_id, name, values)
    else:
        assert_rejected(
            database,
            context.user_id,
            name,
            values,
            CHECK_VIOLATION,
            violated_constraint(name, column, value),
        )


@pytest.mark.parametrize("by", ["user", "opponent"])
def test_a_book_exit_names_who_left_book_and_needs_its_half_move(
    database: Database, context: Context, by: str
) -> None:
    insert_row(
        database,
        context.user_id,
        "games",
        row("games", context, book_exit_ply=7, book_exit_by=by),
    )
    insert_row(
        database, context.user_id, "games", row("games", context, book_exit_ply=7)
    )

    assert_rejected(
        database,
        context.user_id,
        "games",
        row("games", context, book_exit_by=by),
        CHECK_VIOLATION,
        "games_book_exit_by_needs_ply",
    )


@pytest.mark.parametrize("by", ["", "User", "other", "white"])
def test_a_book_exit_is_by_the_user_or_the_opponent_only(
    database: Database, context: Context, by: str
) -> None:
    assert_rejected(
        database,
        context.user_id,
        "games",
        row("games", context, book_exit_ply=7, book_exit_by=by),
        CHECK_VIOLATION,
        "games_book_exit_by_check",
    )


def test_only_one_sync_may_be_queued_or_running_per_user(
    database: Database, context: Context, new_user: Callable[[], UUID]
) -> None:
    insert_row(
        database,
        context.user_id,
        "sync_jobs",
        row("sync_jobs", context, status="queued"),
    )

    for status in ("queued", "running"):
        assert_rejected(
            database,
            context.user_id,
            "sync_jobs",
            row("sync_jobs", context, status=status),
            UNIQUE_VIOLATION,
            ONE_ACTIVE_SYNC,
        )
    set_status(database, context.user_id, "queued", "running")
    assert_rejected(
        database,
        context.user_id,
        "sync_jobs",
        row("sync_jobs", context, status="queued"),
        UNIQUE_VIOLATION,
        ONE_ACTIVE_SYNC,
    )

    other = new_user()
    insert_row(
        database, other, "sync_jobs", valid_values("sync_jobs", other, status="queued")
    )

    set_status(database, context.user_id, "running", "done")
    insert_row(
        database,
        context.user_id,
        "sync_jobs",
        row("sync_jobs", context, status="queued"),
    )
    set_status(database, context.user_id, "queued", "failed")
    for status in ("done", "failed", "done"):
        insert_row(
            database,
            context.user_id,
            "sync_jobs",
            row("sync_jobs", context, status=status),
        )


def test_a_game_cannot_be_imported_twice(
    database: Database, context: Context, new_user: Callable[[], UUID]
) -> None:
    game = row("games", context, external_id="same_game")
    insert_row(database, context.user_id, "games", game)

    assert_rejected(
        database,
        context.user_id,
        "games",
        {**game, "moves": "d2d4"},
        UNIQUE_VIOLATION,
        "games_user_id_site_external_id_key",
    )
    insert_row(database, context.user_id, "games", {**game, "site": SECOND_SITE})
    other = new_user()
    seed(database, other)
    insert_row(
        database, other, "games", valid_values("games", other, external_id="same_game")
    )


@pytest.mark.parametrize(
    ("name", "constraint"),
    [
        ("chess_accounts", "chess_accounts_user_id_site_key"),
        ("rating_goals", "rating_goals_user_id_site_time_class_key"),
    ],
)
def test_one_chess_account_per_site_and_one_goal_per_time_control(
    database: Database, context: Context, name: str, constraint: str
) -> None:
    assert_rejected(
        database,
        context.user_id,
        name,
        row(name, context),
        UNIQUE_VIOLATION,
        constraint,
    )


def test_one_rating_per_account_and_time_control(
    database: Database, context: Context
) -> None:
    assert_rejected(
        database,
        context.user_id,
        "account_ratings",
        row("account_ratings", context),
        UNIQUE_VIOLATION,
        "account_ratings_pkey",
    )
    insert_row(
        database,
        context.user_id,
        "account_ratings",
        row("account_ratings", context, time_class="rapid"),
    )
    insert_row(
        database,
        context.user_id,
        "account_ratings",
        row("account_ratings", context, site=SECOND_SITE, time_class="rapid"),
    )


def test_a_rating_needs_the_account_of_its_site_to_be_linked(
    database: Database, new_user: Callable[[], UUID]
) -> None:
    user_id = new_user()
    insert_row(
        database,
        user_id,
        "chess_accounts",
        valid_values("chess_accounts", user_id, site=FIRST_SITE),
    )

    assert_rejected(
        database,
        user_id,
        "account_ratings",
        valid_values("account_ratings", user_id, site=SECOND_SITE),
        FOREIGN_KEY_VIOLATION,
        "account_ratings_user_id_site_fkey",
    )
    insert_row(
        database,
        user_id,
        "account_ratings",
        valid_values("account_ratings", user_id, site=FIRST_SITE),
    )


def test_a_game_has_at_most_one_analysis(database: Database, context: Context) -> None:
    insert_row(database, context.user_id, "analyses", row("analyses", context))

    assert_rejected(
        database,
        context.user_id,
        "analyses",
        row("analyses", context, engine="Other 1"),
        UNIQUE_VIOLATION,
        "analyses_pkey",
    )


def test_only_one_bot_game_may_be_queued_or_running_per_user(
    database: Database, bare_user: Context, new_user: Callable[[], UUID]
) -> None:
    user_id = bare_user.user_id
    waiting = row("bot_games", bare_user, status="queued", **NOT_PLAYED)
    insert_row(database, user_id, "bot_games", waiting)

    for status in ("queued", "running"):
        assert_rejected(
            database,
            user_id,
            "bot_games",
            {**waiting, "status": status},
            UNIQUE_VIOLATION,
            ONE_ACTIVE_BOT_GAME,
        )
    set_status(database, user_id, "queued", "running", "bot_games")
    assert_rejected(
        database, user_id, "bot_games", waiting, UNIQUE_VIOLATION, ONE_ACTIVE_BOT_GAME
    )

    other = new_user()
    insert_row(
        database,
        other,
        "bot_games",
        valid_values("bot_games", other, status="queued", **NOT_PLAYED),
    )
    set_status(database, user_id, "running", "failed", "bot_games")
    insert_row(database, user_id, "bot_games", waiting)
    set_status(database, user_id, "queued", "failed", "bot_games")
    for status in ("done", "failed", "done"):
        insert_row(
            database,
            user_id,
            "bot_games",
            row("bot_games", bare_user, status=status),
        )


@pytest.mark.parametrize(
    "partial",
    [
        {"result": None},
        {"ending": None},
        {"result": None, "ending": None},
        {"status": "failed", "result": "draw", "ending": "move_cap"},
        {"status": "failed", "result": "draw"},
        {"status": "failed", "ending": "move_cap"},
    ],
)
def test_a_bot_game_has_its_moves_result_and_ending_together_or_none_of_them(
    database: Database, bare_user: Context, partial: dict[str, Any]
) -> None:
    assert_rejected(
        database,
        bare_user.user_id,
        "bot_games",
        row("bot_games", bare_user, **partial),
        CHECK_VIOLATION,
        "bot_games_played_together",
    )
    insert_row(
        database,
        bare_user.user_id,
        "bot_games",
        row("bot_games", bare_user, status="failed"),
    )


PLAYED = {"moves": ONE_MOVE, "result": "draw", "ending": "move_cap"}


@pytest.mark.parametrize(
    "values",
    [
        NOT_PLAYED,
        {"status": "queued", **PLAYED},
        {"status": "running", **PLAYED},
        {"status": "failed", **PLAYED},
    ],
)
def test_a_bot_game_is_done_when_it_has_moves_and_only_then(
    database: Database, bare_user: Context, values: dict[str, Any]
) -> None:
    assert_rejected(
        database,
        bare_user.user_id,
        "bot_games",
        row("bot_games", bare_user, **values),
        CHECK_VIOLATION,
        "bot_games_done_has_moves",
    )


@pytest.mark.parametrize("status", ["queued", "running", "failed"])
def test_a_game_that_is_not_done_may_have_no_moves_and_a_done_one_has_them(
    database: Database, bare_user: Context, status: str
) -> None:
    for values in ({"status": status}, {}):
        insert_row(
            database,
            bare_user.user_id,
            "bot_games",
            row("bot_games", bare_user, **values),
        )


def test_a_move_has_at_most_one_explanation_and_a_game_may_have_one_per_move(
    database: Database, context: Context
) -> None:
    insert_row(database, context.user_id, "explanations", row("explanations", context))

    assert_rejected(
        database,
        context.user_id,
        "explanations",
        row("explanations", context, facts_sha256="b" * 64),
        UNIQUE_VIOLATION,
        "explanations_pkey",
    )
    insert_row(
        database,
        context.user_id,
        "explanations",
        row("explanations", context, half_move=5),
    )


def test_a_move_has_at_most_one_puzzle_row_and_a_game_may_have_one_per_move(
    database: Database, context: Context
) -> None:
    insert_row(
        database, context.user_id, "puzzle_progress", row("puzzle_progress", context)
    )

    assert_rejected(
        database,
        context.user_id,
        "puzzle_progress",
        row("puzzle_progress", context, step=2),
        UNIQUE_VIOLATION,
        "puzzle_progress_pkey",
    )
    insert_row(
        database,
        context.user_id,
        "puzzle_progress",
        row("puzzle_progress", context, half_move=5),
    )


NO_RUN = {"state": "learning", "run": 0, "run_days": 0, "last_day": None}
VISION_ACCEPTED = {
    "a miss": NO_RUN,
    "learning with a run of 1": {},
    "learning with a run of 2 on one day": {"run": 2},
    "learning with a run of 2 on two days": {"run": 2, "run_days": 2},
    "known": {"state": "known", "run": 3},
    "mastered on two days": {"state": "mastered", "run": 3, "run_days": 2},
    "mastered on three days": {"state": "mastered", "run": 3, "run_days": 3},
    "find for black": {"side": "black", "item": "a1"},
    "name for white": {"skill": "name", "item": "h8"},
    "name for black": {"skill": "name", "side": "black", "item": "d5"},
    "the last square": {"item": "h8"},
    "pawn moves": {"skill": "move", "item": "pawn"},
    "piece moves": {"skill": "move", "item": "piece"},
    "captures": {"skill": "move", "item": "capture"},
    "castling": {"skill": "move", "item": "castle"},
    "checks": {"skill": "move", "item": "check"},
}
ITEM_FOR_SKILL = "board_vision_progress_item_for_skill"
STATE_MATCHES_RUN = "board_vision_progress_state_matches_run"
VISION_REFUSED = {
    "an unknown skill": ({"skill": "other"}, ITEM_FOR_SKILL),
    "a skill in capitals": ({"skill": "FIND"}, ITEM_FOR_SKILL),
    "an empty skill": ({"skill": ""}, ITEM_FOR_SKILL),
    "an unknown side": ({"side": "grey"}, "board_vision_progress_side_check"),
    "an empty side": ({"side": ""}, "board_vision_progress_side_check"),
    "a side in capitals": ({"side": "White"}, "board_vision_progress_side_check"),
    "the stored state new": ({"state": "new"}, "board_vision_progress_state_check"),
    "an unknown state": ({"state": "other"}, "board_vision_progress_state_check"),
    "a file off the board": ({"item": "i1"}, ITEM_FOR_SKILL),
    "a rank of 9": ({"item": "a9"}, ITEM_FOR_SKILL),
    "a rank of 0": ({"item": "a0"}, ITEM_FOR_SKILL),
    "a square in capitals": ({"item": "E4"}, ITEM_FOR_SKILL),
    "three characters": ({"item": "e44"}, ITEM_FOR_SKILL),
    "one character": ({"item": "e"}, ITEM_FOR_SKILL),
    "an empty item": ({"item": ""}, ITEM_FOR_SKILL),
    "a square and a newline": ({"item": "e4\n"}, ITEM_FOR_SKILL),
    "a kind for find": ({"item": "pawn"}, ITEM_FOR_SKILL),
    "a kind for name": ({"skill": "name", "item": "check"}, ITEM_FOR_SKILL),
    "a square for play the move": ({"skill": "move", "item": "e4"}, ITEM_FOR_SKILL),
    "an unknown kind": ({"skill": "move", "item": "knight"}, ITEM_FOR_SKILL),
    "a kind in capitals": ({"skill": "move", "item": "Pawn"}, ITEM_FOR_SKILL),
    "play the move for black": (
        {"skill": "move", "side": "black", "item": "pawn"},
        ITEM_FOR_SKILL,
    ),
    "a run below 0": ({"run": -1}, "board_vision_progress_run_check"),
    "a run above 3": ({"run": 4}, "board_vision_progress_run_check"),
    "days below 0": ({"run_days": -1}, "board_vision_progress_run_days_check"),
    "days above 3": (
        {"state": "mastered", "run": 3, "run_days": 4},
        "board_vision_progress_run_days_check",
    ),
    "more days than the run": (
        {"run": 1, "run_days": 2},
        "board_vision_progress_run_days_within_run",
    ),
    "a run with no day": (
        {"last_day": None},
        "board_vision_progress_last_day_with_run",
    ),
    "a day with no run": (
        {"state": "learning", "run": 0, "run_days": 0},
        "board_vision_progress_last_day_with_run",
    ),
    "learning with a run of 3": ({"run": 3}, STATE_MATCHES_RUN),
    "known with a run of 2": ({"state": "known", "run": 2}, STATE_MATCHES_RUN),
    "known on two days": (
        {"state": "known", "run": 3, "run_days": 2},
        STATE_MATCHES_RUN,
    ),
    "known with no run": ({**NO_RUN, "state": "known"}, STATE_MATCHES_RUN),
    "mastered on one day": ({"state": "mastered", "run": 3}, STATE_MATCHES_RUN),
    "mastered with a run of 2": (
        {"state": "mastered", "run": 2, "run_days": 2},
        STATE_MATCHES_RUN,
    ),
}


@pytest.mark.parametrize("changes", VISION_ACCEPTED.values(), ids=VISION_ACCEPTED)
def test_a_board_vision_row_that_follows_the_rules_is_accepted(
    database: Database, bare_user: Context, changes: dict[str, Any]
) -> None:
    insert_row(database, bare_user.user_id, VISION, row(VISION, bare_user, **changes))


@pytest.mark.parametrize(
    ("changes", "constraint"), VISION_REFUSED.values(), ids=VISION_REFUSED
)
def test_a_board_vision_row_that_breaks_a_rule_is_refused_by_the_database(
    database: Database, bare_user: Context, changes: dict[str, Any], constraint: str
) -> None:
    assert_rejected(
        database,
        bare_user.user_id,
        VISION,
        row(VISION, bare_user, **changes),
        CHECK_VIOLATION,
        constraint,
    )


@pytest.mark.parametrize("column", ["skill", "side", "item", "state", "due_on"])
def test_a_board_vision_row_needs_its_key_its_state_and_its_due_day(
    database: Database, bare_user: Context, column: str
) -> None:
    with pytest.raises(DBAPIError) as caught:
        insert_row(
            database,
            bare_user.user_id,
            VISION,
            row(VISION, bare_user, **{column: None}),
        )

    assert pg_error(caught.value)["C"] == NOT_NULL_VIOLATION


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"state": "mastered"}, STATE_MATCHES_RUN),
        ({"run": 3}, STATE_MATCHES_RUN),
        ({"run_days": 2}, "board_vision_progress_run_days_within_run"),
        ({"last_day": None}, "board_vision_progress_last_day_with_run"),
        ({"run": 4}, "board_vision_progress_run_check"),
    ],
)
def test_an_update_cannot_break_a_board_vision_rule_either(
    database: Database,
    bare_user: Context,
    changes: dict[str, Any],
    constraint: str,
) -> None:
    insert_row(database, bare_user.user_id, VISION, row(VISION, bare_user))
    progress = table(VISION)

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(bare_user.user_id) as session,
    ):
        session.execute(update(progress).values(**changes))

    error = pg_error(caught.value)
    assert (error["C"], error["n"]) == (CHECK_VIOLATION, constraint)


def test_an_item_has_one_row_per_user_skill_and_side_and_others_may_share_its_name(
    database: Database, bare_user: Context, new_user: Callable[[], UUID]
) -> None:
    user_id = bare_user.user_id
    insert_row(database, user_id, VISION, row(VISION, bare_user))

    assert_rejected(
        database,
        user_id,
        VISION,
        row(VISION, bare_user, run=2, run_days=2),
        UNIQUE_VIOLATION,
        "board_vision_progress_pkey",
    )
    insert_row(database, user_id, VISION, row(VISION, bare_user, skill="name"))
    insert_row(database, user_id, VISION, row(VISION, bare_user, side="black"))
    other = new_user()
    insert_row(database, other, VISION, valid_values(VISION, other))
