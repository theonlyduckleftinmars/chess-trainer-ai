from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.analysis_store import AnalysisStore, Claimed, GameGone
from app.evals import Position
from app.human_moves import HumanPly
from tests.support import FakeDatabase

USER = uuid4()
GAME = uuid4()
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
POSITIONS = [Position(cp=20, best="e2e4"), Position(cp=-18, best="e7e5")]
LINE = [("e2e4", 41), ("d2d4", 30), ("g1f3", 12)]
LINES = [HumanPly(ply=1, buckets=[LINE] * 11)]
ROW = ("e2e4 e7e5", "win", "white", "chesscom", "rapid", 950)


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> list[Any]:
    found: list[Any] = []
    for value in statement.compile(dialect=DIALECT).params.values():
        found.extend(value if isinstance(value, list) else [value])
    return found


@pytest.fixture
def session() -> MagicMock:
    return MagicMock()


@pytest.fixture
def store(session: MagicMock) -> AnalysisStore:
    return AnalysisStore(FakeDatabase(session))  # type: ignore[arg-type]


def test_every_step_runs_as_the_user(session: MagicMock) -> None:
    database = FakeDatabase(session)
    store = AnalysisStore(database)  # type: ignore[arg-type]
    session.execute.return_value.one_or_none.return_value = ROW

    store.claim(USER, GAME)
    store.fail(USER, GAME, "x")
    store.reserve(USER, GAME)
    store.status(USER, GAME)
    session.scalar.return_value = GAME
    store.save(USER, GAME, POSITIONS, LINES)

    assert database.opened_for == [USER] * 6


