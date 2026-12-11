import asyncio
import itertools
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, NamedTuple, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import chess
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError

from app import puzzles, weakness_tags, weaknesses
from app.engine import PositionTooSlow
from app.evals import Position
from app.limits import PUZZLE_BATCH, PUZZLE_CHECKS_PER_DAY
from app.puzzle_engine import DAY_LIMIT_CODE, EngineSlot
from app.reviews import day_key
from tests.support import FakeCounter, FakeDatabase, user_of

CANARY = "canary-3c9d1"
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
PLAYED = datetime(2026, 6, 1, 12, 30, tzinfo=UTC)
NOW = datetime.now(UTC)
FOOLS_MOVES = "f2f3 e7e5 g2g4 d8h4"
FOOLS_EVALS: list[dict[str, Any]] = [
    {"cp": 20, "best": "e2e4"},
    {"cp": -30, "best": "e7e5"},
    {"cp": -90, "best": "e2e4"},
    {"mate": -1, "best": "d8h4"},
    {"end": "checkmate"},
]
TWO_FLAGGED = [FOOLS_EVALS[0], {"cp": -60, "best": "e7e5"}, *FOOLS_EVALS[2:]]
BLACK_MOVES = "e2e4 f7f6 d2d4 g7g5 d1h5"
BLACK_EVALS: list[dict[str, Any]] = [
    {"cp": 30, "best": "e2e4"},
    {"cp": 30, "best": "e7e5"},
    {"cp": 30, "best": "d2d4"},
    {"cp": 30, "best": "e7e5"},
    {"mate": 1, "best": "d1h5"},
    {"end": "checkmate"},
]
CASTLING_MOVES = "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 d2d3"
CASTLING_EVALS: list[dict[str, Any]] = [
    *[{"cp": 20, "best": "e2e4"}] * 6,
    {"cp": 20, "best": "e1g1"},
    {"cp": -300, "best": "c6d4"},
]
SCHOLARS_MOVES = "e2e4 e7e5 f1c4 b8c6 d1h5 g8f6 a2a3"
SCHOLARS_EVALS: list[dict[str, Any]] = [
    *[{"cp": 20, "best": "e2e4"}] * 6,
    {"mate": 1, "best": "c4f7"},
    {"cp": 80, "best": "d7d6"},
]
MISSED_MATE_MOVES = "f2f3 e7e5 g2g4 a7a6"
MISSED_MATE_EVALS: list[dict[str, Any]] = [
    {"cp": 20, "best": "e2e4"},
    {"cp": 20, "best": "e7e5"},
    {"cp": 20, "best": "e2e4"},
    {"mate": -1, "best": "g8f6"},
    {"cp": 50, "best": "a2a3"},
]


class Engine:
    """Stands in for Stockfish: says `cp` from White's side and, unless told one, the
    first legal move as the opponent's best. It records the boards it was given.
    """

    def __init__(self) -> None:
        self.boards: list[chess.Board] = []
        self.cp = 0
        self.best: str | None = None
        self.failure: Exception | type[Exception] | None = None
        self.events: list[str] | None = None

    def __call__(self, board: chess.Board) -> Position:
        self.boards.append(board)
        if self.events is not None:
            self.events.append("search")
        if self.failure is not None:
            raise self.failure
        best = self.best or next(iter(board.legal_moves)).uci()
        return Position(cp=self.cp, best=best)


class Taken:
    async def check(self, *_: Any) -> str:
        return "busy"


@pytest.fixture(autouse=True)
def engine(client: TestClient) -> Engine:
    fake = Engine()
    cast(FastAPI, client.app).state.puzzle_engine = EngineSlot(fake)
    return fake


class GameRow(NamedTuple):
    id: UUID
    site: str
    time_class: str
    played_at: datetime
    user_color: str
    moves: str
    evals: Any
    human_moves: Any


def game(**changes: Any) -> GameRow:
    row = GameRow(
        id=uuid4(),
        site="chesscom",
        time_class="rapid",
        played_at=PLAYED,
        user_color="white",
        moves=FOOLS_MOVES,
        evals=FOOLS_EVALS,
        human_moves=None,
    )
    return row._replace(**changes)


def goal(rating: int = 1500) -> Any:
    return SimpleNamespace(
        site="chesscom",
        time_class="rapid",
        current_rating=rating - 100,
        goal_rating=rating,
    )


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> dict[str, Any]:
    return dict(statement.compile(dialect=DIALECT).params)


