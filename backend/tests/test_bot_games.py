from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, NamedTuple, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.bot_games import BOT_GAMES_KEPT, BOT_GAMES_PER_DAY
from app.reviews import day_key
from tests.support import FakeCounter, FakeDatabase, FakeQueue, user_of

CANARY = "canary-6d2f4"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
GAME_ID = uuid4()
GOAL = SimpleNamespace(
    site="chesscom", time_class="blitz", current_rating=1450, goal_rating=1600
)
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
BODY = {"site": "chesscom", "time_class": "blitz", "your_color": "white"}
BAD_BODIES: list[Any] = [
    {},
    {"site": "chesscom", "time_class": "blitz"},
    {"site": "chesscom", "your_color": "white"},
    {"time_class": "blitz", "your_color": "white"},
    {**BODY, "site": "chess.com"},
    {**BODY, "site": None},
    {**BODY, "site": 5},
    {**BODY, "time_class": "Blitz"},
    {**BODY, "time_class": "ultrabullet"},
    {**BODY, "your_color": "red"},
    {**BODY, "your_color": "random"},
    {**BODY, "your_color": ["white"]},
    {**BODY, "seed": 1},
    {**BODY, "seed": CANARY},
    {**BODY, "user_id": str(uuid4())},
    {**BODY, "id": CANARY},
    {**BODY, "status": "done"},
    {**BODY, "moves": "e2e4"},
    {**BODY, "your_rating": 3000},
    {**BODY, "model": "rapid"},
    {**BODY, CANARY: 1},
    [CANARY],
    CANARY,
    None,
    5,
]


class Row(NamedTuple):
    id: UUID = GAME_ID
    site: str = "chesscom"
    time_class: str = "blitz"
    your_color: str = "white"
    your_source: str = "rating"
    your_rating: int = 1450
    goal_rating: int = 1600
    status: str = "queued"
    error_code: str | None = None
    result: str | None = None
    ending: str | None = None
    created_at: datetime = NOW
    updated_at: datetime = NOW
    moves: str | None = None


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> dict[str, Any]:
    return dict(statement.compile(dialect=DIALECT).params)


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert CANARY not in response.text


@pytest.fixture
def events() -> list[str]:
    return []


@pytest.fixture
def play(client: TestClient, events: list[str]) -> FakeQueue:
    fake = cast(FastAPI, client.app).state.play_queue
    assert isinstance(fake, FakeQueue)
    fake.events = events
    return fake


@pytest.fixture
def database(client: TestClient, session: MagicMock, events: list[str]) -> FakeDatabase:
    fake = FakeDatabase(session, events)
    cast(FastAPI, client.app).state.database = fake
    return fake


def starts_cleanly(
    session: MagicMock, goal: object = GOAL, running: object = None, row: Row = Row()
) -> MagicMock:
    found, inserted = MagicMock(), MagicMock()
    found.one_or_none.return_value = goal
    inserted.one_or_none.return_value = row
    session.execute.side_effect = [found, MagicMock(), inserted, MagicMock()]
    session.scalar.return_value = running
    return inserted


def post(client: TestClient, token: str, body: Any = None) -> Any:
    return client.post(
        "/bot-games", json=BODY if body is None else body, headers=auth(token)
    )


def test_a_game_is_saved_then_queued_and_answered_with_202(
    client: TestClient,
    token: str,
    session: MagicMock,
    play: FakeQueue,
    database: FakeDatabase,
    events: list[str],
) -> None:
    starts_cleanly(session)

    response = post(client, token)

    assert response.status_code == 202
    assert response.json()["success"] is True
    assert response.json()["data"] == {
        "id": str(GAME_ID),
        "site": "chesscom",
        "time_class": "blitz",
        "your_color": "white",
        "your_source": "rating",
        "your_rating": 1450,
        "goal_rating": 1600,
        "same_group": False,
        "status": "queued",
        "error_code": None,
        "result": None,
        "ending": None,
        "created_at": "2026-12-10T12:00:00Z",
        "updated_at": "2026-12-10T12:00:00Z",
    }
    assert play.queued == [(GAME_ID, user_of(token))]
    assert events == ["open", "close", "open", "close", "enqueue"]
    assert database.opened_for == [user_of(token)] * 2