def test_claiming_moves_only_a_live_queued_game_of_this_user_to_running(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = ROW

    assert store.claim(USER, GAME) == Claimed(
        "e2e4 e7e5", False, "white", "chesscom", "rapid", 950
    )

    [call] = session.execute.call_args_list
    statement = call.args[0]
    text = sql(statement)
    assert text.startswith("UPDATE games SET analysis_status=%(analysis_status)s")
    assert "analysis_started_at=now()" in text
    assert "games.analysis_status = %(analysis_status_1)s" in text
    assert "AND NOT (games.analysis_status = " in text
    assert "games.analysis_started_at < now() - " in text
    assert (
        "RETURNING games.moves, games.result, games.user_color, games.site, "
        "games.time_class, games.opponent_rating"
    ) in text
    bound = params(statement)
    assert all(v in bound for v in (GAME, USER, "queued", "running"))
    assert timedelta(hours=6) in bound
    assert timedelta(minutes=20) in bound


@pytest.mark.parametrize(
    ("result", "drawn"), [("win", False), ("loss", False), ("draw", True)]
)
def test_a_claim_says_whether_the_game_was_a_draw(
    store: AnalysisStore, session: MagicMock, result: str, drawn: bool
) -> None:
    session.execute.return_value.one_or_none.return_value = (
        "e2e4",
        result,
        "white",
        "chesscom",
        "rapid",
        950,
    )

    assert store.claim(USER, GAME) == Claimed(
        "e2e4", drawn, "white", "chesscom", "rapid", 950
    )


def test_a_game_that_is_not_queued_cannot_be_claimed(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    assert store.claim(USER, GAME) is None


def test_saving_replaces_any_older_review_then_marks_the_game_done(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.scalar.return_value = GAME

    store.save(USER, GAME, POSITIONS, LINES)

    running, done = (call.args[0] for call in session.scalar.call_args_list)
    delete, insert = (call.args[0] for call in session.execute.call_args_list)
    running_text = sql(running)
    assert running_text.startswith("SELECT EXISTS (SELECT * FROM games WHERE")
    assert "games.analysis_status = %(analysis_status_1)s" in running_text
    assert {GAME, USER, "running"} <= set(params(running))
    done_text = sql(done)
    assert done_text.startswith("UPDATE games SET analysis_status=")
    assert "games.analysis_status = %(analysis_status_1)s" in done_text
    assert {GAME, USER, "running", "done", None} <= set(params(done))
    delete_text = sql(delete)
    assert delete_text.startswith("DELETE FROM analyses WHERE analyses.game_id")
    assert "EXISTS (SELECT * FROM games WHERE" in delete_text
    assert {GAME, USER, "running"} <= set(params(delete))
    assert sql(insert).startswith("INSERT INTO analyses")
    values = dict(insert.compile(dialect=DIALECT).params)
    assert values["user_id"] == USER
    assert values["game_id"] == GAME
    assert values["engine"] == "Stockfish 19"
    assert values["node_limit"] == 250_000
    assert values["evals"] == [
        {"cp": 20, "best": "e2e4"},
        {"cp": -18, "best": "e7e5"},
    ]
    assert values["human_moves"] == [
        {"ply": 1, "buckets": [[["e2e4", 41], ["d2d4", 30], ["g1f3", 12]]] * 11}
    ]


def test_a_review_with_nothing_flagged_stores_an_empty_list_not_null(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.scalar.return_value = GAME

    store.save(USER, GAME, POSITIONS, [])

    insert = session.execute.call_args_list[1].args[0]
    assert dict(insert.compile(dialect=DIALECT).params)["human_moves"] == []


def test_a_game_that_is_not_running_keeps_its_older_review_and_stores_nothing(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.scalar.return_value = False

    with pytest.raises(GameGone):
        store.save(USER, GAME, POSITIONS, LINES)

    session.execute.assert_not_called()
    assert session.scalar.call_count == 1


def test_a_game_that_stops_running_before_the_review_is_stored_stores_nothing(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.scalar.side_effect = [True, None]

    with pytest.raises(GameGone):
        store.save(USER, GAME, POSITIONS, LINES)

    done = session.scalar.call_args_list[1].args[0]
    assert sql(done).startswith("UPDATE games SET analysis_status=")


@pytest.mark.parametrize("kind", [IntegrityError, ProgrammingError, DBAPIError])
def test_a_foreign_key_violation_on_the_review_means_the_game_is_gone(
    store: AnalysisStore, session: MagicMock, kind: type[DBAPIError]
) -> None:
    session.scalar.return_value = True
    session.execute.side_effect = [
        None,
        kind("insert", None, Exception({"C": "23503"})),
    ]

    with pytest.raises(GameGone):
        store.save(USER, GAME, POSITIONS, LINES)

    assert session.scalar.call_count == 1


def test_any_other_database_error_on_the_review_is_not_hidden(
    store: AnalysisStore, session: MagicMock
) -> None:
    broken = ProgrammingError("insert", None, Exception({"C": "42501"}))
    session.scalar.return_value = True
    session.execute.side_effect = [None, broken]

    with pytest.raises(ProgrammingError):
        store.save(USER, GAME, POSITIONS, LINES)


def test_failing_only_touches_a_review_that_is_still_queued_or_running(
    store: AnalysisStore, session: MagicMock
) -> None:
    store.fail(USER, GAME, "engine_failed")

    [call] = session.execute.call_args_list
    statement = call.args[0]
    text = sql(statement)
    assert text.startswith("UPDATE games SET analysis_status=")
    assert "games.analysis_status IN" in text
    assert {GAME, USER, "failed", "engine_failed"} <= set(params(statement))


def test_reserving_queues_a_game_that_is_idle_failed_dead_or_has_an_old_review(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.scalar.return_value = GAME

    assert store.reserve(USER, GAME) is True

    statement = session.scalar.call_args.args[0]
    text = sql(statement)
    assert text.startswith("UPDATE games SET analysis_status=")
    assert "analysis_started_at=now()" in text
    assert "analysis_error=%(analysis_error)s" in text
    assert "games.analysis_status NOT IN" in text
    assert "games.analysis_started_at < now() - " in text
    assert "NOT (EXISTS (SELECT * FROM analyses" in text
    assert "analyses.engine = " in text
    assert "analyses.node_limit = " in text
    assert "analyses.human_moves IS NOT NULL" in text
    assert {GAME, USER, "queued", "Stockfish 19", 250_000} <= set(params(statement))


def test_reserving_a_game_that_is_taken_or_not_the_users_changes_nothing(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.scalar.return_value = None

    assert store.reserve(USER, GAME) is False


def test_the_status_of_a_game_shows_a_dead_review_as_failed_and_counts_a_current_one(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = ("failed", False)

    assert store.status(USER, GAME) == ("failed", False)

    statement = session.execute.call_args.args[0]
    text = sql(statement)
    assert "CASE WHEN" in text
    assert "games.analysis_started_at < now() - " in text
    assert "EXISTS (SELECT * FROM analyses" in text
    assert {GAME, USER, "Stockfish 19", 250_000} <= set(params(statement))


def test_the_status_of_a_game_that_is_not_there_is_none(
    store: AnalysisStore, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    assert store.status(USER, GAME) is None