def listed(found: list[Any]) -> MagicMock:
    made = MagicMock()
    made.all.return_value = found
    return made


def read(
    client: TestClient,
    token: str,
    session: MagicMock,
    rows: list[Any],
    goals: list[Any] | None = None,
    progress: list[Any] | None = None,
    query: str = "",
) -> dict[str, Any]:
    session.execute.side_effect = [
        listed(rows),
        listed(goals or []),
        listed(progress or []),
    ]
    response = client.get(f"/puzzles{query}", headers=auth(token))
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def tried(found: GameRow, half_move: int, step: int, due_at: datetime) -> Any:
    return SimpleNamespace(
        game_id=found.id, half_move=half_move, step=step, due_at=due_at
    )


def test_a_reviewed_game_gives_its_flagged_move_as_a_puzzle_before_the_move(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game()

    data = read(client, token, session, [mine], [goal()])

    assert data == {
        "puzzles": [
            {
                "game_id": str(mine.id),
                "half_move": 3,
                "site": "chesscom",
                "time_class": "rapid",
                "played_at": "2026-06-01T12:30:00Z",
                "your_color": "white",
                "severity": "blunder",
                "type": "allowed_mate",
                "phase": "opening",
                "fen": "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2",
                "previous_move": "e7e5",
                "previous_san": "e5",
                "hint_square": "e2",
                "hint_piece": "pawn",
                "repeat": False,
            }
        ],
        "due": 0,
        "new": 1,
        "next_due_at": None,
        "games": 1,
    }


def test_a_black_puzzle_is_the_position_before_blacks_move_after_whites(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game(user_color="black", moves=BLACK_MOVES, evals=BLACK_EVALS)

    [puzzle] = read(client, token, session, [mine])["puzzles"]

    assert puzzle["half_move"] == 4
    assert puzzle["your_color"] == "black"
    assert (
        puzzle["fen"] == "rnbqkbnr/ppppp1pp/5p2/8/3PP3/8/PPP2PPP/RNBQKBNR b KQkq - 0 2"
    )
    assert (puzzle["previous_move"], puzzle["previous_san"]) == ("d2d4", "d4")
    assert (puzzle["hint_square"], puzzle["hint_piece"]) == ("e7", "pawn")


def test_a_move_in_the_first_half_move_has_no_previous_move(
    client: TestClient, token: str, session: MagicMock
) -> None:
    evals = [{"cp": 20, "best": "e2e4"}, {"cp": -150, "best": "e7e5"}, *FOOLS_EVALS[2:]]
    mine = game(moves="a2a3 e7e5 g2g4 d8h4", evals=evals)

    puzzles = read(client, token, session, [mine])["puzzles"]

    [first] = [p for p in puzzles if p["half_move"] == 1]
    assert (first["previous_move"], first["previous_san"]) == (None, None)
    assert first["fen"].startswith("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w")


def test_inaccuracies_come_only_at_the_high_cutoffs_and_after_the_blunders(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game(evals=TWO_FLAGGED)

    lower = read(client, token, session, [mine], [goal(1500)])
    higher = read(client, token, session, [mine], [goal(1700)])

    assert [p["severity"] for p in lower["puzzles"]] == ["blunder"]
    assert [p["severity"] for p in higher["puzzles"]] == ["blunder", "inaccuracy"]
    assert [p["half_move"] for p in higher["puzzles"]] == [3, 1]


def test_a_batch_holds_ten_puzzles_while_the_counts_hold_them_all(
    client: TestClient, token: str, session: MagicMock
) -> None:
    games = [game() for _ in range(14)]

    data = read(client, token, session, games)

    assert len(data["puzzles"]) == PUZZLE_BATCH == 10
    assert (data["due"], data["new"], data["games"]) == (0, 14, 14)
    assert [p["game_id"] for p in data["puzzles"]] == [str(g.id) for g in games[:10]]


def test_due_repeats_come_first_then_new_ones_and_waiting_ones_are_skipped(
    client: TestClient, token: str, session: MagicMock
) -> None:
    fresh, repeat, waiting = game(), game(), game()
    progress = [
        tried(repeat, 3, 1, NOW - timedelta(days=1)),
        tried(waiting, 3, 2, NOW + timedelta(days=2, hours=3)),
    ]

    data = read(client, token, session, [fresh, repeat, waiting], progress=progress)

    assert [(p["game_id"], p["repeat"]) for p in data["puzzles"]] == [
        (str(repeat.id), True),
        (str(fresh.id), False),
    ]
    assert (data["due"], data["new"]) == (1, 1)
    due_at = progress[1].due_at
    assert data["next_due_at"] == due_at.isoformat().replace("+00:00", "Z")


def test_the_type_and_phase_filters_narrow_the_batch_and_the_counts(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = [game(), game()]

    mate = read(client, token, session, mine, query="?type=allowed_mate&phase=opening")
    other = read(client, token, session, mine, query="?type=other")
    late = read(client, token, session, mine, query="?phase=endgame")

    assert (len(mate["puzzles"]), mate["new"]) == (2, 2)
    assert (other["puzzles"], other["new"]) == ([], 0)
    assert (late["puzzles"], late["new"], late["games"]) == ([], 0, 2)


def test_a_move_whose_best_move_does_not_fit_the_board_is_never_served_or_counted(
    client: TestClient, token: str, session: MagicMock
) -> None:
    evals = [
        FOOLS_EVALS[0],
        FOOLS_EVALS[1],
        {"cp": -90, "best": "a3a4"},
        *FOOLS_EVALS[3:],
    ]

    data = read(client, token, session, [game(evals=evals)])

    assert (data["puzzles"], data["due"], data["new"]) == ([], 0, 0)
    assert data["games"] == 1


def test_a_puzzle_holds_none_of_the_answer_before_the_try_ends(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = [listed([game()]), listed([goal()]), listed([])]

    response = client.get("/puzzles", headers=auth(token))

    [puzzle] = response.json()["data"]["puzzles"]
    assert set(puzzle) == {
        "game_id",
        "half_move",
        "site",
        "time_class",
        "played_at",
        "your_color",
        "severity",
        "type",
        "phase",
        "fen",
        "previous_move",
        "previous_san",
        "hint_square",
        "hint_piece",
        "repeat",
    }
    for secret in ("e2e4", "g2g4", "Qh4", "d8h4", "Better", "chance"):
        assert secret not in response.text


def test_the_reads_are_this_users_newest_games_and_this_users_progress_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game()

    read(client, token, session, [mine])

    games, _, progress = (c.args[0] for c in session.execute.call_args_list)
    assert "WHERE games.user_id = %(user_id_1)s::UUID" in sql(games)
    assert "games.played_at" in sql(games)
    text = sql(progress)
    assert "FROM puzzle_progress" in text
    assert "puzzle_progress.user_id = %(user_id_1)s::UUID" in text
    assert "puzzle_progress.game_id IN (" in text
    assert user_of(token) in params(progress).values()
    assert mine.id in {v for p in params(progress).values() for v in _flat(p)}


def _flat(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


@pytest.mark.parametrize(
    "query",
    [
        "type=other_kind",
        f"type={CANARY}",
        f"phase={CANARY}",
        "phase=midgame",
        "type=",
        "type=%27%20or%201=1",
    ],
)
def test_a_value_outside_the_vocabulary_is_a_422_that_does_not_echo_it(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    query: str,
) -> None:
    response = client.get(f"/puzzles?{query}", headers=auth(token))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert CANARY not in response.text
    session.execute.assert_not_called()
    assert not [key for key in counter.calls if key.endswith(":weaknesses")]


def test_each_game_is_replayed_once_after_both_transactions_have_ended(
    client: TestClient, token: str, session: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    cast(FastAPI, client.app).state.database = FakeDatabase(session, events)
    replay = weakness_tags.tag_game

    def watched(row: Any, rating: int | None) -> Any:
        events.append("replay")
        return replay(row, rating)

    monkeypatch.setattr(weaknesses, "tag_game", watched)

    read(client, token, session, [game(), game(), game()])

    assert events == ["open", "close", "open", "close", "replay", "replay", "replay"]


def test_puzzles_and_summaries_share_one_budget_of_ten_a_minute(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.return_value.all.return_value = []

    statuses = [
        client.get("/puzzles" if n % 2 else "/weaknesses", headers=auth(token))
        for n in range(11)
    ]

    assert [r.status_code for r in statuses] == [200] * 10 + [429]
    assert 0 < int(statuses[-1].headers["retry-after"]) <= 60
    assert counter.cells[f"rl:user:{user_of(token)}:weaknesses"][0] == 11
    assert not [key for key in counter.calls if "puzzles" in key]


def test_when_the_limiter_is_down_the_batch_is_a_503_and_nothing_is_read(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    counter.failure = ConnectionError("redis is down")
    counter.failing_prefix = f"rl:user:{user_of(token)}:weaknesses"

    response = client.get("/puzzles", headers=auth(token))

    assert response.status_code == 503
    session.execute.assert_not_called()


def test_a_request_with_no_valid_token_is_a_401_and_reads_nothing(
    client: TestClient, session: MagicMock
) -> None:
    body = {"game_id": str(uuid4()), "half_move": 3, "move": None}
    for headers in ({}, auth("not-a-token")):
        assert client.get("/puzzles", headers=headers).status_code == 401
        sent = {**body, "wrong_tries": 0, "hints": 0}
        assert (
            client.post("/puzzles/attempts", headers=headers, json=sent).status_code
            == 401
        )

    session.execute.assert_not_called()


def script(session: MagicMock, *first: MagicMock) -> None:
    session.execute.side_effect = itertools.chain(first, itertools.repeat(MagicMock()))


def found(**fields: Any) -> MagicMock:
    made = MagicMock()
    made.one_or_none.return_value = fields.get("one")
    made.scalar_one_or_none.return_value = fields.get("scalar")
    return made


def attempt(
    client: TestClient,
    token: str,
    session: MagicMock,
    move: str | None = "e2e4",
    *,
    row: Any = None,
    rating: int | None = None,
    step: int | None = None,
    wrong_tries: int = 0,
    hints: int = 0,
    half_move: object = 3,
    game_id: UUID | None = None,
    extra: dict[str, Any] | None = None,
) -> Any:
    session.execute.reset_mock()
    script(
        session,
        found(one=row or game()),
        found(scalar=rating),
        found(scalar=step),
    )
    body = {
        "game_id": str(game_id or uuid4()),
        "half_move": half_move,
        "move": move,
        "wrong_tries": wrong_tries,
        "hints": hints,
        **(extra or {}),
    }
    return client.post("/puzzles/attempts", headers=auth(token), json=body)


def written(session: MagicMock) -> Any:
    [statement] = [
        c.args[0]
        for c in session.execute.call_args_list
        if sql(c.args[0]).startswith("INSERT INTO puzzle_progress")
    ]
    return statement


def nothing_written(session: MagicMock) -> bool:
    return not [
        c
        for c in session.execute.call_args_list
        if sql(c.args[0]).startswith("INSERT INTO puzzle_progress")
    ]


def test_the_engine_s_move_solves_a_new_puzzle_cleanly_and_it_comes_back_in_three_days(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = attempt(client, token, session, "e2e4")

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["result"] == "solved"
    assert data["reason"] is None
    assert data["chance_before"] == data["chance_after"] == 41.8
    assert data["reply"] is None
    assert data["answer"]["best_move"] == "e2e4"
    assert data["answer"]["best_san"] == "e4"
    assert data["answer"]["game_move"] == "g2g4"
    assert data["answer"]["game_san"] == "g4"
    assert data["answer"]["game_chance_after"] == 2.5
    assert "lets your opponent give checkmate" in data["answer"]["explanation"]
    assert data["answer"]["human_moves"] is None
    assert data["answer"]["human_rating"] is None
    statement = written(session)
    values = params(statement)
    assert values["step"] == 1
    assert values["last_result"] == "clean"
    assert values["user_id"] == user_of(token)
    assert timedelta(days=3) in values.values()


def test_a_guess_after_a_wrong_try_or_a_hint_is_helped_and_the_step_stays(
    client: TestClient, token: str, session: MagicMock
) -> None:
    for tries, hints in ((1, 0), (0, 1), (0, 2), (50, 2)):
        response = attempt(
            client, token, session, "e2e4", step=2, wrong_tries=tries, hints=hints
        )

        assert response.json()["data"]["result"] == "solved"
        values = params(written(session))
        assert (values["step"], values["last_result"]) == (2, "helped")
        assert timedelta(days=7) in values.values()


@pytest.mark.parametrize(
    ("step", "wanted", "days"), [(0, 1, 3), (3, 4, 30), (4, 4, 30)]
)
def test_a_clean_solve_moves_one_step_up_to_the_last_one(
    client: TestClient,
    token: str,
    session: MagicMock,
    step: int,
    wanted: int,
    days: int,
) -> None:
    attempt(client, token, session, "e2e4", step=step)

    values = params(written(session))
    assert (values["step"], values["last_result"]) == (wanted, "clean")
    assert timedelta(days=days) in values.values()


def test_showing_the_answer_is_missed_comes_back_tomorrow_and_scores_nothing(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = attempt(client, token, session, None, step=3, wrong_tries=2, hints=2)

    data = response.json()["data"]
    assert data["result"] == "revealed"
    assert data["chance_after"] is None
    assert data["answer"]["best_san"] == "e4"
    values = params(written(session))
    assert (values["step"], values["last_result"]) == (0, "missed")
    assert timedelta(days=1) in values.values()


def test_the_upsert_changes_only_a_row_of_this_user_that_is_due(
    client: TestClient, token: str, session: MagicMock
) -> None:
    attempt(client, token, session, "e2e4")

    text = sql(written(session))
    assert "ON CONFLICT (game_id, half_move) DO UPDATE SET step = " in text
    assert (
        "WHERE puzzle_progress.user_id = %(user_id_1)s::UUID "
        "AND puzzle_progress.due_at <= now()"
    ) in text
    assert "due_at = (now() + %(now_1)s)" in text
    assert "updated_at = now()" in text
    statement = written(session)
    assert list(params(statement).values()).count(user_of(token)) == 2


def test_every_statement_of_an_attempt_filters_the_user(
    client: TestClient, token: str, session: MagicMock
) -> None:
    attempt(client, token, session, "e2e4")

    read_game, read_goal, read_step, _ = (
        c.args[0] for c in session.execute.call_args_list
    )
    assert "games.user_id = %(user_id_1)s::UUID" in sql(read_game)
    assert "rating_goals.user_id = %(user_id_1)s::UUID" in sql(read_goal)
    assert "puzzle_progress.user_id = %(user_id_1)s::UUID" in sql(read_step)
    for statement in (read_game, read_goal, read_step):
        assert user_of(token) in params(statement).values()


def test_the_game_s_move_is_not_good_ends_nothing_and_shows_nothing_more(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = attempt(client, token, session, "g2g4", wrong_tries=1)

    data = response.json()["data"]
    assert data["result"] == "game_move"
    assert data["chance_before"] == 41.8
    assert data["chance_after"] == 2.5
    assert data["reply"] == "Qh4#"
    assert data["answer"] is None
    assert nothing_written(session)


def checks(counter: FakeCounter) -> list[str]:
    return [key for key in counter.calls if "puzzle_checks" in key]


@pytest.mark.parametrize(
    ("cp", "best", "result", "after", "reply"),
    [(-80, "d8h4", "solved", 42.7, "Qh4+"), (-300, "d8h4", "not_good", 24.9, "Qh4+")],
)
def test_a_guess_stored_data_cannot_settle_is_searched_as_white(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    cp: int,
    best: str,
    result: str,
    after: float,
    reply: str,
) -> None:
    engine.cp, engine.best = cp, best

    response = attempt(client, token, session, "b1c3")

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["result"] == result
    assert data["reason"] is None
    assert (data["chance_before"], data["chance_after"]) == (41.8, after)
    assert data["reply"] == reply


@pytest.mark.parametrize(
    ("cp", "result", "after"), [(25, "solved", 47.7), (300, "not_good", 24.9)]
)
def test_a_guess_stored_data_cannot_settle_is_searched_as_black(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    cp: int,
    result: str,
    after: float,
) -> None:
    mine = game(user_color="black", moves=BLACK_MOVES, evals=BLACK_EVALS)
    engine.cp, engine.best = cp, "d4d5"

    response = attempt(client, token, session, "b8c6", row=mine, half_move=4)

    data = response.json()["data"]
    assert data["result"] == result
    assert (data["chance_before"], data["chance_after"]) == (47.2, after)
    assert data["reply"] == "d5"


def test_a_solving_search_ends_the_try_and_a_losing_one_ends_nothing(
    client: TestClient, token: str, session: MagicMock, engine: Engine
) -> None:
    engine.cp = -80
    solved = attempt(client, token, session, "b1c3", wrong_tries=1).json()["data"]
    helped = params(written(session))
    engine.cp = -300
    lost = attempt(client, token, session, "b1c3", wrong_tries=1).json()["data"]

    assert solved["answer"]["best_san"] == "e4"
    assert (helped["step"], helped["last_result"]) == (0, "helped")
    assert lost["result"] == "not_good"
    assert lost["answer"] is None
    assert nothing_written(session)


def test_the_engine_gets_the_replayed_board_with_its_moves_never_a_fen(
    client: TestClient, token: str, session: MagicMock, engine: Engine
) -> None:
    attempt(client, token, session, "b1c3")

    [board] = engine.boards
    assert [m.uci() for m in board.move_stack] == ["f2f3", "e7e5", "b1c3"]
    assert board.root() == chess.Board()
    assert board.turn == chess.BLACK


def test_the_search_runs_with_no_transaction_open(
    client: TestClient, token: str, session: MagicMock, engine: Engine
) -> None:
    events: list[str] = []
    cast(FastAPI, client.app).state.database.events = events
    engine.events = events
    engine.cp = -80

    attempt(client, token, session, "b1c3")

    assert events == ["open", "close", "search", "open", "close"]


def on_the_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def test_the_database_read_and_write_run_in_the_thread_pool_not_on_the_event_loop(
    client: TestClient,
    token: str,
    session: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, bool] = {}

    def watch(name: str, step: Callable[..., Any]) -> Callable[..., Any]:
        def watched(*args: Any) -> Any:
            seen[name] = on_the_event_loop()
            return step(*args)

        return watched

    monkeypatch.setattr(puzzles, "_judge", watch("read", puzzles._judge))
    monkeypatch.setattr(puzzles, "_finish", watch("write", puzzles._finish))

    assert attempt(client, token, session, "b1c3").status_code == 200

    assert seen == {"read": False, "write": False}


def test_a_day_count_is_taken_for_a_search_only_and_after_the_slot(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    for move in ("e2e4", "g2g4", "b1c3", "b1c3"):
        attempt(client, token, session, move)

    [first, second] = checks(counter)
    assert (
        first == second == day_key(user_of(token), datetime.now(UTC), "puzzle_checks")
    )
    assert counter.cells[first][0] == 2


def test_guesses_decided_from_stored_data_never_reach_the_engine_or_the_day_count(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    counter: FakeCounter,
) -> None:
    white = game(moves=SCHOLARS_MOVES, evals=SCHOLARS_EVALS)

    attempt(client, token, session, "e2e4")
    attempt(client, token, session, "g2g4", wrong_tries=1)
    attempt(client, token, session, None)
    attempt(client, token, session, "h5f7", row=white, half_move=7)
    illegal = attempt(client, token, session, "e2e5")

    assert illegal.status_code == 422
    assert engine.boards == []
    assert checks(counter) == []


@pytest.mark.parametrize("reason", ["busy", "engine_failed"])
def test_a_busy_slot_or_a_failed_engine_is_a_200_not_checked_that_scores_nothing(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    reason: str,
) -> None:
    if reason == "busy":
        cast(FastAPI, client.app).state.puzzle_engine = Taken()
    else:
        engine.failure = PositionTooSlow

    with caplog.at_level(logging.INFO):
        response = attempt(client, token, session, "b1c3", wrong_tries=3, hints=2)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["result"] == "not_checked"
    assert data["reason"] == reason
    assert data["chance_before"] == 41.8
    assert (data["chance_after"], data["reply"], data["answer"]) == (None, None, None)
    assert nothing_written(session)
    problems = [r.getMessage() for r in caplog.records if r.name == "app.problems"]
    assert problems == (
        [] if reason == "busy" else ["puzzle check failed error=position_timed_out"]
    )


def test_a_busy_slot_counts_nothing_but_a_failed_search_counts(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    counter: FakeCounter,
) -> None:
    state = cast(FastAPI, client.app).state
    slot = state.puzzle_engine
    state.puzzle_engine = Taken()
    attempt(client, token, session, "b1c3")
    assert checks(counter) == []
    state.puzzle_engine = slot
    engine.failure = PositionTooSlow

    attempt(client, token, session, "b1c3")

    assert len(checks(counter)) == 1


def test_the_hundred_and_first_search_of_a_day_is_a_429_with_its_own_code(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    counter: FakeCounter,
) -> None:
    key = day_key(user_of(token), datetime.now(UTC), "puzzle_checks")
    counter.cells[key] = (PUZZLE_CHECKS_PER_DAY, counter.now() + 3600)

    refused = attempt(client, token, session, "b1c3", wrong_tries=2)
    stored = attempt(client, token, session, "e2e4")

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == DAY_LIMIT_CODE
    assert 0 < int(refused.headers["retry-after"]) <= 24 * 60 * 60
    assert engine.boards == []
    assert stored.json()["data"]["result"] == "solved"


def test_the_hundredth_search_of_a_day_is_still_checked(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    counter: FakeCounter,
) -> None:
    key = day_key(user_of(token), datetime.now(UTC), "puzzle_checks")
    counter.cells[key] = (PUZZLE_CHECKS_PER_DAY - 1, counter.now() + 3600)

    response = attempt(client, token, session, "b1c3")

    assert response.json()["data"]["result"] in ("solved", "not_good")
    assert len(engine.boards) == 1


def test_when_the_limiter_is_down_at_the_day_count_a_search_is_a_503_and_never_runs(
    client: TestClient,
    token: str,
    session: MagicMock,
    engine: Engine,
    counter: FakeCounter,
) -> None:
    counter.failure = ConnectionError("redis is down")
    counter.failing_prefix = f"rl:user:{user_of(token)}:puzzle_checks"

    response = attempt(client, token, session, "b1c3")
    wrote = not nothing_written(session)
    stored = attempt(client, token, session, "e2e4")

    assert response.status_code == 503
    assert not wrote
    assert engine.boards == []
    assert stored.json()["data"]["result"] == "solved"


def test_a_guess_that_checkmates_is_solved_from_the_board_for_either_colour(
    client: TestClient, token: str, session: MagicMock
) -> None:
    white = game(moves=SCHOLARS_MOVES, evals=SCHOLARS_EVALS)
    black = game(user_color="black", moves=MISSED_MATE_MOVES, evals=MISSED_MATE_EVALS)

    for mine, mate, half_move in ((white, "h5f7", 7), (black, "d8h4", 4)):
        response = attempt(client, token, session, mate, row=mine, half_move=half_move)

        data = response.json()["data"]
        assert data["result"] == "solved", response.text
        assert data["chance_after"] == 97.5
        assert data["answer"]["game_san"] in ("a3", "a6")
        assert params(written(session))["last_result"] == "clean"


def test_the_castling_move_is_the_same_in_both_forms(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game(moves=CASTLING_MOVES, evals=CASTLING_EVALS)

    for form in ("e1g1", "e1h1"):
        data = attempt(client, token, session, form, row=mine, half_move=7).json()[
            "data"
        ]

        assert data["result"] == "solved"
        assert data["answer"]["best_move"] == "e1g1"
        assert data["answer"]["best_san"] == "O-O"
    played = attempt(client, token, session, "d2d3", row=mine, half_move=7)
    assert played.json()["data"]["result"] == "game_move"


def test_a_black_player_solves_and_misses_the_same_way(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game(user_color="black", moves=BLACK_MOVES, evals=BLACK_EVALS)

    solved = attempt(client, token, session, "e7e5", row=mine, half_move=4)
    played = attempt(client, token, session, "g7g5", row=mine, half_move=4)
    other = attempt(client, token, session, "a7a6", row=mine, half_move=4)

    assert solved.json()["data"]["result"] == "solved"
    assert solved.json()["data"]["answer"]["best_san"] == "e5"
    assert played.json()["data"]["result"] == "game_move"
    assert played.json()["data"]["reply"] == "Qh5#"
    assert other.json()["data"]["result"] == "solved"


def test_the_answer_shows_the_goal_s_players_when_the_review_has_them(
    client: TestClient, token: str, session: MagicMock
) -> None:
    picks = [["e2e4", 50], ["d2d4", 30], ["g2g4", 12]]
    mine = game(human_moves=[{"ply": 3, "buckets": [picks] * 11}])

    response = attempt(client, token, session, None, row=mine, rating=1500)

    answer = response.json()["data"]["answer"]
    assert answer["human_rating"] == 1500
    assert [(m["san"], m["pct"]) for m in answer["human_moves"]] == [
        ("e4", 50),
        ("d4", 30),
        ("g4", 12),
    ]


def test_a_game_that_is_not_the_user_s_or_has_no_review_is_a_404_and_writes_nothing(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, found(one=None))

    response = client.post(
        "/puzzles/attempts",
        headers=auth(token),
        json={
            "game_id": str(uuid4()),
            "half_move": 3,
            "move": "e2e4",
            "wrong_tries": 0,
            "hints": 0,
        },
    )

    assert response.status_code == 404
    assert nothing_written(session)


@pytest.mark.parametrize("half_move", [1, 2, 4, 5, 600])
def test_a_move_the_judge_does_not_flag_is_a_422_not_flagged(
    client: TestClient, token: str, session: MagicMock, half_move: int
) -> None:
    response = attempt(client, token, session, "e2e4", half_move=half_move)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_flagged"
    assert nothing_written(session)


def test_a_flagged_move_with_no_usable_best_move_is_a_422_and_never_a_500(
    client: TestClient, token: str, session: MagicMock
) -> None:
    evals = [
        FOOLS_EVALS[0],
        FOOLS_EVALS[1],
        {"cp": -90, "best": "a3a4"},
        *FOOLS_EVALS[3:],
    ]

    response = attempt(client, token, session, "e2e4", row=game(evals=evals))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_flagged"
    assert nothing_written(session)


@pytest.mark.parametrize("move", ["a1a1", "e2e5", "g1g2", "e7e5", "e1g1", "a7a8q"])
def test_a_move_that_is_not_legal_there_is_a_422_that_does_not_echo_it(
    client: TestClient, token: str, session: MagicMock, move: str
) -> None:
    response = attempt(client, token, session, move)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "illegal_move"
    assert move not in response.text
    assert nothing_written(session)


@pytest.mark.parametrize(
    "change",
    [
        {"extra": {"unknown": 1}},
        {"extra": {"user_id": str(uuid4())}},
        {"move": "0000"},
        {"move": "e2e9"},
        {"move": "E2E4"},
        {"move": f"e2e4{CANARY}"},
        {"move": 24},
        {"half_move": 0},
        {"half_move": 601},
        {"half_move": "3"},
        {"half_move": True},
        {"half_move": 3.0},
        {"wrong_tries": -1},
        {"wrong_tries": 51},
        {"wrong_tries": "0"},
        {"wrong_tries": False},
        {"hints": 3},
        {"hints": -1},
        {"hints": "1"},
        {"game_id": CANARY},
    ],
)
def test_a_body_that_does_not_fit_is_a_422_that_echoes_nothing_and_reads_nothing(
    client: TestClient, token: str, session: MagicMock, change: dict[str, Any]
) -> None:
    body: dict[str, Any] = {
        "game_id": str(uuid4()),
        "half_move": 3,
        "move": "e2e4",
        "wrong_tries": 0,
        "hints": 0,
    }
    body.update(change.pop("extra", {}))
    body.update(change)

    response = client.post("/puzzles/attempts", headers=auth(token), json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert CANARY not in response.text
    session.execute.assert_not_called()


@pytest.mark.parametrize(
    "missing", ["game_id", "half_move", "move", "wrong_tries", "hints"]
)
def test_every_field_of_the_body_is_required(
    client: TestClient, token: str, session: MagicMock, missing: str
) -> None:
    body = {
        "game_id": str(uuid4()),
        "half_move": 3,
        "move": None,
        "wrong_tries": 0,
        "hints": 0,
    }
    del body[missing]

    response = client.post("/puzzles/attempts", headers=auth(token), json=body)

    assert response.status_code == 422
    session.execute.assert_not_called()


@pytest.mark.parametrize(("code", "status"), [("23503", 404), ("40001", 500)])
def test_a_game_deleted_before_the_write_is_not_found_and_other_errors_show(
    client: TestClient, token: str, session: MagicMock, code: str, status: int
) -> None:
    failure = DBAPIError("insert", None, Exception({"C": code}))
    script(session, found(one=game()), found(scalar=None), found(scalar=None))
    session.execute.side_effect = itertools.chain(
        [found(one=game()), found(scalar=None), found(scalar=None)], [failure]
    )

    response = client.post(
        "/puzzles/attempts",
        headers=auth(token),
        json={
            "game_id": str(uuid4()),
            "half_move": 3,
            "move": "e2e4",
            "wrong_tries": 0,
            "hints": 0,
        },
    )

    assert response.status_code == status


def test_the_eleventh_attempt_in_a_minute_is_a_429_with_a_wait(
    client: TestClient, token: str, session: MagicMock
) -> None:
    responses = [attempt(client, token, session, "g2g4") for _ in range(11)]

    assert [r.status_code for r in responses] == [200] * 10 + [429]
    assert 0 < int(responses[-1].headers["retry-after"]) <= 60


def test_when_the_limiter_is_down_an_attempt_is_a_503_and_reads_nothing(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    counter.failure = ConnectionError("redis is down")
    counter.failing_prefix = f"rl:user:{user_of(token)}:write"

    response = attempt(client, token, session, "e2e4")

    assert response.status_code == 503
    session.execute.assert_not_called()