def test_the_row_comes_from_the_goal_the_token_and_a_seed_made_on_the_server(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    inserts = []
    for _ in range(2):
        starts_cleanly(session)
        post(client, token, {**BODY, "time_class": "classical", "your_color": "black"})
        inserts.append(session.execute.call_args_list[-2].args[0])
        session.reset_mock()

    text = sql(inserts[0])
    assert text.startswith("INSERT INTO bot_games")
    assert text.count("ON CONFLICT DO NOTHING") == 1
    first, second = (params(insert) for insert in inserts)
    assert {k: v for k, v in first.items() if k != "seed"} == {
        "user_id": user_of(token),
        "site": "chesscom",
        "time_class": "classical",
        "model": "rapid",
        "your_color": "black",
        "your_source": "rating",
        "your_rating": 1450,
        "goal_rating": 1600,
        "status": "queued",
    }
    assert 0 <= first["seed"] < 2**63
    assert first["seed"] != second["seed"]


@pytest.mark.parametrize(
    ("time_class", "model"),
    [
        ("bullet", "blitz"),
        ("blitz", "blitz"),
        ("rapid", "rapid"),
        ("classical", "rapid"),
        ("correspondence", "rapid"),
    ],
)
def test_the_model_comes_from_the_time_control(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    time_class: str,
    model: str,
) -> None:
    starts_cleanly(session)

    post(client, token, {**BODY, "time_class": time_class})

    assert params(session.execute.call_args_list[-2].args[0])["model"] == model


def test_the_goal_is_looked_up_for_this_user_site_and_time_control(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token, {**BODY, "site": "lichess", "time_class": "rapid"})

    goal = session.execute.call_args_list[0].args[0]
    assert "FROM rating_goals" in sql(goal)
    assert {user_of(token), "lichess", "rapid"} <= set(params(goal).values())


@pytest.mark.parametrize(
    ("rating", "goal", "same"),
    [(1200, 1250, True), (1450, 1600, False), (1000, 3000, False)],
)
def test_the_answer_says_when_both_bots_fall_in_the_same_group(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    rating: int,
    goal: int,
    same: bool,
) -> None:
    starts_cleanly(session, row=Row(your_rating=rating, goal_rating=goal))

    response = post(client, token)

    assert response.json()["data"]["same_group"] is same


def test_a_dead_row_is_marked_failed_before_a_new_game_starts(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token)

    dead = session.execute.call_args_list[1].args[0]
    text = sql(dead)
    assert text.startswith("UPDATE bot_games SET status=")
    assert "bot_games.updated_at < now() - %(now_1)s" in text
    assert "bot_games.status IN (" in text
    bound = params(dead)
    assert bound["status"] == "failed"
    assert bound["error_code"] == "bot_game_timed_out"
    assert bound["user_id_1"] == user_of(token)
    assert sorted(bound["status_1"]) == ["queued", "running"]
    assert bound["now_1"].total_seconds() == 15 * 60


def test_the_running_check_ignores_a_dead_row(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token)

    running = session.scalar.call_args.args[0]
    text = sql(running)
    assert "bot_games.status IN (" in text
    assert "NOT (bot_games.status IN" in text
    assert "bot_games.updated_at < now() - " in text


def test_only_the_newest_ten_of_this_user_are_kept(
    client: TestClient, token: str, session: MagicMock, database: FakeDatabase
) -> None:
    starts_cleanly(session)

    post(client, token)

    prune = session.execute.call_args_list[3].args[0]
    text = sql(prune)
    assert text.startswith("DELETE FROM bot_games WHERE bot_games.user_id =")
    assert "bot_games.id NOT IN (SELECT bot_games.id FROM bot_games" in text
    assert "ORDER BY bot_games.created_at DESC, bot_games.id DESC" in text
    bound = params(prune)
    assert bound["user_id_1"] == bound["user_id_2"] == user_of(token)
    assert bound["param_1"] == BOT_GAMES_KEPT == 10


def test_a_site_and_time_control_with_no_goal_is_a_422_and_costs_no_game_of_the_day(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    play: FakeQueue,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session, goal=None)

    response = post(client, token)

    assert_error(response, 422, "goal_needed")
    assert play.queued == []
    assert session.execute.call_count == 1
    assert not [key for key in counter.calls if ":botgames:" in key]


def test_a_running_game_is_a_409_and_costs_no_game_of_the_day(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    play: FakeQueue,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session, running=uuid4())

    response = post(client, token)

    assert_error(response, 409, "bot_game_running")
    assert play.queued == []
    assert not [key for key in counter.calls if ":botgames:" in key]


def test_a_game_that_started_in_between_is_a_409_and_nothing_is_queued_or_pruned(
    client: TestClient,
    token: str,
    session: MagicMock,
    play: FakeQueue,
    database: FakeDatabase,
) -> None:
    inserted = starts_cleanly(session)
    inserted.one_or_none.return_value = None

    response = post(client, token)

    assert_error(response, 409, "bot_game_running")
    assert play.queued == []
    assert session.execute.call_count == 3


def test_when_the_queue_takes_no_job_the_row_is_failed_and_the_answer_is_a_503(
    client: TestClient,
    token: str,
    session: MagicMock,
    play: FakeQueue,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session)
    play.failure = ConnectionError(CANARY)
    session.execute.side_effect = [*session.execute.side_effect, MagicMock()]

    response = post(client, token)

    assert_error(response, 503, "service_unavailable")
    failed = session.execute.call_args_list[-1].args[0]
    assert sql(failed).startswith("UPDATE bot_games SET status=")
    bound = params(failed)
    assert (bound["status"], bound["error_code"]) == ("failed", "queue_unavailable")
    assert {GAME_ID, user_of(token)} <= set(bound.values())
    assert "bot_games.status = %(status_1)s" in sql(failed)
    assert bound["status_1"] == "queued"


@pytest.mark.parametrize("body", BAD_BODIES)
def test_bad_input_is_a_422_that_touches_neither_the_limit_nor_the_database(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    play: FakeQueue,
    database: FakeDatabase,
    body: Any,
) -> None:
    response = client.post("/bot-games", json=body, headers=auth(token))

    assert_error(response, 422, "invalid_request")
    session.execute.assert_not_called()
    assert play.queued == []
    assert not [key for key in counter.calls if ":botgames:" in key]


def test_the_sixth_game_in_a_day_is_a_429_with_its_own_code_and_a_wait(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    play: FakeQueue,
    database: FakeDatabase,
) -> None:
    results = []
    for _ in range(BOT_GAMES_PER_DAY + 1):
        starts_cleanly(session)
        results.append(post(client, token))

    assert [r.status_code for r in results] == [202] * 5 + [429]
    assert_error(results[5], 429, "daily_bot_game_limit_reached")
    assert 0 < int(results[5].headers["retry-after"]) <= 86_400
    assert len(play.queued) == 5
    key = [k for k in counter.calls if ":botgames:" in k][0]
    assert counter.cells[key][0] == 6
    assert session.execute.call_count == 4 * 5 + 1


def test_the_day_counts_per_user_in_a_utc_day_cell(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session)

    post(client, token)

    key = day_key(user_of(token), datetime.now(UTC), "botgames")
    assert key == f"rl:user:{user_of(token)}:botgames:{datetime.now(UTC):%Y-%m-%d}"
    assert key in counter.calls
    reviews = day_key(user_of(token), datetime.now(UTC))
    assert reviews.endswith(f":reviews:{datetime.now(UTC):%Y-%m-%d}")
    assert reviews not in counter.calls
    assert 0 < counter.cells[key][1] - counter.now() <= 86_400


def test_a_limiter_that_is_down_refuses_to_start_a_game(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    play: FakeQueue,
    database: FakeDatabase,
) -> None:
    starts_cleanly(session)
    counter.failure = OSError(CANARY)
    counter.failing_prefix = f"rl:user:{user_of(token)}:botgames"

    response = post(client, token)

    assert_error(response, 503, "service_unavailable")
    assert play.queued == []
    assert session.execute.call_count == 1


def test_starting_needs_a_token(client: TestClient, session: MagicMock) -> None:
    response = client.post("/bot-games", json=BODY)

    assert response.status_code == 401
    session.execute.assert_not_called()


def test_the_list_is_the_newest_ten_without_moves_and_with_dead_rows_shown_failed(
    client: TestClient, token: str, session: MagicMock
) -> None:
    done = Row(status="done", result="white", ending="checkmate", moves="e2e4")
    session.execute.return_value.all.return_value = [done, Row()]

    response = client.get("/bot-games", headers=auth(token))

    assert response.status_code == 200
    data = response.json()["data"]
    assert [item["status"] for item in data] == ["done", "queued"]
    assert all("moves" not in item for item in data)
    assert data[0]["result"] == "white"
    query = session.execute.call_args.args[0]
    text = sql(query)
    assert "bot_games.moves" not in text
    assert "CASE WHEN" in text
    assert "ORDER BY bot_games.created_at DESC, bot_games.id DESC" in text
    assert BOT_GAMES_KEPT in params(query).values()
    assert user_of(token) in params(query).values()


def test_one_game_comes_with_its_moves_as_a_list(
    client: TestClient, token: str, session: MagicMock
) -> None:
    done = Row(
        status="done", result="black", ending="checkmate", moves="f2f3 e7e5 g2g4 d8h4"
    )
    session.execute.return_value.one_or_none.return_value = done

    response = client.get(f"/bot-games/{GAME_ID}", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"]["moves"] == ["f2f3", "e7e5", "g2g4", "d8h4"]
    assert response.json()["data"]["ending"] == "checkmate"
    bound = params(session.execute.call_args.args[0]).values()
    assert GAME_ID in bound
    assert user_of(token) in bound


def test_a_game_that_is_not_played_yet_has_no_moves(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = Row()

    response = client.get(f"/bot-games/{GAME_ID}", headers=auth(token))

    assert response.json()["data"]["moves"] is None


def test_a_game_that_is_not_the_callers_or_does_not_exist_is_a_404(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.one_or_none.return_value = None

    response = client.get(f"/bot-games/{GAME_ID}", headers=auth(token))

    assert_error(response, 404, "not_found")


def test_a_game_id_that_is_not_a_uuid_is_a_422(
    client: TestClient, token: str, session: MagicMock
) -> None:
    for method in ("get", "delete"):
        response = getattr(client, method)(f"/bot-games/{CANARY}", headers=auth(token))

        assert_error(response, 422, "invalid_request")
    session.execute.assert_not_called()


def test_deleting_a_game_removes_only_that_game_of_this_user(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.first.return_value = (GAME_ID,)

    response = client.delete(f"/bot-games/{GAME_ID}", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] is None
    statement = session.execute.call_args.args[0]
    assert sql(statement).startswith("DELETE FROM bot_games WHERE bot_games.id =")
    assert {GAME_ID, user_of(token)} <= set(params(statement).values())


def test_deleting_a_game_that_is_not_the_callers_is_a_404(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value.first.return_value = None

    response = client.delete(f"/bot-games/{GAME_ID}", headers=auth(token))

    assert_error(response, 404, "not_found")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/bot-games"),
        ("get", f"/bot-games/{GAME_ID}"),
        ("delete", f"/bot-games/{GAME_ID}"),
    ],
)
def test_every_route_needs_a_token(
    client: TestClient, session: MagicMock, method: str, path: str
) -> None:
    response = getattr(client, method)(path)

    assert response.status_code == 401
    session.execute.assert_not_called()
